"""Draws the published model results with Plotly: docs/diagrams/model-results.png.

Run: uv run --no-project --with plotly --with kaleido evals/charts.py
The numbers come only from evals/results/models.json and evals/results/hisab_exam.json.
"""
import json
from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'evals' / 'results'
OURS, OTHERS, INK, MUTED, GRID = '#0f8a5f', '#4a6fd0', '#17231d', '#55635b', '#e3e9e5'
NAMES = {'hisab-lm-v3': 'Hisab-LM v3', 'hisab-lm-v2': 'Hisab-LM v2', 'hisab-lm': 'Hisab-LM v1', 'gemma3:12b': 'Gemma 3 12B',
         'gemma3:4b': 'Gemma 3 4B', 'llama3.2': 'Llama 3.2 3B', 'deepseek-r1:8b': 'DeepSeek-R1 8B', 'qwen3:4b': 'Qwen3 4B'}
LANGUAGES = {'en': 'English', 'bn': 'Bangla', 'bl': 'Banglish'}

models = sorted(json.loads((RESULTS / 'models.json').read_text('utf-8'))['models'], key=lambda m: m['passed'])
exam = {m['model']: m for m in json.loads((RESULTS / 'hisab_exam.json').read_text('utf-8'))['models']}

figure = make_subplots(rows=1, cols=2, column_widths=[0.54, 0.46], horizontal_spacing=0.13, subplot_titles=[
    'Same 60 cases, eight models: cases passed', 'Our 1,500-question exam: share passed'])
for label, colour, own in (('Our own fine-tunes', OURS, True), ('Open models as released', OTHERS, False)):
    rows = [m for m in models if m['model'].startswith('hisab') == own]
    figure.add_bar(row=1, col=1, orientation='h', name=label, marker=dict(color=colour, cornerradius=4), width=0.62,
                   y=[NAMES[m['model']] for m in rows], x=[m['passed'] for m in rows], text=[f"{m['passed']}" for m in rows],
                   textposition='outside', textfont=dict(color=INK), cliponaxis=False)


def share(model, language=None):
    passed, cases = (exam[model]['passed'], exam[model]['cases']) if language is None else map(int, exam[model]['languages'][language].split('/'))
    return 100 * passed / cases, f'{passed:,} of {cases:,}'


groups = ['Banglish', 'Bangla', 'English', 'All questions']
codes = {name: code for code, name in LANGUAGES.items()}
for model, opacity, offset in (('hisab-lm-v2', 0.38, -0.36), ('hisab-lm-v3', 1, 0.02)):
    values = [share(model, codes.get(g)) for g in groups]
    figure.add_bar(row=1, col=2, orientation='h', showlegend=False, marker=dict(color=OURS, opacity=opacity, cornerradius=4), width=0.34, offset=offset,
                   y=groups, x=[v[0] for v in values], text=[f"{model[-2:]}  {v[0]:.0f}%  ({v[1]})" for v in values],
                   textposition='outside', textfont=dict(color=INK), cliponaxis=False)
figure.update_yaxes(categoryorder='array', categoryarray=[NAMES[m['model']] for m in models], row=1, col=1)
figure.update_xaxes(range=[0, 66], tickvals=[0, 20, 40, 60], row=1, col=1)
figure.update_xaxes(range=[0, 150], tickvals=[0, 50, 100], ticksuffix='%', row=1, col=2)
figure.update_xaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED))
figure.update_yaxes(tickfont=dict(color=INK), showgrid=False, ticks='outside', ticklen=8, tickcolor='rgba(0,0,0,0)')
figure.update_annotations(font=dict(size=17, color=INK))
figure.update_layout(
    template='plotly_white', width=1400, height=640, barmode='overlay', font=dict(family='Segoe UI, Arial, sans-serif', size=15, color=INK),
    margin=dict(l=130, r=40, t=120, b=80), legend=dict(orientation='h', x=0, y=1.2, font=dict(size=15)))
figure.add_annotation(x=0, y=-0.14, xref='paper', yref='paper', showarrow=False, xanchor='left', font=dict(size=13, color=MUTED),
                      text='All questions are made up by the team. 4-bit models on one RTX 5060 Ti through Ollama. Every reply to the 60 cases is in evals/results/models.json.')
target = ROOT / 'docs' / 'diagrams' / 'model-results.png'
figure.write_image(target, scale=1.5)
print(target.relative_to(ROOT))
