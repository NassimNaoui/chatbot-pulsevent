from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

import faiss
import numpy as np
import pandas as pd


def normalize(value):
    text = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


def clean(value):
    if isinstance(value, (list, dict)):
        return value
    return '' if value is None or pd.isna(value) else str(value)


def local_date(value, timezone='Europe/Paris'):
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            return None
        if stamp.tzinfo is not None:
            stamp = stamp.tz_convert(timezone or 'Europe/Paris')
        return stamp.date()
    except (ValueError, TypeError, KeyError):
        return None


class VectorStore:
    def __init__(self, index, documents, manifest):
        self.index, self.documents, self.manifest = index, documents, manifest
        if index.ntotal != len(documents) or index.d != manifest['dimension']:
            raise ValueError('Index et métadonnées incompatibles : reconstruire la base.')
        self.cities = sorted({d['city'] for d in documents if d['city']})

    @classmethod
    def build(cls, pickle_path, output_dir, raw_path=None):
        df = pd.read_pickle(pickle_path)
        required = {'mistral_vectors', 'full_context'}
        if not required.issubset(df.columns):
            raise ValueError(f'Colonnes nécessaires : {sorted(required)}')
        raw_by_slug = {}
        if raw_path:
            for event in json.loads(Path(raw_path).read_text(encoding='utf-8'))['events']:
                raw_by_slug.setdefault(event.get('slug'), []).append(event)
        vectors, documents, rejected = [], [], 0
        dimension = None
        for position, (_, row) in enumerate(df.iterrows()):
            try:
                vector = np.asarray(row['mistral_vectors'], dtype='float32')
                valid = (vector.ndim == 1 and vector.size > 0
                         and np.isfinite(vector).all() and np.linalg.norm(vector) > 0)
                if not valid:
                    raise ValueError('vecteur invalide')
            except (ValueError, TypeError):
                rejected += 1
                continue
            dimension = dimension or len(vector)
            if len(vector) != dimension:
                raise ValueError(f'Dimension incohérente à la ligne {position}.')
            candidates = raw_by_slug.get(clean(row.get('slug')), [])
            # Ne jamais associer arbitrairement deux événements au même slug.
            event = candidates[0] if len(candidates) == 1 else {}
            title = (event.get('title') or {}).get('fr') or clean(row.get('slug')).replace('-', ' ')
            timings = event.get('timings') or []
            complete = bool(timings)
            if not timings:
                timings = [{'begin': clean(row.get(f'{p}.begin')), 'end': clean(row.get(f'{p}.end'))}
                           for p in ('nextTiming', 'lastTiming')]
            timezone = clean(row.get('timezone')) or 'Europe/Paris'
            intervals = []
            for timing in timings:
                begin = local_date(timing.get('begin'), timezone)
                end = local_date(timing.get('end'), timezone) or begin
                if begin and end and end >= begin:
                    intervals.append([begin.isoformat(), end.isoformat()])
            documents.append({
                'id': f'E{position + 1}', 'uid': str(event.get('uid', '')),
                'department': (str((event.get('location') or {}).get('postalCode') or clean(row.get('location.postalCode')))[:2]),
                'title': title, 'city': clean(row.get('location.city')),
                'venue': clean(row.get('location.name')), 'address': clean(row.get('location.address')),
                'dates': clean(row.get('dateRange')), 'intervals': intervals,
                'timings_complete': complete, 'timezone': timezone,
                'text': clean(row['full_context']),
            })
            vectors.append(vector)
        if not vectors:
            raise ValueError('Aucun vecteur valide dans le pickle.')
        matrix = np.ascontiguousarray(vectors, dtype='float32')
        faiss.normalize_L2(matrix)
        index = faiss.IndexFlatIP(matrix.shape[1])
        index.add(matrix)
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        # Construire hors du processus de service, puis recharger celui-ci.
        faiss.write_index(index, str(output / 'events.faiss'))
        payload = json.dumps(documents, ensure_ascii=False).encode('utf-8')
        (output / 'documents.json').write_bytes(payload)
        manifest = {'version': 1, 'embedding_model': 'mistral-embed', 'dimension': index.d,
                    'count': index.ntotal, 'rejected': rejected,
                    'created_at': datetime.now().isoformat(),
                    'documents_sha256': hashlib.sha256(payload).hexdigest(),
                    'index_sha256': hashlib.sha256((output / 'events.faiss').read_bytes()).hexdigest()}
        (output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        return cls(index, documents, manifest)

    @classmethod
    def load(cls, directory):
        directory = Path(directory)
        manifest = json.loads((directory / 'manifest.json').read_text())
        if manifest['version'] != 1 or manifest['embedding_model'] != 'mistral-embed':
            raise ValueError('Version ou modèle incompatible.')
        for filename, key in [('documents.json', 'documents_sha256'), ('events.faiss', 'index_sha256')]:
            if hashlib.sha256((directory / filename).read_bytes()).hexdigest() != manifest[key]:
                raise ValueError(f'Fichier modifié ou corrompu : {filename}')
        return cls(faiss.read_index(str(directory / 'events.faiss')),
                   json.loads((directory / 'documents.json').read_text()), manifest)

    def eligible(self, city=None, start=None, end=None, department=None):
        if start and end and end < start:
            raise ValueError('La date de fin précède la date de début.')
        lower, upper = (start or date.min).isoformat(), (end or date.max).isoformat()
        return [i for i, d in enumerate(self.documents)
                if (not city or normalize(d['city']) == normalize(city))
                and (not department or self.department(d) == str(department))
                and (not (start or end) or any(a <= upper and b >= lower for a, b in d['intervals']))]

    @staticmethod
    def department(document):
        # Anciennes bases : déduire seulement un code postal explicite dans l'adresse.
        if document.get('department'):
            return document['department']
        codes = re.findall(r'\b(\d{5})\b', document.get('address', ''))
        return codes[0][:2] if len(set(codes)) == 1 else None

    def search(self, vector, k=5, city=None, start=None, end=None, department=None, min_score=0.35):
        if k < 1:
            raise ValueError('k doit être positif.')
        query = np.asarray(vector, dtype='float32').reshape(1, -1)
        if query.shape[1] != self.index.d or not np.isfinite(query).all() or np.linalg.norm(query) == 0:
            raise ValueError('Embedding de question invalide/incompatible.')
        faiss.normalize_L2(query)
        allowed = set(self.eligible(city, start, end, department))
        if not allowed:
            return []
        # Recherche exacte sur tous les candidats avant filtrage : aucun événement
        # pertinent perdu parce que les premiers voisins étaient dans une autre ville.
        scores, ids = self.index.search(query, self.index.ntotal)
        hits = []
        for score, idx in zip(scores[0], ids[0]):
            if int(idx) in allowed and score >= min_score:
                hits.append(dict(self.documents[int(idx)], score=float(score)))
                if len(hits) == k:
                    break
        return hits
