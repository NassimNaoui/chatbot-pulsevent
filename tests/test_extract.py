"""Tests unitaires de l'extraction, sans réseau ni vraie clé API.

    uv run python -m unittest discover -s tests -p test_extract.py -v

Les tests vérifient :
- Les huit départements d’Île-de-France envoyés à l’API.
- Le filtre temporel et les catégories passé/présent/futur.
- La conservation des filtres pendant la pagination.
- Le rejet des réponses invalides et des curseurs répétés.
- Les nouvelles tentatives après timeout et l’arrêt après trois échecs.
- L’absence de nouvelle tentative sur une erreur 403.
- La sauvegarde du JSON dans le dossier configuré.
"""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

import requests
from src.chatbot_pulsevent import extract as module


DEPARTEMENTS_IDF = [
    'Paris', 'Seine-et-Marne', 'Yvelines', 'Essonne',
    'Hauts-de-Seine', 'Seine-Saint-Denis', 'Val-de-Marne', "Val-d'Oise",
]
DATE_MINIMALE = '2025-10-17T00:00:00.000Z'


def page(events=None, after=None):
    return {'success': True, 'events': events or [], 'after': after}


def response(payload):
    """Simule une réponse HTTP réussie, sans contacter OpenAgenda."""
    result = Mock(ok=True, status_code=200)
    result.json.return_value = payload
    return result


class TestExtract(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw_dir = Path(temp.name)

        # La vraie configuration (.env et clés) n'est jamais instanciée.
        config_patch = patch.object(module, 'Config')
        config = config_patch.start()
        self.addCleanup(config_patch.stop)
        config.return_value.OPENAGENDA_API_KEY = 'cle-fictive'
        config.return_value.RAW_DATA_DIR = self.raw_dir

        get_patch = patch.object(module.requests, 'get')
        self.get = get_patch.start()
        self.addCleanup(get_patch.stop)
        self.get.return_value = response(page())

        sleep_patch = patch.object(module.time, 'sleep')
        self.sleep = sleep_patch.start()
        self.addCleanup(sleep_patch.stop)

        self.runner = module.Extract()

    def test_filtre_geographique_envoye_a_api(self):
        self.runner.process_batch()
        params = self.get.call_args.kwargs['params']
        # Vérifie exactement les huit départements, sans ajout ni doublon.
        self.assertCountEqual(params['adminLevel2[]'], DEPARTEMENTS_IDF)
        self.assertEqual(self.get.call_args.args[0], 'https://api.openagenda.com/v2/events')

    def test_filtre_temporel_envoye_a_api(self):
        self.runner.process_batch()
        params = self.get.call_args.kwargs['params']
        self.assertEqual(params['timings[gte]'], DATE_MINIMALE)
        self.assertCountEqual(params['relative[]'], ['passed', 'current', 'upcoming'])

    def test_pagination_conserve_les_filtres(self):
        pages = iter([page([{'uid': 1}], [123, 'abc']), page([{'uid': 2}])])
        sent = []

        def fake_get(url, **kwargs):
            # Snapshot : le script modifie le même dictionnaire à chaque page.
            sent.append(deepcopy(kwargs['params']))
            return response(next(pages))

        self.get.side_effect = fake_get
        result = self.runner.process_batch()
        self.assertEqual(result['events'], [{'uid': 1}, {'uid': 2}])
        self.assertIsNone(result['after'])
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0]['after'], [])
        self.assertEqual(sent[1]['after'], [123, 'abc'])
        for params in sent:
            self.assertCountEqual(params['adminLevel2[]'], DEPARTEMENTS_IDF)
            self.assertEqual(params['timings[gte]'], DATE_MINIMALE)
            self.assertCountEqual(params['relative[]'], ['passed', 'current', 'upcoming'])

    def test_reponse_invalide_refusee(self):
        for payload in [
            {'success': False, 'events': [], 'after': None},
            {'success': True, 'events': []},  # Curseur manquant.
            {'success': True, 'events': 'incorrect', 'after': None},
        ]:
            with self.subTest(payload=payload):
                self.get.return_value = response(payload)
                with self.assertRaises(ValueError):
                    self.runner.process_batch()

    def test_curseur_repete_arrete_la_pagination(self):
        self.get.return_value = response(page([{'uid': 1}], ['meme-curseur']))
        with self.assertRaisesRegex(ValueError, 'Curseur OpenAgenda répété'):
            self.runner.process_batch()
        self.assertEqual(self.get.call_count, 2)

    def test_timeout_suivi_d_une_reussite(self):
        self.get.side_effect = [requests.Timeout('Timeout simulé'), response(page([{'uid': 1}]))]
        result = self.runner.process_batch()
        self.assertEqual(result['events'], [{'uid': 1}])
        self.assertEqual(self.get.call_count, 2)
        self.sleep.assert_called_once_with(1)

    def test_arret_apres_trois_timeouts(self):
        self.get.side_effect = requests.Timeout('Timeout simulé')
        with self.assertRaises(requests.Timeout):
            self.runner.process_batch()
        self.assertEqual(self.get.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(1), call(2)])

    def test_erreur_403_sans_nouvelle_tentative(self):
        http_response = requests.Response()
        http_response.status_code = 403
        http_response._content = b'{"error": "forbidden"}'
        self.get.return_value = http_response
        with self.assertRaises(requests.HTTPError):
            self.runner.process_batch()
        self.get.assert_called_once()
        self.sleep.assert_not_called()

    def test_sauvegarde_json_dans_le_dossier_configure(self):
        payload = page([{'uid': 1, 'title': {'fr': 'Événement sportif'}}])
        self.runner.write_json(payload)
        path = self.raw_dir / 'openAgendaData.json'
        self.assertTrue(path.is_file())
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), payload)


if __name__ == '__main__':
    unittest.main()
