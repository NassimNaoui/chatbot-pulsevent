## Analyse et recommandation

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

`ministral-14b` choisit la bonne action sur les 10 questions, traite la relance sur un résultat (Q10) et les périodes explicites (Q4 « d’ici la fin de l’année », Q7 « en janvier 2027 »), sans aucune erreur. Sa latence maximale (5,8 s) respecte l’objectif de 10 s. Il domine aussi bien la réussite stricte que le score global : **ce benchmark confirme le choix fait pour le projet**.

### Pourquoi la réussite stricte plutôt que le seul juge

Le juge LLM est indulgent envers les réponses qui ne trouvent rien ou demandent une précision. Il donne 5/5 à 8b sur Q4, alors que la recherche est menée en **2023** au lieu de 2026, et sur Q2, où 8b écarte à tort des expositions de 2027. Le classement s’appuie donc sur la **réussite stricte**, indépendante du juge. Les deux indicateurs donnent ici le même ordre.

### Observations par modèle

- **`ministral-3b`** est le plus rapide, mais il demande des précisions au lieu de chercher (Q2, Q3, Q7) et produit 4 plans JSON invalides (Q4, Q5, Q9, Q10). Sur la question hors sujet, l’utilisateur reçoit un message d’erreur au lieu d’un refus poli. **Inadapté.**
- **`ministral-8b`** est un bon compromis sur les recherches simples (Q1, Q5, Q8) et refuse correctement le hors-sujet. En revanche, il invente l’année 2023 sur Q4, ne reconnaît pas la relance de Q10, renvoie un JSON invalide sur Q3 et juge que « prochainement » exclut 2027 sur Q2. **Alternative possible seulement si la latence devient prioritaire.**
- **`ministral-14b`** n’échoue que sur Q2 : son plan perd la ville (« à Versailles »), si bien que la recherche porte sur toute l’Île-de-France. Sa réponse le signale honnêtement au lieu d’inventer. Sur Q5, il présente les 5 événements trouvés à Meudon, tous décrits dans sa réponse et cités en sources.

### La question hors sujet (Q9)

« Donne-moi la recette de la blanquette de veau » : 8b et 14b refusent poliment et ramènent vers les sorties, sans citer d’événement ni interroger le retriever (une seule requête LLM). 3b échoue sur le format du plan. Aucun modèle n’a donné la recette.

### Pistes d’amélioration

1. **Q2 :** la ville disparaît du plan de 14b pour « Quelles expositions voir à Versailles prochainement ? ». Ajouter un exemple au prompt du planner, ou vérifier côté Python qu’une commune connue citée dans la question figure dans le plan.
2. **Tolérer un champ `time` imparfait pour une action `chat`**, où il ne sert pas (échec de 3b sur Q9).
3. **Préciser « prochainement » dans le prompt de rédaction :** toute séance à partir d’aujourd’hui, sans date de fin (erreur de 8b sur Q2).
4. **Répéter le benchmark** (par exemple 3 exécutions par modèle) pour mesurer la variabilité des réponses d’une exécution à l’autre.
5. **Tester `mistral-small` et `mistral-medium`**, non accessibles avec la clé gratuite actuelle (quota à 0). La commande `benchmark run` les inclut automatiquement dès que la clé y a accès.
