# Pulsevent — chatbot RAG sur les événements OpenAgenda

Pulsevent permet de rechercher des événements en Île-de-France en français, puis de préciser sa demande au fil de la conversation. Il associe un corpus extrait d’OpenAgenda, des embeddings Mistral, un index FAISS local et un modèle Mistral chargé d’interpréter la demande et de rédiger la réponse. Les appels aux modèles, les prompts, le retriever et les chaînes sont construits avec **LangChain** (`langchain-core`, `langchain-mistralai`).

Le modèle de génération retenu est **Ministral 14B (`ministral-14b-2512`)**. Les embeddings utilisent un modèle distinct : **`mistral-embed`**. Le choix du modèle est étayé par un benchmark sur dix questions de référence : voir [EVALUATION.md](EVALUATION.md).

L’objectif est une réponse pertinente en moins de 10 secondes. Le programme applique un budget de 9 secondes aux appels d’une question, avec un repli si nécessaire. Il ne garantit pas ce délai pour une réponse complète, notamment lorsque l’API est lente ou limitée par un quota.

> Cette documentation décrit les scripts du 6 décembre 2026. Le catalogue est un instantané local, pas une recherche en direct sur OpenAgenda.

## Sommaire

- [Démarrage rapide](#démarrage-rapide)
- [Structure et responsabilités](#structure-et-responsabilités)
- [Origine et extraction du corpus](#origine-et-extraction-du-corpus)
- [Nettoyage et préparation](#nettoyage-et-préparation)
- [Embeddings](#embeddings)
- [Indexation FAISS](#indexation-faiss)
- [Fonctionnement du RAG](#fonctionnement-du-rag)
- [Construire et reconstruire](#construire-et-reconstruire)
- [Dialoguer avec le chatbot](#dialoguer-avec-le-chatbot)
- [Tests et évaluation](#tests-et-évaluation)
- [Benchmark des modèles Mistral](#benchmark-des-modèles-mistral)
- [Diagnostic](#diagnostic)
- [Bonnes pratiques de maintenance](#bonnes-pratiques-de-maintenance)
- [Références](#références)

## Démarrage rapide

### 1. Préparer l’environnement

Toutes les commandes ci-dessous s’exécutent **depuis la racine du dépôt**, dans le dossier contenant `pyproject.toml` et `uv.lock`.

```bash
uv sync --locked
mkdir -p data/raw data/processed
```

`uv sync --locked` installe l’environnement à partir du projet et vérifie la cohérence du fichier de verrouillage. Si le verrouillage doit être mis à jour après une modification volontaire des dépendances, lancer `uv sync`, puis versionner `pyproject.toml` et `uv.lock` ensemble.

Le projet requiert **Python 3.11 ou plus** (`.python-version` : 3.12) et utilise `langchain-core`, `langchain-mistralai`, `faiss-cpu`, `pandas`, `numpy`, `requests`, `httpx`, `python-dotenv` et `tqdm`. `transform.py` (vectorisation du corpus) et `rag.py` (questions, génération) passent tous deux par LangChain (`MistralAIEmbeddings`, `ChatMistralAI`). Les versions exactes sont fixées par `uv.lock`.

### 2. Configurer les clés et le modèle

Créer un fichier `.env` à la racine :

```dotenv
OPENAGENDA_API_KEY=votre_cle_openagenda
MISTRAL_API_KEY=votre_cle_mistral
MISTRAL_MODEL=ministral-14b-2512
```

**`MISTRAL_MODEL` est facultatif.** Sans cette variable, `MistralAPI` et `orchestrator.run()` utilisent le même défaut, `DEFAULT_MODEL` (`ministral-14b-2512`), défini dans `rag.py`. Une variable déjà exportée dans le terminal peut prendre le dessus sur le `.env` ; vérifier sa valeur en cas de doute.

Changer le modèle de génération ne demande ni nouvel embedding ni reconstruction FAISS. Le modèle d’embedding doit rester identique entre le corpus et les questions.

Ne jamais versionner les vraies clés. Une clé API autorisée est nécessaire ; le plan gratuit, les allocations Studio et l’accès à l’API ne sont pas interchangeables. Vérifier l’accès effectif du compte avant de lancer une vectorisation complète.

### 3. Lancer avec une base existante

Si `data/processed/faiss/` contient déjà les trois fichiers de l’index :

```bash
uv run python -m src.chatbot_pulsevent.orchestrator chat
```

Si seul le fichier d’embeddings `.pkl` existe, construire d’abord la base :

```bash
uv run python -m src.chatbot_pulsevent.orchestrator build --raw data/raw/openAgendaData.json
uv run python -m src.chatbot_pulsevent.orchestrator chat
```

La construction de l’index est locale et ne consomme pas de tokens Mistral.

## Structure et responsabilités

| Chemin | Rôle |
|---|---|
| `src/chatbot_pulsevent/config.py` | Charge les variables d’environnement et définit les chemins de données |
| `src/chatbot_pulsevent/extract.py` | Interroge OpenAgenda, parcourt les pages et sauvegarde le corpus brut |
| `src/chatbot_pulsevent/transform.py` | Aplatit les événements, prépare le texte et calcule les embeddings (`MistralAIEmbeddings`) |
| `src/chatbot_pulsevent/vectorstore.py` | Construit, sauvegarde, recharge et interroge FAISS ; applique les filtres |
| `src/chatbot_pulsevent/rag.py` | Couche LangChain : modèles Mistral, prompts, chaînes LCEL, retriever FAISS, suivi des tokens |
| `src/chatbot_pulsevent/orchestrator.py` | Coordonne les étapes, l’historique, les délais et les commandes CLI |
| `src/chatbot_pulsevent/explorer.py` | Affichage des sources et mode debug du chatbot (`/sources`, `/source`, `/debug`) |
| `src/chatbot_pulsevent/benchmark.py` | Benchmark des modèles Mistral et génération d’`EVALUATION.md` |
| `evaluation/questions.json` | Les dix questions de référence et le comportement attendu |
| `evaluation/results/` | Résultats bruts des benchmarks (JSON, CSV) |
| `EVALUATION.md` | Rapport d’évaluation des modèles |
| `data/raw/openAgendaData.json` | Corpus brut utilisé par la transformation et l’enrichissement de l’index |
| `data/processed/dataframe_with_vectors.pkl` | DataFrame contenant métadonnées, texte enrichi et embeddings |
| `data/processed/faiss/` | Index et documents persistants |
| `tests/` | Tests unitaires, à la racine et non dans `src/` |

Un éventuel `openAgendaData.json` à la racine du dépôt n’est pas lu par les commandes documentées ici. Le fichier de référence est celui de `data/raw/`.

## Origine et extraction du corpus

### Source et périmètre

Le corpus provient de l’API OpenAgenda et rassemble les événements retournés par la route transversale utilisée dans le code :

```text
GET https://api.openagenda.com/v2/events
```

La clé est transmise dans l’en-tête HTTP `key`. L’URL `requestAccessToken` déclarée dans la classe n’est pas appelée dans ce flux d’extraction.

Les paramètres actuels sont :

| Paramètre | Valeur / effet recherché |
|---|---|
| `adminLevel2[]` | Paris, Seine-et-Marne, Yvelines, Essonne, Hauts-de-Seine, Seine-Saint-Denis, Val-de-Marne, Val-d’Oise |
| `timings[gte]` | `2025-10-17T00:00:00.000Z` : borne temporelle minimale fixe |
| `relative[]` | `passed`, `current`, `upcoming` : inclut passé, présent et futur |
| `size` | 300 événements demandés par page |
| `after` | Curseur de pagination transmis d’une page à la suivante |

**Le corpus n’est donc pas limité aux événements futurs.** La date minimale est codée en dur dans `Extract.__init__()` ; elle n’avance pas automatiquement avec le calendrier. Le filtrage « à venir » intervient ensuite lors des recherches du chatbot.

Le corpus dépend des événements accessibles à la clé, de leur publication et de la qualité des données sources. Il ne faut pas le présenter comme exhaustif pour toutes les sorties franciliennes. Aucun nombre fixe d’événements n’est garanti.

### Pagination et fiabilité

`process_batch()` remet le curseur à zéro, interroge les pages puis concatène leurs listes `events`. Il s’arrête lorsque `after` vaut `None`.

Le traitement vérifie le succès de chaque page, la présence du curseur et le type de `events`. Un curseur répété provoque une erreur afin d’éviter une boucle infinie. Les timeouts, erreurs de connexion et certaines erreurs HTTP temporaires donnent lieu à trois tentatives maximum, espacées de 1 puis 2 secondes. Les erreurs permanentes comme 401/403 sont propagées sans nouvelle tentative. Chaque requête HTTP a un timeout configuré à 30 secondes.

`write_json()` écrit le résultat dans `data/raw/openAgendaData.json`. Le dossier doit exister. L’extraction consolide les pages en mémoire et sauvegarde seulement à la fin : il n’y a pas de reprise persistante de pagination ni de déduplication à cette étape.

En cas de 403 signalant un scope manquant tel que `events:transverse`, faire autoriser l’accès correspondant pour la clé ; la commande ne contourne pas les permissions de l’API.

## Nettoyage et préparation

`Transform.flatten_json()` utilise `pandas.json_normalize()` pour convertir la liste `events` du JSON en un tableau.

La transformation conserve une sélection de champs : description française, dates affichées, mots-clés, éléments d’image, adresse, commune, coordonnées géographiques, lieu, identifiant du lieu, prochaines/dernières séances, slug et fuseau horaire.

Elle renomme notamment :

| Champ source | Colonne conservée |
|---|---|
| `dateRange.fr` | `dateRange` |
| `description.fr` | `description` |
| `keywords.fr` | `keywords` |
| `location.uid` | `location.uuid` |

Les descriptions nulles sont remplacées par `Description is missing`. `prepare_text_for_embedding()` assemble ensuite une colonne `full_context` :

```text
Titre de l'événement : titre dérivé du slug
Dates : période affichée
Lieu : nom du lieu, commune
Mots-clés : mots-clés disponibles
Description : description française
```

Le titre utilisé pour cet embedding est dérivé du `slug` en remplaçant les tirets par des espaces.

### Limites du nettoyage actuel

Cette étape est une sélection et une mise en forme, pas un nettoyage exhaustif :

- Pas de suppression explicite des doublons ni de nettoyage HTML.
- Pas de validation complète des adresses, coordonnées ou dates.
- Les autres champs nuls peuvent encore apparaître comme `nan` ou `None` dans `full_context`, malgré le commentaire du code sur les valeurs manquantes.
- La sélection de colonnes est stricte : un champ absent de tout le DataFrame peut provoquer un `KeyError`.
- L’UID de l’événement, son titre officiel et toutes ses séances ne sont pas conservés directement. `location.uuid` désigne le lieu, pas l’événement.

L’indexation tente de récupérer une partie de ces informations à partir du JSON brut, sans modifier les embeddings déjà calculés.

## Embeddings

`Transform.vectorise_by_batch()` envoie les textes `full_context` au modèle **`mistral-embed`**.

| Réglage actuel | Valeur |
|---|---|
| Taille de lot | 100 textes |
| Pause après succès | 1 seconde |
| Tentatives maximales par lot | 3 |
| Pause après erreur | 5, puis 10, puis 15 secondes |
| Sauvegarde intermédiaire | Tous les 50 lots |
| Fichier de reprise | `data/processed/vectors_checkpoint.pkl` |

Un événement correspond à un vecteur : il n’y a pas de découpage de chaque description en plusieurs fragments. Les vecteurs sont enregistrés dans la colonne `mistral_vectors`, puis le DataFrame est sauvegardé en `.pkl`.

Après un échec définitif d’un lot, le script insère des `None`. Une exécution arrivée à son terme ne garantit donc pas que chaque événement a été vectorisé. Ces vecteurs invalides sont ensuite exclus de FAISS et comptés dans le manifeste.

**Reprise :** le checkpoint est indexé par le nombre de textes traités, sans empreinte du corpus. Il ne doit être réutilisé qu’avec le même fichier source, les mêmes textes et le même ordre des lignes. Avant une nouvelle extraction ou une modification du texte enrichi, archiver un éventuel checkpoint ancien hors de son emplacement attendu. Le script retire normalement le checkpoint à la fin du traitement ; un arrêt avant la prochaine sauvegarde peut imposer de recalculer des lots.

La vectorisation envoie le contenu des événements au service Mistral et consomme le quota ou les crédits de l’API. Ne pas la relancer pour un simple changement de prompt ou de modèle de génération.

## Indexation FAISS

`VectorStore.build()` charge le DataFrame, vérifie les colonnes nécessaires et filtre les embeddings invalides : vecteurs absents, vides, non finis ou entièrement nuls. Des dimensions différentes provoquent une erreur.

Les vecteurs valides sont convertis en `float32`, normalisés L2 puis insérés dans un index **`faiss.IndexFlatIP`**. Le produit scalaire de vecteurs normalisés correspond à la similarité cosinus. Il s’agit d’une recherche exacte, sans entraînement de l’index.

Les documents sont conservés dans le même ordre que les vecteurs. Avec `--raw`, le constructeur associe les événements au JSON par **slug unique** pour enrichir le titre, l’UID, le code postal et les séances. Si le slug est ambigu, il ne choisit pas arbitrairement une correspondance. Sans séances complètes, il utilise les champs `nextTiming` et `lastTiming`, avec le risque de manquer des séances intermédiaires.

Trois fichiers sont générés dans `data/processed/faiss/` :

| Fichier | Contenu |
|---|---|
| `events.faiss` | Vecteurs indexés |
| `documents.json` | Textes et métadonnées associés |
| `manifest.json` | Modèle d’embedding, dimension, nombre indexé/rejeté, date de construction, empreintes SHA-256 |

`VectorStore.load()` vérifie leur cohérence et leurs empreintes, puis charge la base en mémoire. L’ensemble reste sur la machine qui exécute le projet ; aucune base vectorielle cloud n’est provisionnée.

Les recherches thématiques classent tous les vecteurs puis retiennent ceux qui respectent les filtres et le seuil de similarité, avec cinq résultats maximum par défaut. Le seuil `0.35` est configurable ; ce n’est pas une probabilité de pertinence. La recherche exacte sur tous les vecteurs doit être évaluée si le catalogue devient très volumineux.

## Fonctionnement du RAG

RAG signifie *Retrieval-Augmented Generation* : les fiches retrouvées dans le corpus servent de contexte au modèle pour répondre.

### Briques LangChain

| Brique | Rôle dans Pulsevent |
|---|---|
| `ChatMistralAI` | Modèle de génération, lié au mode JSON (`.bind(response_format=…)`) et à une nouvelle tentative sur HTTP 429 (`.with_retry`) |
| `MistralAIEmbeddings` | `mistral-embed`, pour le corpus (`transform.py`) comme pour les questions |
| `ChatPromptTemplate` + `MessagesPlaceholder` | Prompts système du planner et de la rédaction, historique de conversation |
| Chaînes LCEL | `prompt | llm | message_text | Plan.parse` (planner) et `prompt | llm | message_text | parse_object` (rédaction) |
| `EventRetriever` (`BaseRetriever`) | Interroge FAISS avec les filtres ville/département/dates ; renvoie des `Document` avec leur score |
| `UsageTracker` (callback) | Compte les appels LLM et les tokens de chaque question (mode debug, benchmark) |

L’orchestration (budget de 9 s, validation des plans, revalidation des dates, replis) reste en Python : ces règles métier sont testées indépendamment du fournisseur de modèle. Les modèles sont injectables, ce qui permet aux tests d’utiliser des modèles factices LangChain.

1. **Interpréter :** Mistral reçoit le message, les quatre derniers échanges, l’état de recherche et les références des événements précédemment présentés.
2. **Choisir une action :** conversation (`chat`), clarification (`clarify`), recherche (`search`) ou détail sur une fiche déjà présentée (`details`).
3. **Valider :** Python valide le plan structuré et calcule les dates courantes en `Europe/Paris`. Ville, département et séances sont vérifiés sur les documents.
4. **Retrouver :** pour un thème, Mistral vectorise la requête reformulée et FAISS retrouve les fiches ; pour une demande générale sans thème, le programme filtre et trie les événements par date sans embedding de question.
5. **Rédiger :** Mistral reçoit les fiches et formule une réponse naturelle. Le texte de chaque fiche est limité à 1 800 caractères dans le contexte. Au plus trois recommandations sont demandées ; leurs identifiants sont validés séparément du texte affiché.

La validation des références ne certifie pas chaque phrase générée. Une date, un prix ou une condition absente doit être signalée comme non renseignée. Le modèle n’effectue pas de réservation ni de vérification de disponibilité en direct.

Le cache mémoire conserve jusqu’à 128 embeddings de requêtes. Il ne persiste pas au redémarrage. L’historique est propre à la session et limité pour économiser les tokens : 4 derniers messages pour l’interprétation, 2 pour la rédaction, réponses mémorisées tronquées à 600 caractères ; `/reset` le réinitialise avec les critères et les dernières références.

## Construire et reconstruire

### Première construction ou actualisation complète

Les dossiers doivent exister et les accès OpenAgenda/Mistral doivent fonctionner. Avant une actualisation, conserver une copie cohérente de l’ancien JSON, du `.pkl` et de l’index si un retour arrière est nécessaire, et vérifier l’absence de checkpoint incompatible.

```bash
# 1. Récupérer un nouvel instantané OpenAgenda.
uv run python -m src.chatbot_pulsevent.extract

# 2. Préparer les textes et calculer leurs embeddings via Mistral.
uv run python -m src.chatbot_pulsevent.transform

# 3. Construire FAISS localement avec les métadonnées enrichies.
uv run python -m src.chatbot_pulsevent.orchestrator build --raw data/raw/openAgendaData.json

# 4. Démarrer une nouvelle session de chatbot.
uv run python -m src.chatbot_pulsevent.orchestrator chat
```

Chaque étape doit réussir avant de passer à la suivante. Le JSON donné à `build --raw` doit correspondre à celui utilisé pour générer le `.pkl`. Mélanger un ancien `.pkl` avec un JSON renouvelé peut associer une ancienne description à de nouvelles métadonnées.

### Reconstruire uniquement l’index

Si les embeddings et leur corpus source sont déjà disponibles :

```bash
uv run python -m src.chatbot_pulsevent.orchestrator build \
  --pickle data/processed/dataframe_with_vectors.pkl \
  --raw data/raw/openAgendaData.json \
  --index-dir data/processed/faiss
```

Cette commande délègue à `VectorStore.build()`. L’orchestrateur constitue le point d’entrée CLI, mais la construction est implémentée dans `vectorstore.py`. Elle ne réinterroge ni OpenAgenda ni Mistral et ne réentraîne pas le LLM.

Arrêter le chatbot pendant la reconstruction puis le relancer : les fichiers sont remplacés, tandis qu’une session déjà ouverte conserve son ancien index en mémoire. La sauvegarde des trois fichiers n’est pas une publication atomique.

| Changement | Opérations nécessaires |
|---|---|
| Changement de modèle de génération, prompt, logique de dialogue | Modifier la configuration/le code puis redémarrer le chat |
| Index perdu ou changement de règles de métadonnées | Refaire `build` avec le `.pkl` et son JSON correspondant |
| Nouveaux événements ou descriptions actualisées | Extraction, transformation/embeddings, `build`, redémarrage |
| Modification de `full_context` | Recalculer les embeddings, puis `build` |
| Nouveau modèle d’embedding | Adapter transformation, embedding de question et manifeste ; tout revectoriser et reconstruire |

### Une question isolée ou des filtres explicites

```bash
uv run python -m src.chatbot_pulsevent.orchestrator ask "Je cherche un événement sportif dans le 77 cette semaine."

uv run python -m src.chatbot_pulsevent.orchestrator ask "Une activité sportive à pratiquer ?" \
  --city Meaux --start 2026-12-01 --end 2026-12-07
```

Les dates fixes ci-dessus sont des exemples à adapter. Les options `--city`, `--start` et `--end` imposent des critères pour la recherche. En mode `chat`, elles restent imposées à chaque tour : éviter de les utiliser si l’on souhaite changer librement de lieu ou de période dans la conversation. Il n’existe pas d’option CLI `--department` dans cette version ; préciser le département dans la phrase.

## Dialoguer avec le chatbot

Écrire en français naturel. Il n’est pas nécessaire d’employer un format rigide ; préciser **le thème, le lieu et la période** facilite toutefois l’interprétation, notamment avec un petit modèle.

| Besoin | Exemple de formulation |
|---|---|
| Recherche ciblée | « Je cherche une activité sportive à pratiquer à Meaux cette semaine. » |
| Recherche départementale | « Quels événements sportifs sont prévus dans le 77 prochainement ? » |
| Recherche sans thème | « Quels événements à venir cette semaine à Paris ? » |
| Dates précises | « Je cherche un concert à Paris entre le 2026-12-01 et le 2026-12-07. » |
| Affiner une recherche | « Je préférerais quelque chose en extérieur. » |
| Interroger un résultat | « Le deuxième événement est-il gratuit ? » |
| Changer de lieu | « Finalement, cherche à Versailles plutôt qu’à Meaux. » |
| Retirer une contrainte | « N’importe où en Île-de-France. » ou « Peu importe la date. » |
| Voir toutes les fiches retrouvées | `/sources` |
| Lire une fiche en entier | `/source 2` ou `/source E8585` |
| Activer/désactiver le mode debug | `/debug` |
| Aide | `/aide` |
| Repartir de zéro | `/reset` ou « nouvelle conversation » |
| Quitter | `exit` ou `quit` |

### Sources et mode debug

Chaque réponse est suivie des **fiches citées** : titre, lieu, séances retenues, identifiant de fiche et score de similarité.

```text
Sources :
  [1] Christmas jazz night au Bal Blomet — LE BAL BLOMET, Paris — 2026-12-09  (fiche E8528, score 0.78)
```

Pour comprendre une réponse, explorer ce que le RAG a retrouvé :

- `/sources` liste **toutes les fiches candidates** transmises au modèle, citées (✔) ou écartées (·), avec leur score et le mode de recherche (similarité FAISS ou tri par date) ;
- `/source <n>` ou `/source <ID>` affiche une fiche complète : adresse, séances, score, et texte indexé intégral (le modèle n’en reçoit que les 1 800 premiers caractères) ;
- `/debug` (ou l’option `--debug`) ajoute après chaque réponse le plan interprété (action, thème, lieu, période), les filtres appliqués, le nombre de fiches éligibles, le temps de chaque étape, le nombre d’appels LLM et les tokens consommés.

Avec `ask --debug`, les fiches candidates sont affichées intégralement sous la réponse. `--json` renvoie la même information sous forme structurée (`sources`, `retrieved`, `diagnostics`).

### Conseils pour des réponses utiles

- Préciser s’il s’agit de **participer** à une activité sportive ou d’**assister** à une compétition.
- Utiliser une commune ou un département francilien. « Près de chez moi » demande une précision si le bot ne connaît pas la commune ; il n’a pas accès à la position de l’utilisateur.
- Préférer une période courte ou des dates ISO pour un besoin précis. « Prochainement » couvre tous les événements non terminés au jour courant, sans horizon maximal de quelques jours.
- Modifier un ou deux critères à la fois. Les préférences « gratuit », « extérieur », « pour enfants » reposent sur les descriptions disponibles et ne sont pas toutes des filtres structurés garantis.
- Après une liste, faire référence au titre ou à la position de l’événement. Les relances sont prévues dans la même session `chat` ; plusieurs commandes `ask` indépendantes ne partagent pas leur historique.
- Pour un nouveau sujet sans rapport, utiliser `/reset`. La mémoire conversationnelle est courte.
- Si aucune fiche ne convient, élargir les dates, le thème ou la zone. Une absence dans le corpus ne signifie pas qu’aucun événement n’existe réellement.
- Vérifier les informations pratiques auprès de l’organisateur avant de se déplacer. Le bot doit reconnaître les tarifs et horaires manquants ; un tarif absent ne veut pas dire gratuit.

### Conventions temporelles et géographiques

| Expression | Interprétation prévue |
|---|---|
| Aujourd’hui / demain | Journée correspondante en Europe/Paris |
| Cette semaine | Aujourd’hui jusqu’au dimanche de la semaine courante |
| Semaine prochaine | Lundi à dimanche de la semaine suivante |
| Ce week-end | Samedi/dimanche de la semaine courante ; le dimanche, uniquement le jour restant |
| Week-end prochain | Samedi/dimanche de la semaine suivante |
| À venir / bientôt / prochainement | Aujourd’hui et après, y compris les événements en cours |

Le filtre est calculé au **jour près**, pas à l’heure près. Un événement terminé ce matin peut rester admissible aujourd’hui. Une recherche thématique est classée par similarité ; elle ne garantit pas de présenter d’abord les sorties les plus imminentes. Les demandes générales reconnues sans thème sont triées par date.

Le filtrage par ville est une correspondance normalisée du nom, sans calcul de distance. « Dans un rayon de 20 km » n’est pas une fonction implémentée. Le département est obtenu à partir du code postal disponible ; une localisation inconnue est exclue d’une recherche départementale. Cette logique est conçue pour l’Île-de-France.

## Tests et évaluation

Les tests sont placés dans `tests/` à la racine.

```bash
# Toutes les suites : 20 tests, sans réseau ni clé réelle.
PYTHONPATH=src uv run python -m unittest discover -s tests -p 'test_*.py' -v
```

- `test_extract.py` (9 tests) vérifie les paramètres géographiques/temporels envoyés à OpenAgenda, leur conservation pendant la pagination, les réponses invalides, les erreurs et la sauvegarde. Elle ne prouve pas que le serveur OpenAgenda applique correctement les filtres.
- `test_rag.py` (11 tests) utilise un index FAISS réel avec des modèles LangChain factices (`GenericFakeChatModel`, `DeterministicFakeEmbedding`) : hors-sujet sans sources, recherche avec sources citées et candidates, filtrage des dates, JSON invalide, génération tronquée, retriever LangChain, affichage des sources et du mode debug. Elle ne mesure pas la compréhension d’un vrai modèle.

## Benchmark des modèles Mistral

`benchmark.py` pose **dix questions de référence** (`evaluation/questions.json`) à chaque modèle, avec le pipeline réel : recherches ciblées, département, période explicite, recherche sans thème, clarification, relance sur un résultat et **une question hors sujet** (recette de cuisine). La date de référence est fixe pour rendre les périodes relatives reproductibles.

Chaque réponse est notée automatiquement (action choisie, filtres lieu/dates, pertinence thématique des sources), puis par un juge LLM (pertinence et fidélité aux sources, de 1 à 5). Le rapport [EVALUATION.md](EVALUATION.md) présente la synthèse par modèle, le détail par question, les réponses complètes avec leurs sources et l’analyse.

```bash
# Tous les modèles (ceux inaccessibles avec la clé sont signalés et ignorés)
PYTHONPATH=src uv run python -m chatbot_pulsevent.benchmark run

# Quelques modèles ou questions, sans juge, avec un quota plus large
PYTHONPATH=src uv run python -m chatbot_pulsevent.benchmark run \
  --models ministral-8b-2512 ministral-14b-2512 --only Q1 Q9 --no-judge --pace 5

# Régénérer EVALUATION.md (l’analyse rédigée vient de evaluation/analyse.md)
PYTHONPATH=src uv run python -m chatbot_pulsevent.benchmark report evaluation/results/<fichier>.json
```

Avec l’offre gratuite, chaque modèle Ministral est limité à **2 requêtes par minute** (60 pour `mistral-embed`) et `mistral-small`/`mistral-medium` ne sont pas accessibles. Le script espace donc les tours d’un même modèle de 62 s (`--pace`) et fait tourner les modèles en parallèle : compter une trentaine de minutes, juge compris.

## Diagnostic

```bash
uv run python -m src.chatbot_pulsevent.orchestrator chat --debug
uv run python -m src.chatbot_pulsevent.orchestrator ask "Quels événements cette semaine à Meaux ?" --json
```

Les résultats structurés contiennent `answer`, `sources` (fiches citées), `retrieved` (toutes les fiches candidates, avec leur score), `elapsed_ms`, `status`, `filters` et `diagnostics` (plan, étape, temps par étape, appels LLM et tokens, erreurs). Le mode debug les présente de façon lisible ; voir [Sources et mode debug](#sources-et-mode-debug).

| Symptôme | Vérification / action |
|---|---|
| Index absent ou empreinte incohérente | Reconstruire les trois fichiers ensemble avec `build` |
| Erreur de colonne dans `transform.py` | Examiner les champs présents dans le JSON ; la sélection actuelle est stricte |
| Événements anciens parmi les résultats | Vérifier `today`, `filters`, les `intervals` du document et la cohérence JSON/`.pkl` |
| `no_match` | Vérifier le lieu, la période, les séances disponibles et le seuil ; ne pas confondre avec une panne API |
| `model_error` | Lire le code de validation : JSON, champs, date ou référence inconnue ; conserver un exemple reproductible |
| `timeout` | Consulter l’étape en échec ; le budget de 9 secondes a été consommé |
| HTTP 401 / 403 | Vérifier clé, organisation, accès au modèle ou permissions OpenAgenda |
| HTTP 429 | Quota ou débit limité (offre gratuite : 2 requêtes/min par modèle Ministral, soit environ une question par minute). Un seul nouvel essai automatique après 1 à 3 s, dans le budget de 9 s ; au-delà, espacer les questions ou passer à une offre supérieure |
| HTTP 402, notamment `billing_no_api_budget_configured` | Lire `api_message` et vérifier l’accès/budget API de l’organisation ; ne pas en déduire automatiquement un quota mensuel épuisé |

Le message générique « Je n’arrive pas à joindre mon service » peut aussi désigner un refus HTTP de facturation : lire le statut et le détail plutôt que conclure à une panne réseau. L’`api_message` brut est présent dans le diagnostic actuel ; vérifier son contenu avant de partager des logs.

### Appels et latence

| Type de tour | Appels distants habituels |
|---|---|
| Salutation ou clarification | 1 génération |
| Recherche générale par calendrier | 2 générations |
| Recherche thématique | 2 générations + 1 embedding, sauf cache |
| Question sur une fiche déjà présentée | 2 générations, sans nouvel embedding |

Le budget de 9 secondes est partagé entre les étapes ; seul un HTTP 429 déclenche un nouvel essai. Des fiches déjà retrouvées peuvent être affichées en repli, en précisant que leur pertinence n’a pas été finalisée. Le coût réel dépend des tokens, du modèle et de l’offre API ; aucun tarif ni accès gratuit permanent n’est garanti ici.

`elapsed_ms` couvre l’appel `ask`, y compris une éventuelle attente dans la session, mais pas le démarrage Python ni le chargement initial de l’index. Les opérations locales synchrones ne sont pas préemptées comme les appels réseau. Préférer `chat` pour les mesures en session chaude.

## Bonnes pratiques de maintenance

- **Conserver la traçabilité.** Archiver la date d’extraction, les filtres et les versions du code avec chaque corpus. Le manifeste date la construction de FAISS, pas l’extraction OpenAgenda ; il ne contient pas d’empreinte du JSON source.
- **Contrôler les rejets.** Examiner `count` et `rejected` dans le manifeste. Un nombre important de rejets peut masquer des erreurs Mistral lors de la vectorisation.
- **Versionner le code et les dépendances.** Garder `pyproject.toml`, `uv.lock`, les tests et la documentation. Éviter de placer les gros JSON, pickle et index dans Git classique ; prévoir un stockage de données approprié si leur partage est nécessaire.
- **Protéger les clés.** Ignorer `.env`, conserver un `.env.example` sans secrets et ne charger que des fichiers pickle/FAISS de confiance.
- **Garder un corpus cohérent.** Repartir du JSON ayant servi aux embeddings ; ne pas réutiliser un checkpoint après une modification ou un réordonnancement des textes.
- **Vérifier la qualité réelle.** Les contrôles JSON et de références réduisent certaines erreurs, mais ne remplacent pas une évaluation factuelle des réponses.
- **Respecter le périmètre des données.** Les textes d’événements sont envoyés à Mistral pendant la vectorisation ; des extraits, questions et historique le sont pendant le dialogue. Vérifier les conditions de réutilisation des données et des services avant une diffusion publique.
- **Isoler les conversations.** Une instance d’orchestrateur par utilisateur/session ; historique et cache restent en mémoire. Fermer le client HTTP après utilisation dans une intégration autre que la CLI.

Améliorations possibles, non implémentées : conservation de l’UID événement dès la transformation, déduplication, nettoyage systématique des champs nuls/HTML, validation des séances, enrichissement des tarifs/âges/liens, filtrage géographique par distance, mise à jour incrémentale des embeddings et publication atomique de l’index.

## Références

Les comportements propres au projet sont décrits à partir des scripts. Pour les services et outils externes :

- [API OpenAgenda — lecture et filtres d’événements](https://developers.openagenda.com/10-lecture/). Le code du projet utilise la route transversale `/v2/events`, dont l’accès dépend des permissions de la clé.
- [Mistral — Ministral 14B](https://docs.mistral.ai/models/ministral-3-14b).
- [Mistral — API embeddings](https://docs.mistral.ai/api/endpoint/embeddings).
- [Mistral — mode JSON](https://docs.mistral.ai/inference/conversations/structured-output/json-mode).
- [LangChain — intégration Mistral AI](https://docs.langchain.com/oss/python/integrations/providers/mistralai).
- [LangChain — retrievers](https://docs.langchain.com/oss/python/integrations/retrievers).
- [FAISS — métriques et similarité cosinus](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances).
- [uv — synchronisation et verrouillage des dépendances](https://docs.astral.sh/uv/concepts/projects/sync/).
