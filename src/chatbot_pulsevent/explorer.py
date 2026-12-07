"""Affichage des sources RAG dans le CLI et exploration en mode debug.

Après chaque réponse, le chatbot affiche les fiches citées. En mode debug, il détaille
le plan, les filtres, les temps par étape, les tokens et toutes les fiches candidates
avec leur score. Les commandes ``/sources`` et ``/source <n|ID>`` permettent de les explorer.
"""
from __future__ import annotations

import textwrap

HELP = """Commandes :
  /sources          toutes les fiches candidates de la dernière réponse (citées ou non)
  /source <n|ID>    fiche complète : métadonnées, séances, score, texte intégral
  /debug            active ou désactive le mode debug (plan, filtres, temps, tokens)
  /reset            nouvelle conversation
  /aide             cette aide
  exit              quitter"""

STAGES = {'interpretation': 'interprétation', 'retrieval': 'recherche', 'generation': 'rédaction'}


def _dates(document):
    intervals = document.get('matching_intervals') or document.get('intervals') or []
    intervals = sorted({tuple(i) for i in intervals})  # nextTiming et lastTiming peuvent coïncider
    if not intervals:
        return document.get('dates') or 'date non renseignée'
    shown = ', '.join(a if a == b else f'{a} → {b}' for a, b in intervals[:2])
    return shown + (f' (+{len(intervals) - 2})' if len(intervals) > 2 else '')


def _place(document):
    return ', '.join(p for p in (document.get('venue'), document.get('city')) if p) or 'lieu non renseigné'


def _score(document):
    score = document.get('score')
    return f'{score:.2f}' if isinstance(score, (int, float)) else ' -- '


def candidates(answer):
    """Fiches candidates, dans l'ordre de la recherche ; les sources citées si rien d'autre."""
    return answer.retrieved or answer.sources


def format_sources(answer):
    """Sources citées, affichées après chaque réponse."""
    if not answer.sources:
        return ''
    lines = ['Sources :']
    for n, d in enumerate(answer.sources, 1):
        lines.append(f'  [{n}] {d.get("title", "?")} — {_place(d)} — {_dates(d)}  '
                     f'(fiche {d["id"]}, score {_score(d).strip()})')
    return '\n'.join(lines)


def format_candidates(answer):
    items = candidates(answer)
    if not items:
        return 'Aucune fiche retrouvée pour la dernière réponse.'
    cited = {d['id'] for d in answer.sources}
    mode = answer.diagnostics.get('retrieval_mode')
    header = {'semantic': 'similarité cosinus (FAISS)', 'calendar': 'tri par date, sans embedding'}
    lines = [f'Fiches candidates ({len(items)}) — {header.get(mode, "fiches déjà présentées")} :',
             '   n  score  fiche   titre']
    for n, d in enumerate(items, 1):
        mark = '✔' if d['id'] in cited else '·'
        lines.append(f'{mark} {n:>2}  {_score(d)}  {d["id"]:<6}  {d.get("title", "?")[:60]}'
                     f' — {d.get("city") or "?"} — {_dates(d)}')
    lines.append('✔ = citée dans la réponse. /source <n> pour lire une fiche.')
    return '\n'.join(lines)


def find(answer, key):
    items = candidates(answer)
    key = key.strip()
    if key.isdigit() and 1 <= int(key) <= len(items):
        return items[int(key) - 1]
    return next((d for d in items if d['id'].lower() == key.lower()), None)


def format_document(document, cited=False, width=100):
    text = document.get('text', '')
    lines = [
        f'━━ Fiche {document["id"]} {"(citée)" if cited else "(non citée)"} ━━',
        f'Titre       : {document.get("title", "")}',
        f'Score       : {_score(document).strip()}',
        f'Lieu        : {_place(document)}',
        f'Adresse     : {document.get("address") or "non renseignée"}',
        f'Dates       : {document.get("dates") or "non renseignées"}',
        f'Séances     : {_dates(document)}'
        + ('' if document.get('timings_complete') else '  (séances partielles)'),
    ]
    if document.get('uid'):
        lines.append(f'UID         : {document["uid"]}')
    lines.append(f'Texte indexé ({len(text)} caractères ; 1 800 premiers transmis au modèle) :')
    lines.extend(textwrap.fill(p, width, initial_indent='  ', subsequent_indent='  ')
                 for p in text.splitlines() if p.strip())
    return '\n'.join(lines)


def format_debug(answer):
    d = answer.diagnostics
    timings = d.get('timings_ms', {})
    detail = ' · '.join(f'{STAGES.get(k, k)} {v:.0f}' for k, v in timings.items())
    usage = d.get('usage', {})
    lines = ['── debug ' + '─' * 60,
             f'statut  : {answer.status} · {answer.elapsed_ms:.0f} ms' + (f' ({detail})' if detail else ''),
             (f'modèle  : {d.get("model")} · {usage.get("llm_calls", 0)} appel(s) LLM · '
              f'{usage.get("input_tokens", 0)} tokens entrée / {usage.get("output_tokens", 0)} sortie')]
    plan = d.get('plan')
    if plan:
        time = plan.get('time') or {}
        period = time.get('mode', '')
        if time.get('start') or time.get('end'):
            period += f' {time.get("start") or "…"} → {time.get("end") or "…"}'
        lines.append(f'plan    : action={plan["action"]} · query={plan.get("query")!r} · '
                     f'ville={plan.get("city")} · dépt={plan.get("department")} · période={period}'
                     + (f' · ids={plan["source_ids"]}' if plan.get('source_ids') else ''))
    if answer.filters:
        shown = ', '.join(f'{k}={v}' for k, v in answer.filters.items() if v) or 'aucun'
        lines.append(f'filtres : {shown}')
    if 'eligible_count' in d:
        lines.append(f'recherche : {d.get("retrieval_mode", "?")} · {d["eligible_count"]} fiches éligibles'
                     f' · seuil de score {d.get("min_score")}')
    for key in ('kind', 'warning', 'error', 'http_status'):
        if key in d:
            lines.append(f'{key:<8}: {d[key]}')
    if candidates(answer):
        lines.append(format_candidates(answer))
    return '\n'.join(lines)
