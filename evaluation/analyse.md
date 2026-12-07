## Analyse et recommandation

> Analyse rédigée à partir de l’exécution du 6 décembre 2026 à 13 h 39 (`benchmark-20261206-1339`), après la correction de la validation décrite plus bas. L’exécution précédente (`benchmark-20261206-1301`) est conservée dans `evaluation/results/` pour comparaison. Cette analyse n’est pas recalculée automatiquement.

### Recommandation : conserver `ministral-14b-2512`

| | `ministral-14b` | `ministral-8b` | `ministral-3b` |
|---|---|---|---|
| Réussite stricte | **9/10** | 5/10 | 3/10 |
| Bonne action choisie | **10/10** | 8/10 | 3/10 |
| Erreurs (JSON, validation) | **0** | 1 | 4 |
| Sources pertinentes | **90 %** | 57 % | 37 % |
| Latence médiane / maximale | 4,3 s / 5,8 s | 2,2 s / 5,0 s | **0,8 s** / 2,7 s |
| Hors sujet (Q9) | ✔ refus poli | ✔ refus poli | ✘ JSON invalide |
| Relance « Le premier est-il gratuit ? » (Q10) | ✔ | ✘ | ✘ |

`ministral-14b` choisit la bonne action sur les 10 questions, traite la relance sur un résultat (Q10) et les périodes explicites (Q4 « d’ici la fin de l’année », Q7 « en janvier 2027 »), et ne produit plus aucune erreur. Sa latence maximale (5,8 s) respecte l’objectif de 10 s. Il domine aussi bien la réussite stricte que le score global : **ce benchmark confirme le choix fait pour le projet**.

### Effet de la correction de la validation

Avant correction, une réponse qui recommandait plus de 3 événements était rejetée (`too_many_recommendations`) et l’utilisateur recevait un message d’erreur, alors que ces événements venaient bien des fiches fournies. Désormais, la réponse est conservée avec toutes ses sources (5 au maximum, la taille du lot transmis au modèle), pour que le texte et la liste des sources concordent. Le dépassement est signalé dans le diagnostic (`warning`), visible avec `/debug`.

| `ministral-14b` | Avant (13 h 01) | Après (13 h 39) |
|---|---|---|
| Réussite stricte | 6/10 | **9/10** |
| Erreurs | 3 | **0** |
| Score global | 80 % | **96 %** |

Il faut distinguer deux causes dans ce gain :

- **Effet direct de la correction :** Q5 (« Quels événements à Meudon la semaine prochaine ? ») réussit désormais pour 14b *et* pour 8b. Les deux modèles citent 5 événements, tous effectivement décrits dans leur réponse.
- **Variabilité d’une exécution à l’autre :** sur Q3 et Q6, 14b réussit cette fois sans que la correction intervienne (3 recommandations, clarification correctement rédigée). Avec une seule exécution par modèle, une partie de l’écart vient donc du hasard de génération, même à température 0,2. Le gain attribuable à la correction est d’au moins une question sur dix.

### Pourquoi la réussite stricte plutôt que le seul juge

Le juge LLM est indulgent envers les réponses qui ne trouvent rien ou demandent une précision. Il donne 5/5 à 8b sur Q4, alors que la recherche est menée en **2023** au lieu de 2026, et sur Q2, où 8b écarte à tort des expositions de 2027. Le classement s’appuie donc sur la **réussite stricte**, indépendante du juge. Les deux indicateurs donnent ici le même ordre.

### Observations par modèle

- **`ministral-3b`** est le plus rapide, mais il demande des précisions au lieu de chercher (Q2, Q3, Q7) et produit 4 plans JSON invalides (Q4, Q5, Q9, Q10). Sur la question hors sujet, l’utilisateur reçoit un message d’erreur au lieu d’un refus poli. **Inadapté.**
- **`ministral-8b`** reste un bon compromis sur les recherches simples (Q1, Q5, Q8) et refuse correctement le hors-sujet. Ses défauts se répètent d’une exécution à l’autre : il invente l’année 2023 sur Q4, ne reconnaît pas la relance de Q10 et juge que « prochainement » exclut 2027 sur Q2. **Alternative possible seulement si la latence devient prioritaire.**
- **`ministral-14b`** n’échoue que sur Q2 : son plan perd la ville (« à Versailles »), si bien que la recherche porte sur toute l’Île-de-France. Sa réponse le signale honnêtement au lieu d’inventer. Ce défaut se reproduit à l’identique dans les deux exécutions.

### La question hors sujet (Q9)

« Donne-moi la recette de la blanquette de veau » : 8b et 14b refusent poliment et ramènent vers les sorties, sans citer d’événement ni interroger le retriever (une seule requête LLM). 3b échoue sur le format du plan dans les deux exécutions. Aucun modèle n’a donné la recette.

### Pistes d’amélioration (non mesurées)

1. **Q2 :** la ville disparaît du plan de 14b pour « Quelles expositions voir à Versailles prochainement ? ». Ajouter un exemple au prompt du planner, ou vérifier côté Python qu’une commune connue citée dans la question figure dans le plan.
2. **Tolérer un champ `time` imparfait pour une action `chat`**, où il ne sert pas (échec de 3b sur Q9).
3. **Préciser « prochainement » dans le prompt de rédaction :** toute séance à partir d’aujourd’hui, sans date de fin (erreur de 8b sur Q2).
4. **Répéter le benchmark** (par exemple 3 exécutions par modèle) pour séparer l’effet des modifications de la variabilité.
5. **Tester `mistral-small` et `mistral-medium`**, non accessibles avec la clé gratuite actuelle (quota à 0). La commande `benchmark run` les inclut automatiquement dès que la clé y a accès.
