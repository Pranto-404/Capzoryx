"""Review a statement locally on the API, then book selected cash rows one at a time."""
import base64
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field

from api.app import security as sec
from api.app.accounts import today_bd
from api.app.contracts import Contract, Currency, ISODate, RecordId
from api.app.currencies import CURRENCIES
from api.app.inputs import InputRecord, append_cash_rows, append_record
from api.app.receivables import apply_receipt, customer_book, owner_transaction
from api.app.routes import db_connection, principal
from api.app.services.finance import fingerprint
from api.app.services.statements import MAPPINGS

router=APIRouter(prefix='/api/statements')
SLOT=threading.BoundedSemaphore(1)
NAMESPACE=uuid.UUID('609f2073-0189-47d8-b217-47ed0a41f714')
HASH=r'^[a-f0-9]{64}$'


def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS statement_imports(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,file_hash TEXT NOT NULL,
        layout TEXT NOT NULL,rows_total INTEGER NOT NULL,rows_new INTEGER NOT NULL,rows_duplicate INTEGER NOT NULL,
        rows_review INTEGER NOT NULL,created_at INTEGER NOT NULL,UNIQUE(business_id,file_hash));
      CREATE TABLE IF NOT EXISTS statement_rows(business_id TEXT NOT NULL,row_hash TEXT NOT NULL,economics_hash TEXT NOT NULL,
        import_id TEXT NOT NULL REFERENCES statement_imports(id),cash_record_id TEXT NOT NULL,PRIMARY KEY(business_id,row_hash),
        UNIQUE(business_id,cash_record_id));
    """)


class Upload(Contract):
    expected_business_id: RecordId
    expected_user_id: RecordId
    data: str = Field(min_length=1,max_length=4194000)
    layout: Literal['csv','xlsx','pdf']
    currency: Currency
    date_order: Literal['DMY','MDY']='DMY'
    account_label: str = Field(min_length=1,max_length=64)
    kind: Literal['statement','journal']='statement'


class ReviewFile(Contract):
    file_hash: str = Field(pattern=HASH)
    layout: Literal['csv','xlsx','pdf']
    currency: Currency
    account_hash: str = Field(pattern=HASH)
    rows_total: int = Field(strict=True,gt=0,le=20000)
    rows_duplicate: int = Field(strict=True,ge=0,le=20000)
    rows_review: int = Field(strict=True,ge=0,le=20000)
    kind: Literal['statement','journal']='statement'


class Match(Contract):
    receivable_id: RecordId
    open_minor: int = Field(strict=True,gt=0,le=10**12)


class ReviewRow(Contract):
    line: int=Field(strict=True,gt=0,le=20030)
    row_hash: str=Field(pattern=HASH)
    day: ISODate
    signed: int=Field(strict=True,ge=-(10**12),le=10**12)
    needs_review: bool = Field(strict=True)
    matches: list[Match] = Field(default_factory=list,max_length=5)


class Confirm(Contract):
    file: ReviewFile
    row: ReviewRow
    signature: str = Field(pattern=HASH)
    verified_distinct: bool = Field(default=False,strict=True)
    receivable_id: RecordId | None = None
    checked_receivable: bool = Field(default=False,strict=True)


def decode(upload):
    try:
        raw=base64.b64decode(upload.data,validate=True)
    except (ValueError,TypeError):
        sec.fail(422,'STATEMENT_INVALID_BASE64')
    if not SLOT.acquire(timeout=0.2):
        sec.fail(503,'STATEMENT_READER_BUSY')
    try:
        # Parsing runs without application credentials, with separate CPU/memory limits.
        worker=os.path.join(os.path.dirname(__file__),'services','statements.py')
        result=subprocess.run([sys.executable,'-I',worker,upload.layout,upload.currency,
                               str(CURRENCIES[upload.currency]['digits']),upload.date_order,upload.kind],
                              input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={'LANG':'C.UTF-8'},
                              timeout=18)
        if result.returncode or len(result.stdout)>12*1024*1024:
            sec.fail(422,'STATEMENT_READER_LIMIT')
        data=json.loads(result.stdout)
        if 'error' in data:sec.fail(422,data['error'])
        return hashlib.sha256(raw).hexdigest(),data['rows']
    except (subprocess.TimeoutExpired,ValueError):
        sec.fail(422,'STATEMENT_READER_LIMIT')
    finally:
        SLOT.release()


def economics(row):
    return hashlib.sha256(sec.canonical([str(row['day']),row['signed']]).encode()).hexdigest()


def token(actor,manifest,row):
    return sec.signature('statement-review-v1',[actor.business_id,actor.user_id,manifest,row])


def cash_keys(ds):
    return {(str(event.effective_on),event.amount_minor*(1 if event.direction=='inflow' else -1))
            for event in ds.events if event.status=='cleared'}


def reconcile(rows):
    """What the file says moved, and whether its own first and last balance agree with that. Rows that could not be read show up as a difference."""
    read=[r for r in rows if 'signed' in r and r.get('reason')!='OPENING_BALANCE']
    out=dict(money_in_minor=sum(r['signed'] for r in read if r['signed']>0),money_out_minor=-sum(r['signed'] for r in read if r['signed']<0),
             opening_minor=None,closing_minor=None,difference_minor=None)
    if read and all(r.get('balance') is not None for r in read):
        def ends(group):
            opening,closing=group[0]['balance']-group[0]['signed'],group[-1]['balance']
            return opening,closing,closing-opening-sum(r['signed'] for r in group)
        ways=[ends(read)] if read[0]['day']<read[-1]['day'] else [ends(read[::-1])] if read[0]['day']>read[-1]['day'] else [ends(read),ends(read[::-1])]
        out.update(zip(('opening_minor','closing_minor','difference_minor'),min(ways,key=lambda w:abs(w[2]))))
    return out


STATES=('MATCHED','NEEDS_REVIEW','UNMATCHED','REJECTED')


def state(status,match_basis):
    """Matched: already in the books. Unmatched: new to them. The owner decides on the rest."""
    if status=='duplicate':return 'MATCHED'
    if status=='blocked':return 'REJECTED'
    return 'NEEDS_REVIEW' if status=='review' or match_basis else 'UNMATCHED'


class OpenReceivables:
    """Suggest exact invoice references or exact balances. Never pick between same-amount bills."""
    def __init__(self, book):
        self.by_number = defaultdict(list)
        self.by_amount = defaultdict(list)
        customers = {c['id']: c['name'] for c in book['customers']}
        self.details = {}
        for debt in sorted(book['receivables'], key=lambda d:(d['issued_on'],d['id'])):
            if debt['open_minor'] <= 0:
                continue
            key = (debt['issued_on'],debt['id'])
            self.by_amount[debt['open_minor']].append(key)
            if debt['number']:
                self.by_number[debt['number'].strip().casefold()].append(key)
            self.details[debt['id']] = dict(customer_name=customers.get(debt['customer_id']),
                number=debt['number'],due_on=debt['due_on'],open_minor=debt['open_minor'])

    def suggest(self, row):
        reference = self.by_number.get(row['ref'])
        choices = reference if reference is not None else self.by_amount.get(row['signed'], [])
        # Never return an arbitrary subset of many plausible bills.
        stop = bisect_right(choices,(row['day'],'\uffff'))
        if stop > 5:
            return [], 'many'
        matches = [dict(receivable_id=identity,open_minor=self.details[identity]['open_minor'])
                   for _,identity in choices[:stop] if self.details[identity]['open_minor'] >= row['signed']]
        return matches, ('reference' if reference else 'amount') if matches else None


@router.post('/preview')
def preview(body: Upload,actor=Depends(principal),db=Depends(db_connection)):
    if actor.role!='owner':sec.fail(403,'OWNER_REQUIRED')
    if actor.business_id!=body.expected_business_id or actor.user_id!=body.expected_user_id:
        sec.fail(409,'STATEMENT_WORKSPACE_CHANGED')
    sec.budget(db,'statement-reader:'+actor.user_id,12)
    file_hash,decoded=decode(body)
    with owner_transaction(db,actor) as current:
        business=current.business_id
        if business!=body.expected_business_id or current.user_id!=body.expected_user_id:
            sec.fail(409,'STATEMENT_WORKSPACE_CHANGED')
        ds=sec.runtime_dataset(db,business)
        if ds.currency!=body.currency:sec.fail(422,'IMPORT_CURRENCY_MISMATCH')
        existing=cash_keys(ds)
        account_hash=sec.signature('statement-account',[business,' '.join(body.account_label.casefold().split())])
        linked=dict(db.execute('SELECT row_hash,economics_hash FROM statement_rows WHERE business_id=?',(business,)).fetchall())
        prior_file=db.execute('SELECT id,rows_new FROM statement_imports WHERE business_id=? AND file_hash=?',(business,file_hash)).fetchone()
        # Reusing a file with a different mapping can hide duplicates across manual imports.
        manifest_id='statement-'+str(uuid.uuid5(NAMESPACE,sec.canonical([business,file_hash,body.layout,account_hash,body.date_order,body.currency,*(['journal'] if body.kind=='journal' else [])])))
        if prior_file and prior_file[0]!=manifest_id:sec.fail(409,'STATEMENT_MAPPING_CHANGED')
        ids=[];signatures=[]
        for row in decoded:
            if 'signed' not in row:
                ids.append(None);signatures.append(None);continue
            # For rows without an issuer reference include the running balance when available.
            key=['ref',row['ref']] if row['ref'] else ['cash',row['day'],row['signed'],row['balance']]
            ids.append(sec.signature('statement-row',[business,account_hash,key]))
            signatures.append((row['day'],row['signed']))
        counts=Counter(ids);shapes=Counter(signatures)
        file_rows=[];held=0;duplicates=0
        book=None; suggested={}
        for row,identity,shape in zip(decoded,ids,signatures):
            status='new';reason=row.get('reason');review=None;match_basis=None
            if reason:status='blocked'
            elif row['day']<str(ds.opening_on) or row['day']>str(today_bd()):status,reason='blocked','DATE_OUTSIDE_WORKSPACE'
            elif identity in linked:
                if economics(row)==linked[identity]:status,reason='duplicate','ALREADY_IMPORTED'
                else:status,reason='blocked','REFERENCE_CONFLICT'
            elif counts[identity]>1:
                status,reason='blocked','REPEATED_IDENTITY_IN_FILE'
            elif shape in existing or shapes[shape]>1:
                status,reason='review','SIMILAR_CASH_ENTRY'
            if status in {'new','review'}:
                review=dict(line=row['line'],row_hash=identity,day=row['day'],signed=row['signed'],needs_review=status=='review')
                if row['signed'] > 0:
                    if book is None:
                        book=OpenReceivables(customer_book(db,business))
                    matches,match_basis=book.suggest(row)
                    if matches:
                        review['matches']=matches
                        for match in matches:
                            key=match['receivable_id']
                            suggested[key]=book.details[key]
            held+=status in {'review','blocked'};duplicates+=status=='duplicate'
            file_rows.append(dict(line=row['line'],day=row.get('day'),signed=row.get('signed'),status=status,state=state(status,match_basis),reason=reason,review=review,match_basis=match_basis))
        manifest=dict(file_hash=file_hash,layout=body.layout,currency=body.currency,account_hash=account_hash,
                      rows_total=len(file_rows),rows_duplicate=duplicates,rows_review=held,kind=body.kind)
        # Include the date-order mapping in the signed manifest via the per-import identifier.
        for row in file_rows:
            if row['review']:
                row['signature']=token(current,[manifest,manifest_id],row['review'])
        found=Counter(row['state'] for row in file_rows)
        return dict(file=manifest,import_id=manifest_id,rows=file_rows,mapping=MAPPINGS[body.kind],states={s:found[s] for s in STATES},totals=reconcile(decoded),suggested_receivables=suggested,imported_count=prior_file[1] if prior_file else 0,simulation_only=True)


class ConfirmRow(Confirm):
    import_id: str = Field(pattern=r'^statement-[0-9a-f-]{36}$')


def _check(db,current,body,keys):
    """Everything that must hold before a reviewed row may be written. Returns the saved row when it was written before."""
    manifest=body.file.model_dump(mode='json');row=body.row.model_dump(mode='json',exclude_unset=True)
    if not hmac.compare_digest(token(current,[manifest,body.import_id],row),body.signature):
        sec.fail(409,'STATEMENT_REVIEW_EXPIRED')
    selected = next((m for m in body.row.matches if m.receivable_id==body.receivable_id),None)
    if body.receivable_id:
        if not body.checked_receivable or body.row.signed<=0 or selected is None:
            sec.fail(422,'STATEMENT_RECEIVABLE_CONFIRMATION_REQUIRED')
    elif body.checked_receivable:
        sec.fail(422,'STATEMENT_RECEIVABLE_CONFIRMATION_REQUIRED')
    previous=db.execute("""SELECT r.economics_hash,r.cash_record_id,s.receivable_id FROM statement_rows r
        LEFT JOIN receivable_settlements s ON s.business_id=r.business_id AND s.cash_record_id=r.cash_record_id
        WHERE r.business_id=? AND r.row_hash=?""",(current.business_id,body.row.row_hash)).fetchone()
    if previous:
        if previous[0]!=economics(row):sec.fail(409,'STATEMENT_REFERENCE_CONFLICT')
        if previous[2]!=body.receivable_id:sec.fail(409,'STATEMENT_RECEIVABLE_CONFLICT')
        return dict(cash_record_id=previous[1],receivable_id=previous[2],replayed=True,simulation_only=True),None
    if (body.row.needs_review or (str(body.row.day),body.row.signed) in keys) and not body.verified_distinct:
        sec.fail(409,'STATEMENT_VERIFY_DISTINCT')
    return None,selected


def _open_import(db,business,file,import_id):
    prior=db.execute('SELECT id FROM statement_imports WHERE business_id=? AND file_hash=?',(business,file.file_hash)).fetchone()
    if prior and prior[0]!=import_id:sec.fail(409,'STATEMENT_MAPPING_CHANGED')
    if not prior:
        db.execute('INSERT INTO statement_imports VALUES(?,?,?,?,?,?,?,?,?)',
                   (import_id,business,file.file_hash,file.layout,file.rows_total,0,file.rows_duplicate,file.rows_review,sec.now()))


def _request(business,row):
    return str(uuid.uuid5(NAMESPACE,business+':'+row.row_hash))


def _settle(db,current,row,selected):
    """Write one receipt against the bill the owner chose."""
    latest=db.execute('SELECT open_minor FROM receivable_balances WHERE business_id=? AND id=?',(current.business_id,selected.receivable_id)).fetchone()
    if not latest or latest[0]!=selected.open_minor:
        sec.fail(409,'STATEMENT_RECEIVABLE_CHANGED')
    request=_request(current.business_id,row)
    return apply_receipt(db,current,selected.receivable_id,row.signed,row.day,request,request)[1]


@router.post('/confirm')
def confirm(body: ConfirmRow,actor=Depends(principal),db=Depends(db_connection)):
    with owner_transaction(db,actor) as current:
        business=current.business_id
        ds=sec.original_dataset(db,business)
        saved,selected=_check(db,current,body,cash_keys(sec.runtime_dataset(db,business)))
        if saved:return saved
        if ds.currency!=body.file.currency:sec.fail(409,'IMPORT_CURRENCY_MISMATCH')
        _open_import(db,business,body.file,body.import_id)
        if selected:
            cash=_settle(db,current,body.row,selected)
        else:
            saved=append_record(db,current,InputRecord(request_id=_request(business,body.row),expected_revision=fingerprint(ds),
                                kind='cash',direction='inflow' if body.row.signed>0 else 'outflow',
                                amount_minor=abs(body.row.signed),effective_on=body.row.day))
            if saved['replayed']:sec.fail(409,'CASH_REQUEST_ALREADY_USED')
            cash=saved['source_id']
        db.execute('INSERT INTO statement_rows VALUES(?,?,?,?,?)',(business,body.row.row_hash,economics(body.row.model_dump(mode='json')),body.import_id,cash))
        db.execute('UPDATE statement_imports SET rows_new=rows_new+1 WHERE business_id=? AND id=?',(business,body.import_id))
        sec.audit(db,current,body.import_id,'STATEMENT_ROW_IMPORTED',dict(line=body.row.line,cash_record_id=cash,receivable_id=body.receivable_id))
        return dict(cash_record_id=cash,receivable_id=body.receivable_id,replayed=False,simulation_only=True)


class ChosenRow(Contract):
    row: ReviewRow
    signature: str = Field(pattern=HASH)
    verified_distinct: bool = Field(default=False,strict=True)
    receivable_id: RecordId | None = None
    checked_receivable: bool = Field(default=False,strict=True)


class ConfirmAll(Contract):
    file: ReviewFile
    import_id: str = Field(pattern=r'^statement-[0-9a-f-]{36}$')
    rows: list[ChosenRow] = Field(min_length=1,max_length=500)


@router.post('/confirm-all')
def confirm_all(body: ConfirmAll,actor=Depends(principal),db=Depends(db_connection)):
    """Every chosen row, or none of them. Sending the same rows again changes nothing."""
    if len({r.row.row_hash for r in body.rows})!=len(body.rows):sec.fail(422,'STATEMENT_ROW_TWICE')
    if sum(r.receivable_id is not None for r in body.rows)>40:sec.fail(422,'STATEMENT_TOO_MANY_BILLS_AT_ONCE')
    with owner_transaction(db,actor) as current:
        business=current.business_id
        ds=sec.runtime_dataset(db,business)
        if ds.currency!=body.file.currency:sec.fail(409,'IMPORT_CURRENCY_MISMATCH')
        keys=cash_keys(ds);plain=[];bills=[];known=0
        for chosen in body.rows:
            one=ConfirmRow(file=body.file,import_id=body.import_id,**chosen.model_dump(exclude_unset=True))
            saved,selected=_check(db,current,one,keys)
            if saved:known+=1
            elif selected:bills.append((chosen.row,selected))
            else:plain.append(chosen.row)
        if not plain and not bills:
            return dict(saved=0,already=known,replayed=True,simulation_only=True)
        _open_import(db,business,body.file,body.import_id)
        written=[];revision={}
        if plain:
            cash,revision=append_cash_rows(db,current,[(_request(business,r),r.day,r.signed) for r in plain])
            written+=zip(plain,cash)
        written+=[(row,_settle(db,current,row,selected)) for row,selected in bills]
        db.executemany('INSERT INTO statement_rows VALUES(?,?,?,?,?)',
                       [(business,row.row_hash,economics(row.model_dump(mode='json')),body.import_id,cash) for row,cash in written])
        db.execute('UPDATE statement_imports SET rows_new=rows_new+? WHERE business_id=? AND id=?',(len(written),business,body.import_id))
        sec.audit(db,current,body.import_id,'STATEMENT_ROWS_IMPORTED',dict(rows=len(written),linked_to_bills=len(bills),file_sha256=body.file.file_hash,
                  mapping=MAPPINGS[body.file.kind],money_in_minor=sum(r.signed for r,_ in written if r.signed>0),
                  money_out_minor=-sum(r.signed for r,_ in written if r.signed<0),**revision))
        return dict(saved=len(written),already=known,replayed=False,simulation_only=True)
