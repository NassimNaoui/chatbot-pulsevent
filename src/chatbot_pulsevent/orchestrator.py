"""Dialogue Mistral, filtres vérifiés localement et CLI compatible build/ask/chat."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

from . import explorer
from .rag import (
    DEFAULT_MODEL,
    PLANNER_HISTORY,
    RAG,
    MistralAPI,
    ModelResponseError,
    UsageTracker,
)
from .vectorstore import VectorStore, normalize

ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger(__name__)


@dataclass
class Answer:
    answer: str
    sources: list
    elapsed_ms: float
    status: str
    filters: dict
    diagnostics: dict = field(default_factory=dict)
    # Toutes les fiches candidates transmises au modèle (citées ou non), avec leur score.
    retrieved: list = field(default_factory=list)


def resolve_period(period, today):
    """Dates inclusives, calculées depuis le jour réel en Europe/Paris."""
    mode = period['mode']
    monday = today - timedelta(days=today.weekday())
    if mode == 'any':
        return None, None
    if mode == 'upcoming':
        return today, None
    if mode == 'today':
        return today, today
    if mode == 'tomorrow':
        return today + timedelta(days=1), today + timedelta(days=1)
    if mode == 'this_week':
        return today, monday + timedelta(days=6)
    if mode == 'next_week':
        return monday + timedelta(days=7), monday + timedelta(days=13)
    if mode == 'this_weekend':
        return max(today, monday + timedelta(days=5)), monday + timedelta(days=6)
    if mode == 'next_weekend':
        # Convention : week-end de la semaine suivante. « Ce week-end » = semaine actuelle.
        return monday + timedelta(days=12), monday + timedelta(days=13)
    if mode == 'range':
        try:
            start = date.fromisoformat(period['start']) if period.get('start') else None
            end = date.fromisoformat(period['end']) if period.get('end') else None
        except (TypeError, ValueError) as exc:
            raise ModelResponseError('impossible_calendar_date') from exc
        if start and end and start > end:
            raise ModelResponseError('reversed_date_range')
        return start, end
    raise ModelResponseError('unknown_time_mode')


def explicit_period(question):
    """Garde-fou des périodes communes, sans piloter le dialogue par regex."""
    q = normalize(question)
    # Une suppression demandée explicitement prime sur le mot « date ».
    if re.search(r'\b(toutes les dates|sans filtre de date|peu importe la date)\b', q):
        mode = 'any'
    elif re.search(r'\b(cette semaine)\b', q):
        mode = 'this_week'
    elif re.search(r'\b(semaine prochaine)\b', q):
        mode = 'next_week'
    elif re.search(r'\b(ce week end|ce weekend)\b', q):
        mode = 'this_weekend'
    elif re.search(r'\b(week end prochain|weekend prochain)\b', q):
        mode = 'next_weekend'
    elif re.search(r'\b(demain)\b', q):
        mode = 'tomorrow'
    elif re.search(r'\b(aujourd hui)\b', q):
        mode = 'today'
    elif re.search(r'\b(prochainement|bientot|a venir|prochains evenements|prochaines sorties)\b', q):
        mode = 'upcoming'
    else:
        return None
    # Laisser au modèle les négations, plages composées et dates explicitement précisées.
    if re.search(r'\b(pas|sauf|apres|avant|entre|jusqu)\b', q) or re.search(r'\d{4}-\d{2}-\d{2}', question):
        return None
    return {'mode': mode, 'start': None, 'end': None}


def json_filters(filters):
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in filters.items()}


def matching_intervals(document, start, end):
    """Revalidation des dates : ne pas se fier au texte dateRange affiché."""
    lower, upper = start or date.min, end or date.max
    matches = []
    for item in document.get('intervals', []):
        try:
            a, b = map(date.fromisoformat, item)
        except (TypeError, ValueError):
            continue
        if a <= b and a <= upper and b >= lower:
            matches.append([a.isoformat(), b.isoformat()])
    return sorted(matches)


class Orchestrator:
    """Une instance par conversation. L'index et la connexion sont réutilisés."""
    def __init__(self, store, api, budget_seconds=9.0, min_score=0.35, today_provider=None):
        if not 0 < budget_seconds < 10:
            raise ValueError('Le budget doit être entre 0 et 10 secondes.')
        self.rag = RAG(store, api, min_score)
        self.budget = budget_seconds
        self.today_provider = today_provider or (lambda: datetime.now(ZoneInfo('Europe/Paris')).date())
        self.history = []
        self.state = {}
        self.last_hits = []
        self.lock = asyncio.Lock()

    def reset(self):
        self.history.clear()
        self.state.clear()
        self.last_hits.clear()

    def _remember(self, question, answer):
        self.history = (self.history + [
            {'role': 'user', 'content': question[:2000]},
            # Réponse tronquée : assez pour suivre la conversation, sans regonfler chaque prompt.
            {'role': 'assistant', 'content': answer[:600]}])[-PLANNER_HISTORY:]

    def _verified_hits(self, hits, filters):
        verified = []
        for hit in hits:
            if filters.get('city') and normalize(hit.get('city', '')) != normalize(filters['city']):
                continue
            if filters.get('department') and self.rag.store.department(hit) != filters['department']:
                continue
            intervals = matching_intervals(hit, filters.get('start'), filters.get('end'))
            if (filters.get('start') or filters.get('end')) and not intervals:
                continue
            verified.append(dict(hit, matching_intervals=intervals))
        return verified

    async def ask(self, question, city=None, start=None, end=None):
        # Une session ne traite pas deux messages simultanément. Attente incluse dans elapsed_ms.
        started = time.perf_counter()
        try:
            await asyncio.wait_for(self.lock.acquire(), timeout=self.budget)
        except TimeoutError:
            return Answer('Je termine encore ta demande précédente. Réessaie dans un instant.', [],
                          round((time.perf_counter() - started) * 1000, 1), 'busy', {})
        try:
            return await self._ask(question, city, start, end, started)
        finally:
            self.lock.release()

    async def _ask(self, question, city, start, end, started):
        hits, filters, status = [], {}, 'ok'
        usage = UsageTracker()
        callbacks = [usage]
        diagnostics = {'stage': 'input', 'model': getattr(self.rag.api, 'model', None),
                       'min_score': self.rag.min_score, 'timings_ms': {}}
        source_output = []
        def result(text):
            self._remember(question, text)
            diagnostics['usage'] = usage.as_dict()
            return Answer(text, source_output, round((time.perf_counter()-started)*1000, 1),
                          status, json_filters(filters), diagnostics, list(hits))
        async def within_budget(call):
            remaining = self.budget - (time.perf_counter() - started)
            if remaining <= 0:
                raise TimeoutError()
            stage_started = time.perf_counter()
            try:
                return await asyncio.wait_for(call(), timeout=remaining)
            finally:
                timings = diagnostics['timings_ms']
                timings[diagnostics['stage']] = round(
                    timings.get(diagnostics['stage'], 0) + (time.perf_counter() - stage_started) * 1000, 1)
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
            return Answer('Pose une question de 1 à 2 000 caractères.', [], 0, 'invalid_input', {})
        question = question.strip()
        if normalize(question) in ('reset', 'nouvelle conversation'):
            self.reset()
            status = 'reset'
            return result('On repart de zéro. Quelle sortie te ferait plaisir ?')
        today = self.today_provider()
        diagnostics['today'] = today.isoformat()
        try:
            if start and end and end < start:
                raise ValueError('La date de fin doit être postérieure ou égale à la date de début.')
            diagnostics['stage'] = 'interpretation'
            planner_state = dict(self.state)
            # Les options CLI constituent du contexte connu dès l'interprétation.
            if city:
                planner_state.update(city=city, department=None)
            if start or end:
                planner_state['time'] = {'mode': 'range', 'start': start.isoformat() if start else None,
                                         'end': end.isoformat() if end else None}
            plan = await within_budget(lambda: self.rag.interpret(
                question, today.isoformat(), self.history, planner_state, self.last_hits,
                callbacks=callbacks))
            diagnostics['action'] = plan.action
            diagnostics['plan'] = asdict(plan)
            if plan.action == 'chat':
                status = 'chat'
                return result(plan.answer)
            # La période du dernier message fait autorité pour les formulations courantes.
            explicit = explicit_period(question)
            if explicit and plan.action != 'details':
                plan.time = explicit
            if city:
                plan.city, plan.department = city, None
            if start or end:
                plan.time = {'mode': 'range', 'start': start.isoformat() if start else None,
                             'end': end.isoformat() if end else None}
            resolved_start, resolved_end = resolve_period(plan.time, today)
            filters = {'city': plan.city, 'department': plan.department,
                       'start': resolved_start, 'end': resolved_end}
            if plan.action != 'details':
                # État complet, pas de fusion « v or ancien » qui empêcherait d'effacer un filtre.
                self.state = {'query': plan.query, 'city': plan.city, 'department': plan.department,
                              'time': plan.time, 'nearby': plan.nearby}
            if plan.nearby and not plan.city and plan.action != 'details':
                status = 'clarification'
                return result('Tu es dans quelle commune ? Je peux chercher dans cette ville ; je ne calcule pas encore les distances aux communes voisines.')
            if plan.action == 'clarify':
                status = 'clarification'
                return result(plan.answer)
            diagnostics['stage'] = 'retrieval'
            if plan.action == 'details':
                previous = {d['id']: d for d in self.last_hits}
                if not set(plan.source_ids).issubset(previous):
                    raise ModelResponseError('unknown_detail_reference')
                # Détails d'une fiche déjà montrée : pas une nouvelle recherche.
                hits = [previous[i] for i in plan.source_ids]
                filters = {}
            else:
                self.last_hits = []
                allowed = self.rag.store.eligible(**filters)
                diagnostics['eligible_count'] = len(allowed)
                if not allowed:
                    status = 'no_match'
                    return result('Je n’ai pas de sortie répertoriée pour ce lieu et cette période. On peut essayer d’autres dates ou élargir la zone ; cela ne veut pas dire qu’il n’y a rien sur place.')
                if plan.query is None:
                    # Une demande générale ne nécessite pas de similarité avec le mot « semaine ».
                    candidates = self._verified_hits([self.rag.store.documents[i] for i in allowed], filters)
                    lower = (resolved_start or today).isoformat()
                    candidates.sort(key=lambda d: (max(d['matching_intervals'][0][0], lower)
                                    if d['matching_intervals'] else '9999-12-31', d['id']))
                    hits = candidates[:5]
                    diagnostics['retrieval_mode'] = 'calendar'
                else:
                    hits = await within_budget(lambda: self.rag.retrieve(
                        plan.query, callbacks=callbacks, **filters))
                    hits = self._verified_hits(hits, filters)
                    diagnostics['retrieval_mode'] = 'semantic'
                diagnostics['candidate_ids'] = [d['id'] for d in hits]
                if not hits:
                    status = 'no_match'
                    return result('Je n’ai pas trouvé de sortie correspondant assez bien à ta recherche dans mon catalogue. Tu préfères élargir le thème ou la zone ?')
            diagnostics['stage'] = 'generation'
            text, kind, source_output = await within_budget(lambda: self.rag.answer(
                question, hits, today.isoformat(), self.history, json_filters(filters),
                callbacks=callbacks))
            diagnostics['kind'] = kind
            if kind == 'recommendations' and len(source_output) > 3:
                diagnostics['warning'] = f'too_many_recommendations ({len(source_output)})'
            # Respecter l'ordre de la réponse pour « le deuxième », pas l'ordre FAISS.
            self.last_hits = source_output
            if kind in ('clarification', 'no_match'):
                status = kind
            diagnostics['stage'] = 'complete'
            return result(text)
        except (TimeoutError, httpx.TimeoutException):
            status = 'timeout'
            reason = 'Je n’ai pas pu terminer ma réponse à temps.'
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            diagnostics['http_status'] = code
            diagnostics['api_message'] = exc.response.text[:1000]
            status = 'rate_limited' if code == 429 else 'api_error'
            reason = ('Le service a atteint sa limite de requêtes. Réessaie un peu plus tard.' if code == 429
                      else 'Je n’arrive pas à joindre mon service de réponse pour le moment.')
        except httpx.RequestError:
            status, reason = 'network_error', 'La connexion a été interrompue. Réessaie dans un instant.'
        except ModelResponseError as exc:
            status = 'model_error'
            diagnostics['error'] = str(exc)
            logger.warning('Pulsevent stage=%s error=%s', diagnostics['stage'], exc)
            reason = 'Je n’ai pas réussi à interpréter ou à formuler cette réponse correctement.'
        except ValueError as exc:
            status, reason = 'invalid_input', str(exc)
        source_output = hits[:3]
        if hits:
            self.last_hits = source_output
        return result(self.rag.fallback(hits, reason))


async def run(args):
    store = VectorStore.load(args.index_dir)
    api = MistralAPI(os.getenv('MISTRAL_API_KEY'), os.getenv('MISTRAL_MODEL', DEFAULT_MODEL))
    bot = Orchestrator(store, api, min_score=args.min_score)
    debug, last = args.debug, None
    if args.command == 'chat' and not args.json:
        print('Pulsevent — /aide pour les commandes (sources, debug).')
    try:
        while True:
            question = args.question if args.command == 'ask' else input('\nToi (exit pour quitter) > ')
            if question.lower() in ('exit', 'quit'):
                break
            command, _, argument = question.strip().partition(' ')
            if command in ('/aide', '/help'):
                print(explorer.HELP)
                continue
            if command == '/debug':
                debug = not debug
                print(f'Mode debug {"activé" if debug else "désactivé"}.')
                continue
            if command in ('/sources', '/source'):
                if last is None:
                    print('Pose d’abord une question.')
                elif command == '/sources' or not argument:
                    print(explorer.format_candidates(last))
                elif (document := explorer.find(last, argument)) is None:
                    print(f'Fiche « {argument} » introuvable : /sources liste les fiches disponibles.')
                else:
                    cited = document['id'] in {d['id'] for d in last.sources}
                    print(explorer.format_document(document, cited))
                continue
            answer = await bot.ask(question, city=args.city, start=args.start, end=args.end)
            last = answer
            if args.json:
                print(json.dumps(asdict(answer), ensure_ascii=False, indent=2))
            else:
                print(f'\n{answer.answer}')
                if sources := explorer.format_sources(answer):
                    print(f'\n{sources}')
                if debug:
                    print(f'\n{explorer.format_debug(answer)}')
                    if args.command == 'ask':
                        for document in explorer.candidates(answer):
                            cited = document['id'] in {d['id'] for d in answer.sources}
                            print(f'\n{explorer.format_document(document, cited)}')
            if args.command == 'ask':
                break
    finally:
        await api.close()


def main():
    load_dotenv(ROOT / '.env')
    parser = argparse.ArgumentParser(description='Pulsevent : FAISS + Mistral RAG')
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('build')
    build.add_argument('--pickle', type=Path, default=ROOT / 'data/processed/dataframe_with_vectors.pkl')
    build.add_argument('--raw', type=Path, default=None)
    build.add_argument('--index-dir', type=Path, default=ROOT / 'data/processed/faiss')
    for name in ('ask', 'chat'):
        cmd = sub.add_parser(name)
        if name == 'ask':
            cmd.add_argument('question')
        cmd.add_argument('--index-dir', type=Path, default=ROOT / 'data/processed/faiss')
        cmd.add_argument('--city')
        cmd.add_argument('--start', type=date.fromisoformat)
        cmd.add_argument('--end', type=date.fromisoformat)
        cmd.add_argument('--min-score', type=float, default=0.35)
        cmd.add_argument('--json', action='store_true')
        cmd.add_argument('--debug', action='store_true')
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING if getattr(args, 'debug', False) else logging.ERROR)
    if args.command == 'build':
        store = VectorStore.build(args.pickle, args.index_dir, args.raw)
        print(json.dumps(store.manifest, indent=2))
        if not args.raw:
            print('Attention : seules les séances nextTiming/lastTiming sont disponibles. Fournir --raw est recommandé.')
    else:
        try:
            asyncio.run(run(args))
        except (FileNotFoundError, ValueError) as exc:
            parser.exit(1, f'Erreur : {exc}\n')
        except (KeyboardInterrupt, EOFError):
            pass


if __name__ == '__main__':
    main()
