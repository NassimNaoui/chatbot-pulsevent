"""Tests du RAG LangChain et de l'exploration des sources, sans réseau ni clé.

    PYTHONPATH=src uv run python -m unittest discover -s tests -p test_rag.py -v

Le chat model et les embeddings sont des modèles factices LangChain ; l'index FAISS est réel.
"""
import asyncio
import json
import unittest
from datetime import date

import faiss
import numpy as np
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from chatbot_pulsevent import explorer
from chatbot_pulsevent.orchestrator import Orchestrator
from chatbot_pulsevent.rag import EventRetriever, MistralAPI
from chatbot_pulsevent.vectorstore import VectorStore

TODAY = date(2026, 12, 6)
EMBEDDINGS = DeterministicFakeEmbedding(size=16)
DOCUMENTS = [
    {'id': 'E1', 'uid': '1', 'department': '75', 'title': 'Concert de jazz au Baiser Salé',
     'city': 'Paris', 'venue': 'Le Baiser Salé', 'address': '58 rue des Lombards, 75001 Paris',
     'dates': 'Jeudi 10 décembre', 'intervals': [['2026-12-10', '2026-12-10']] * 2,
     'timings_complete': False, 'timezone': 'Europe/Paris', 'text': 'Concert de jazz à Paris'},
    {'id': 'E2', 'uid': '2', 'department': '78', 'title': 'Exposition Marie-Antoinette',
     'city': 'Versailles', 'venue': 'Château', 'address': '78000 Versailles',
     'dates': 'Décembre', 'intervals': [['2026-12-01', '2027-01-31']],
     'timings_complete': True, 'timezone': 'Europe/Paris', 'text': 'Exposition au château de Versailles'},
    {'id': 'E3', 'uid': '3', 'department': '75', 'title': 'Ancien concert',
     'city': 'Paris', 'venue': 'Salle', 'address': '75011 Paris',
     'dates': 'Octobre', 'intervals': [['2026-10-01', '2026-10-01']],
     'timings_complete': True, 'timezone': 'Europe/Paris', 'text': 'Concert de jazz à Paris'},
]


def store():
    matrix = np.asarray(EMBEDDINGS.embed_documents([d['text'] for d in DOCUMENTS]), dtype='float32')
    faiss.normalize_L2(matrix)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    return VectorStore(index, DOCUMENTS, {'dimension': matrix.shape[1]})


def plan(action='search', answer=None, query=None, city=None, department=None,
         mode='upcoming', source_ids=()):
    return json.dumps({'action': action, 'answer': answer, 'query': query, 'city': city,
                       'department': department, 'time': {'mode': mode, 'start': None, 'end': None},
                       'nearby': False, 'source_ids': list(source_ids)})


def bot(*replies):
    messages = [r if isinstance(r, AIMessage) else
                AIMessage(content=r, usage_metadata={'input_tokens': 100, 'output_tokens': 20,
                                                     'total_tokens': 120}) for r in replies]
    api = MistralAPI(None, model='fake', chat=GenericFakeChatModel(messages=iter(messages)),
                     embeddings=EMBEDDINGS)
    return Orchestrator(store(), api, min_score=0.1, today_provider=lambda: TODAY)


def ask(orchestrator, question):
    return asyncio.run(orchestrator.ask(question))


class LangChainRAGTest(unittest.TestCase):
    def test_off_topic_question_is_answered_without_sources(self):
        answer = ask(bot(plan('chat', answer='Je ne donne pas de recettes, mais je peux te trouver une sortie !')),
                     'La recette de la blanquette de veau ?')
        self.assertEqual(answer.status, 'chat')
        self.assertEqual(answer.sources, [])
        self.assertEqual(answer.retrieved, [])
        self.assertEqual(answer.diagnostics['usage']['llm_calls'], 1)

    def test_search_returns_cited_sources_and_all_candidates(self):
        reply = json.dumps({'kind': 'recommendations', 'answer': 'Un concert jeudi au Baiser Salé.',
                            'source_ids': ['E1']})
        answer = ask(bot(plan(query='Concert de jazz à Paris', city='Paris', mode='next_week'), reply),
                     'Du jazz à Paris la semaine prochaine ?')
        self.assertEqual(answer.status, 'ok')
        self.assertEqual([d['id'] for d in answer.sources], ['E1'])
        # E3 a le même texte mais aucune séance la semaine prochaine : filtré.
        self.assertEqual([d['id'] for d in answer.retrieved], ['E1'])
        self.assertAlmostEqual(answer.retrieved[0]['score'], 1.0, places=4)
        d = answer.diagnostics
        self.assertEqual(d['plan']['action'], 'search')
        self.assertEqual(d['retrieval_mode'], 'semantic')
        self.assertEqual(set(d['timings_ms']), {'interpretation', 'retrieval', 'generation'})
        self.assertEqual(d['usage'], {'llm_calls': 2, 'input_tokens': 200, 'output_tokens': 40})
        self.assertEqual(answer.filters['start'], '2026-12-07')

    def test_more_than_three_recommendations_are_kept_with_a_warning(self):
        reply = json.dumps({'kind': 'recommendations', 'answer': 'Quatre idées.',
                            'source_ids': ['E1', 'E2', 'E3', 'E4']})
        hits = [dict(DOCUMENTS[0], id=f'E{i}') for i in range(1, 6)]
        orchestrator = bot(reply)
        _text, kind, sources = asyncio.run(orchestrator.rag.answer('Du jazz ?', hits, TODAY.isoformat()))
        self.assertEqual((kind, [d['id'] for d in sources]), ('recommendations', ['E1', 'E2', 'E3', 'E4']))

    def test_invalid_json_falls_back_to_model_error(self):
        answer = ask(bot('pas du json'), 'Bonjour')
        self.assertEqual(answer.status, 'model_error')
        self.assertEqual(answer.diagnostics['error'], 'invalid_json')

    def test_truncated_generation_is_rejected(self):
        truncated = AIMessage(content='{"action":', response_metadata={'finish_reason': 'length'})
        answer = ask(bot(truncated), 'Bonjour')
        self.assertEqual(answer.status, 'model_error')
        self.assertEqual(answer.diagnostics['error'], 'truncated_generation')

    def test_retriever_returns_langchain_documents_with_scores(self):
        retriever = EventRetriever(store=store(), embeddings=EMBEDDINGS, k=5, min_score=0.1)
        docs = asyncio.run(retriever.ainvoke('Exposition au château de Versailles', city='Versailles'))
        self.assertEqual([d.metadata['id'] for d in docs], ['E2'])
        self.assertEqual(docs[0].page_content, DOCUMENTS[1]['text'])
        self.assertGreater(docs[0].metadata['score'], 0.99)


class ExplorerTest(unittest.TestCase):
    def setUp(self):
        reply = json.dumps({'kind': 'recommendations', 'answer': 'Voici.', 'source_ids': ['E2']})
        self.answer = ask(bot(plan(query='Exposition au château de Versailles'), reply), 'Une expo ?')

    def test_sources_are_listed_after_the_answer(self):
        text = explorer.format_sources(self.answer)
        self.assertIn('[1] Exposition Marie-Antoinette — Château, Versailles', text)
        self.assertIn('fiche E2', text)

    def test_candidates_mark_cited_documents(self):
        lines = explorer.format_candidates(self.answer).splitlines()
        self.assertTrue(any(line.startswith('✔') and 'E2' in line for line in lines))
        self.assertTrue(any(line.startswith('·') for line in lines))

    def test_find_by_position_or_id(self):
        self.assertEqual(explorer.find(self.answer, '1')['id'], self.answer.retrieved[0]['id'])
        self.assertEqual(explorer.find(self.answer, 'e2')['id'], 'E2')
        self.assertIsNone(explorer.find(self.answer, '99'))

    def test_document_and_debug_views(self):
        document = explorer.format_document(explorer.find(self.answer, 'E2'), cited=True)
        self.assertIn('Fiche E2 (citée)', document)
        self.assertIn('Exposition au château de Versailles', document)
        debug = explorer.format_debug(self.answer)
        self.assertIn('action=search', debug)
        self.assertIn('2 appel(s) LLM', debug)

    def test_duplicate_intervals_are_shown_once(self):
        self.assertEqual(explorer._dates(DOCUMENTS[0]), '2026-12-10')


if __name__ == '__main__':
    unittest.main()
