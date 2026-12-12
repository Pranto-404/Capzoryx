"""Live figures for the public documentation page: totals over the whole service, never one business, user or message."""
import os
import time
from contextlib import closing
from datetime import timedelta
from threading import Lock

from fastapi import APIRouter

from api.app import knowledge, security
from api.app.accounts import today_bd
from api.app.database import connect

router = APIRouter(prefix='/api/public')
KEEP_SECONDS = 300
DAYS = 30
SMALL = 5  # a total below this is shown as "under 5", so a quiet day cannot be traced to one person
_saved, _lock = {}, Lock()


def total(n):
    return n if n >= SMALL or n == 0 else None


def read():
    start = time.monotonic()
    with closing(connect()) as db:
        first = str(today_bd() - timedelta(days=DAYS))
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        database_ms = round(1000 * (time.monotonic() - start))
        routes = dict(tuple(r) for r in db.execute('SELECT route,SUM(answers) FROM answer_routes WHERE day>=? GROUP BY route', (first,)).fetchall()) \
            if 'answer_routes' in tables else {}
        calls = [tuple(r) for r in db.execute('SELECT ok,latency_ms FROM model_calls WHERE created_at>=? ORDER BY created_at DESC LIMIT 1000',
                                              (security.now() - DAYS * 86400,)).fetchall()] if 'model_calls' in tables else []
    times = sorted(ms for ok, ms in calls if ok)
    return dict(period_days=DAYS, database='ok', database_ms=database_ms,
                commit=(os.environ.get('RENDER_GIT_COMMIT') or 'development')[:7],
                answers_by_route={k: total(v) for k, v in sorted(routes.items())},
                model_calls=total(len(calls)), model_calls_ok=total(len(times)),
                model_median_ms=times[len(times) // 2] if len(times) >= SMALL else None,
                guide_articles=len(knowledge.articles()), guide_passages=len(knowledge.index().chunks))


@router.get('/status')
def status():
    with _lock:
        if not _saved or time.monotonic() - _saved['at'] > KEEP_SECONDS:
            _saved.update(at=time.monotonic(), value=read())
        return _saved['value']
