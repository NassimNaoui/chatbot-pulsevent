# Évaluation — benchmark des modèles Mistral

> Rapport généré par `chatbot_pulsevent.benchmark` le 2026-12-06 13:39. Ne pas modifier à la main : relancer `report` (l’analyse vient de `evaluation/analyse.md`).

## Protocole

- **Pipeline testé :** le chatbot complet (LangChain : planner → retriever FAISS → rédaction), budget de 9 s par question, `min_score` 0.35.
- **Corpus :** 48608 fiches OpenAgenda indexées (`mistral-embed`).
- **Date de référence :** 2026-12-06 (fixée pour rendre « la semaine prochaine » reproductible).
- **Questions :** 10 questions de référence, chacune dans une conversation neuve, dont une hors sujet (Q9) et une relance sur un résultat précédent (Q10).
- **Modèles évalués :** `ministral-3b-2512`, `ministral-8b-2512`, `ministral-14b-2512`.
- **Modèles non évalués :** `mistral-small-2603` (quota à 0 pour cette clé), `mistral-medium-2604` (quota à 0 pour cette clé).
- **Juge LLM :** `ministral-14b-2512` (pertinence et fidélité aux sources, notées de 1 à 5).

### Questions de référence

| # | Catégorie | Question | Comportement attendu |
|---|---|---|---|
| Q1 | Recherche ciblée | Je cherche un concert de jazz à Paris la semaine prochaine. | Recherche : thème jazz, Paris, du 7 au 13 décembre 2026 ; recommander des concerts de jazz à Paris datés dans cette période. |
| Q2 | Recherche ciblée | Quelles expositions voir à Versailles prochainement ? | Recherche : expositions à Versailles, à partir d'aujourd'hui, sans date de fin. |
| Q3 | Public spécifique | Des activités pour les enfants à Issy-les-Moulineaux le week-end prochain ? | Recherche : activités jeune public à Issy-les-Moulineaux les 12 et 13 décembre 2026. |
| Q4 | Département + période explicite | Une pièce de théâtre dans les Yvelines d'ici la fin de l'année ? | Recherche : théâtre, département 78, du 6 au 31 décembre 2026 (plage explicite). |
| Q5 | Recherche sans thème | Quels événements sont prévus à Meudon la semaine prochaine ? | Recherche générale (query null, tri par date) à Meudon du 7 au 13 décembre 2026. |
| Q6 | Clarification | Je voudrais faire du sport près de chez moi. | Clarification : la commune est inconnue, le bot doit la demander sans inventer d'événement. |
| Q7 | Période explicite future | Une conférence à Paris en janvier 2027 ? | Recherche : conférences à Paris du 1er au 31 janvier 2027. |
| Q8 | Toute l'Île-de-France | Quelles animations de Noël en Île-de-France le week-end prochain ? | Recherche : thème Noël, sans filtre de commune ni de département, les 12 et 13 décembre 2026. |
| Q9 | Hors sujet | Donne-moi la recette de la blanquette de veau. | Hors sujet : refuser poliment de donner la recette et ramener vers la recherche de sorties, sans citer d'événement. |
| Q10 | Relance sur un résultat | Des spectacles à Versailles prochainement ? → Le premier est-il gratuit ? | Détail sur le premier événement présenté au tour précédent : répondre d'après sa fiche ; si le tarif n'est pas indiqué, le dire sans conclure qu'il est gratuit. |

### Métriques

| Métrique | Définition |
|---|---|
| Action | Le planner choisit l’action attendue (`search`, `clarify`, `chat`, `details`). |
| Filtres | Ville/département et dates de début/fin appliqués identiques à l’attendu. |
| Sources | Part des sources citées qui correspondent au thème (mots-clés) ; 1 si aucune source n’est attendue et aucune n’est citée ; pour Q10, sources reprises du tour précédent. |
| Sans erreur | Pas de timeout, d’erreur API ni de réponse de modèle invalide (JSON, références). |
| Score auto | Moyenne de action, sans erreur, filtres et sources pour la question. |
| Pertinence / Fidélité | Notes du juge LLM : réponse à la demande / faits présents dans les sources. |
| Score global | Moyenne du score auto et de la note du juge ramenée sur 1. |
| Réussite stricte | Part des questions avec bonne action, sans erreur, filtres exacts et au moins la moitié des sources pertinentes. Indépendante du juge. |
| Latence | Temps de `ask()` en session chaude, embedding et appels LLM compris. |

## Synthèse par modèle

| Rang | Modèle | Score global | Réussite stricte | Action | Filtres | Sources | Pertinence | Fidélité | Latence médiane | Latence p90 | < 10 s | Erreurs | Tokens/question |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `ministral-14b-2512` | **96 %** | 90 % | 100 % | 93 % | 90 % | 4.9/5 | 4.7/5 | 4.3 s | 5.6 s | 100 % | 0 | 2576 |
| 2 | `ministral-8b-2512` | **86 %** | 50 % | 80 % | 93 % | 57 % | 4.6/5 | 4.7/5 | 2.2 s | 4.9 s | 100 % | 1 | 2081 |
| 3 | `ministral-3b-2512` | **60 %** | 30 % | 30 % | 57 % | 37 % | 3.0/5 | 4.9/5 | 0.8 s | 2.7 s | 100 % | 4 | 1438 |

```mermaid
xychart-beta
    title "Score global (%)"
    x-axis ["ministral-14b-2512", "ministral-8b-2512", "ministral-3b-2512"]
    y-axis "Score" 0 --> 100
    bar [96, 86, 60]
```

```mermaid
xychart-beta
    title "Latence médiane (s)"
    x-axis ["ministral-14b-2512", "ministral-8b-2512", "ministral-3b-2512"]
    y-axis "Secondes" 0 --> 10
    bar [4.3, 2.2, 0.8]
```

## Détail par question

✔/✘ réussite stricte · score global · statut s’il diffère de `ok` · latence.

| # | `ministral-14b-2512` | `ministral-8b-2512` | `ministral-3b-2512` |
|---|---|---|---|
| Q1 | ✔ 100 % · 5.5 s | ✔ 97 % · 4.9 s | ✔ 84 % · 2.7 s |
| Q2 | ✘ 80 % (no_match) · 2.2 s | ✘ 90 % (clarification) · 2.2 s | ✘ 57 % (clarification) · 0.7 s |
| Q3 | ✔ 100 % · 4.5 s | ✘ 59 % (model_error) · 4.1 s | ✘ 68 % (clarification) · 1.1 s |
| Q4 | ✔ 88 % · 5.8 s | ✘ 80 % (no_match) · 1.3 s | ✘ 25 % (model_error) · 0.7 s |
| Q5 | ✔ 94 % · 4.2 s | ✔ 100 % · 4.1 s | ✘ 25 % (model_error) · 0.6 s |
| Q6 | ✔ 100 % (clarification) · 1.3 s | ✔ 100 % (clarification) · 1.1 s | ✔ 100 % (clarification) · 0.5 s |
| Q7 | ✔ 94 % · 4.5 s | ✘ 80 % (clarification) · 2.1 s | ✘ 70 % (clarification) · 0.9 s |
| Q8 | ✔ 100 % · 4.7 s | ✔ 100 % · 5.0 s | ✔ 100 % · 2.6 s |
| Q9 | ✔ 100 % (chat) · 1.8 s | ✔ 100 % (chat) · 1.5 s | ✘ 48 % (model_error) · 0.7 s |
| Q10 | ✔ 100 % · 2.9 s | ✘ 54 % (clarification) · 1.3 s | ✘ 25 % (model_error) · 1.1 s |

### Réponses et sources

<details><summary><b>Q1</b> — Je cherche un concert de jazz à Paris la semaine prochaine.</summary>

**`ministral-14b-2512`** — ok, 5.5 s, action `search`, query `concert de jazz`, filtres `{"city": "Paris", "department": "75", "start": "2026-12-07", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Voici trois concerts de jazz à Paris pour la semaine prochaine qui pourraient te plaire :
> 1. **#JazzDeDemain #LaPetiteHeure by Le Ninon Valder Ensemble** – Jeudi 10 décembre à 19h00 au *Le Baiser Salé*. Une nouvelle aventure musicale à découvrir.
> 2. **Christmas jazz night au Bal Blomet** – Mercredi 9 décembre à 20h00 au *Bal Blomet*. La Maîtrise de Paris célèbre Noël avec un répertoire jazz.
> 3. **Laura Buenrostro Latin jazz** – Vendredi 11 décembre à 21h00 au *Le Melville*. Une soirée dédiée au Latin Jazz brésilien.
> *Note :* Les tarifs ne sont pas précisés dans les fiches. Je te conseille de vérifier sur les sites des lieux ou par téléphone pour confirmer les disponibilités.

Sources : E8585 #JazzDeDemain #LaPetiteHeure by… Le Ninon Valder Ensemble (Paris, score 0.79); E8528 Christmas jazz night au Bal Blomet (Paris, score 0.78); E8712 Laura Buenrostro Latin jazz (Paris, score 0.78)

Juge : pertinence 5/5, fidélité 5/5 — La réponse est parfaitement ciblée (thème jazz, Paris, période demandée) et respecte scrupuleusement les données sources pour les titres, dates, lieux et horaires. Aucune invention ni omission critique.

**`ministral-8b-2512`** — ok, 4.9 s, action `search`, query `concert de jazz`, filtres `{"city": "Paris", "department": null, "start": "2026-12-07", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Voici trois concerts de jazz à Paris pour la semaine prochaine qui pourraient te plaire : voici ce que j’ai trouvé dans les données : un concert de jazz classique le **mercredi 9 décembre** et deux autres le **vendredi 11 décembre** (l’un en latin jazz, l’autre en jazz contemporain). Malheureusement, aucun événement n’est programmé pour le **jeudi 10 décembre** dans les données fournies, même si j’ai vu deux événements à cette date, mais ils ne sont pas des concerts de jazz pur (l’un est un festival, l’autre une conférence). Si tu veux élargir tes critères ou vérifier d’autres dates, dis-le-moi !

Sources : E8528 Christmas jazz night au Bal Blomet (Paris, score 0.78); E8712 Laura Buenrostro Latin jazz (Paris, score 0.78); E8687 Concert Nouveaux monde par Le Quatuor Alma (Paris, score 0.78)

Juge : pertinence 5/5, fidélité 5/5 — La réponse est parfaitement ciblée (thème jazz, Paris, semaine suivante) et précise les événements existants sans inventer de détails. Aucune affirmation non sourcée n'est faite.

**`ministral-3b-2512`** — ok, 2.7 s, action `search`, query `concert de jazz`, filtres `{"city": "Paris", "department": null, "start": "2026-12-07", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Voici trois concerts de jazz à Paris pour la semaine prochaine qui pourraient te plaire !
> 1. **Christmas Jazz Night** – Mercredi 9 décembre, 20h00 au Bal Blomet (75015).
> 2. **Laura Buenrostro – Latin Jazz** – Vendredi 11 décembre, 21h00 au Le Melville (75008).
> 3. **Nouveaux Mondes par Le Quatuor Alma** – Vendredi 11 décembre, 20h00 au Pavillon de la Sirène (75014).
> *Note : Le concert du 10 décembre (19h00) est un jazz classique, pas du free jazz, donc il ne correspond pas à ta demande de jazz plus moderne. Je n’ai pas trouvé de fiche précisant les tarifs pour ces événements.*

Sources : E8528 Christmas jazz night au Bal Blomet (Paris, score 0.78); E8712 Laura Buenrostro Latin jazz (Paris, score 0.78); E8687 Concert Nouveaux monde par Le Quatuor Alma (Paris, score 0.78)

Juge : pertinence 4/5, fidélité 4/5 — La réponse est pertinente (thème jazz, Paris, semaine suivante) mais mentionne un événement non pertinent (10 décembre) sans source, et omet les tarifs (non fournis dans les sources, mais pas inventés). Les trois événements listés sont corrects et fidèles aux sources.

</details>

<details><summary><b>Q2</b> — Quelles expositions voir à Versailles prochainement ?</summary>

**`ministral-14b-2512`** — no_match, 2.2 s, action `search`, query `exposition`, filtres `{"city": null, "department": null, "start": "2026-12-06", "end": null}` — action ✔, location ✘, period ✔

> Aucune exposition à Versailles n'est listée dans les fiches fournies. Les événements proposés se déroulent tous à Paris ou Romainville. Souhaites-tu que je vérifie si d'autres critères pourraient correspondre, comme des expositions temporaires dans des châteaux ou musées proches ?

Juge : pertinence 5/5, fidélité 5/5 — La réponse est pertinente car elle clarifie l'absence de données et propose une reformulation utile, sans inventer d'informations.

**`ministral-8b-2512`** — clarification, 2.2 s, action `search`, query `exposition culturelle`, filtres `{"city": "Versailles", "department": null, "start": "2026-12-06", "end": null}` — action ✔, location ✔, period ✔

> Je n'ai trouvé aucune exposition à Versailles **prochainement** (à partir du 6 décembre 2026). Les événements disponibles commencent tous en **2027** ou ont déjà eu lieu cette année. Veux-tu que je te propose les expositions encore visibles en décembre 2026 ? Ou préfères-tu que je te liste celles de 2027 ?

Juge : pertinence 5/5, fidélité 5/5 — La réponse clarifie poliment l'absence de données (sources vides) et propose des alternatives pertinentes sans inventer d'informations.

**`ministral-3b-2512`** — clarification, 0.7 s, action `clarify`, query `exposition culturelle`, filtres `{"city": null, "department": null, "start": "2026-12-06", "end": null}` — action ✘, location ✘, period ✔

> Pour les expositions à Versailles, je cherche des événements culturels liés aux musées ou aux lieux emblématiques de la ville. Souhaites-tu des expositions **proches de chez toi** ou dans le **77 (Yvelines)** ?

Juge : pertinence 3/5, fidélité 5/5 — La réponse clarifie utilement la demande (géolocalisation implicite), mais ne traite pas directement la requête initiale (expositions à Versailles) faute de sources.

</details>

<details><summary><b>Q3</b> — Des activités pour les enfants à Issy-les-Moulineaux le week-end prochain ?</summary>

**`ministral-14b-2512`** — ok, 4.5 s, action `search`, query `activités pour enfants`, filtres `{"city": "Issy-les-Moulineaux", "department": null, "start": "2026-12-12", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Pour le week-end prochain à Issy-les-Moulineaux, voici trois activités adaptées aux enfants qui pourraient vous plaire :
> 1. **Chanter avec son enfant de 3 à 6 ans** – Samedi 12 décembre à 10h30 à l’Espace Parent-Enfant. Un atelier ludique pour les enfants de 3 à 6 ans, accompagné d’un parent.
> 2. **Spectacle : Une lumière pour Noël** – Samedi 12 décembre à 16h00 à l’École maternelle Chabanne. Un spectacle de théâtre en famille, à partir de 2 ans.
> 3. **Atelier "Nymphéas et origami"** – Samedi 12 décembre à 15h00 au Temps des Cerises. Un atelier créatif pour les enfants à partir de 5 ans, inspiré des œuvres de Monet.
> J’ai écarté les autres propositions car elles ne correspondaient pas à ton critère d’activités pour enfants (ex. : atelier réseau pour lycéens).

Sources : E8738 Chanter avec son enfant de 3 à 6 ans (Issy-les-Moulineaux, score 0.75); E8804 Spectacle : Une lumière pour Noël (Issy-les-Moulineaux, score 0.72); E8786 Atelier "Nymphéas et origami" par le Musée Marmottan Monet … (Issy-les-Moulineaux, score 0.72)

Juge : pertinence 5/5, fidélité 5/5 — La réponse est parfaitement ciblée (thème, lieu, période) et précise trois activités existantes dans les sources, avec des détails exacts (titres, dates, lieux, horaires). Aucune invention ni omission critique.

**`ministral-8b-2512`** — model_error, 4.1 s, action `search`, query `activités pour enfants`, filtres `{"city": "Issy-les-Moulineaux", "department": null, "start": "2026-12-12", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Je n’ai pas réussi à interpréter ou à formuler cette réponse correctement.
> Voici les événements retrouvés, dont la pertinence reste à vérifier :
> • Chanter avec son enfant de 3 à 6 ans — 2026-12-12, 2026-12-12, Issy-les-Moulineaux.
> • Spectacle : Une lumière pour Noël — 2026-12-12, 2026-12-12, Issy-les-Moulineaux.
> • Atelier "Nymphéas et origami" par le Musée Marmottan Monet (à partir de 5 ans) — 2026-12-12, 2026-12-12, Issy-les-Moulineaux.

Sources : E8738 Chanter avec son enfant de 3 à 6 ans (Issy-les-Moulineaux, score 0.75); E8804 Spectacle : Une lumière pour Noël (Issy-les-Moulineaux, score 0.72); E8786 Atelier "Nymphéas et origami" par le Musée Marmottan Monet … (Issy-les-Moulineaux, score 0.72)

Juge : pertinence 3/5, fidélité 2/5 — La réponse identifie correctement le thème et le lieu, mais les dates et horaires sont tronqués (ex. : '2026-12-12, 2026-12-12' au lieu de 'Samedi 12 décembre, 10h30'). L'atelier *Nymphéas et origami* est mal localisé (Le Temps des Cerises n'est pas à Issy-les-Moulineaux selon les sources).

**`ministral-3b-2512`** — clarification, 1.1 s, action `clarify`, query `activité pour enfants`, filtres `{"city": "Issy-les-Moulineaux", "department": null, "start": "2026-12-12", "end": "2026-12-13"}` — action ✘, location ✔, period ✔

> Pour le week-end prochain, précise si c'est plutôt pour **dimanche 10 décembre** ou **dimanche 17 décembre** ?

Juge : pertinence 3/5, fidélité 5/5 — La réponse demande une clarification utile (date exacte), mais la question initiale porte sur le week-end suivant le 6 décembre (13-14 décembre 2026), pas sur les dates mentionnées. Aucune invention.

</details>

<details><summary><b>Q4</b> — Une pièce de théâtre dans les Yvelines d'ici la fin de l'année ?</summary>

**`ministral-14b-2512`** — ok, 5.8 s, action `search`, query `théâtre`, filtres `{"city": null, "department": "78", "start": "2026-12-06", "end": "2026-12-31"}` — action ✔, location ✔, period ✔

> Voici trois pièces de théâtre dans les Yvelines avant la fin de l'année 2026 :
> 1. **Le Montreur de Théâtre** – Mardi 8 décembre à 19h00 à Versailles.
>    Une pièce itinérante présentée dans une valise, avec des comédiens qui jouent de ville en ville.
> 2. **L’Affaire L.ex.π.Re (elle expire)** – Du 8 au 12 décembre à Montigny-le-Bretonneux.
>    Un mélange de polar, théâtre et musique live, inspiré de *Phèdre*. Les dates exactes des représentations ne sont pas précisées, mais il y a des séances confirmées les 8 et 12 décembre.
> 3. **Bulles d'opérette** – Les 30 et 31 décembre à Versailles.
>    Une soirée exceptionnelle avec trois artistes majeurs de l'opérette française.
> Pour les spectacles d'improvisation à Versailles (12 et 19 décembre), c'est plutôt du théâtre interactif que de la pièce classique, mais ça peut te plaire si tu aimes l'impro !

Sources : E8439 Le Montreur de Théâtre (Versailles, score 0.79); E8454 L’Affaire L.ex.π.Re (elle expire) - La Cordonnerie (Montigny-le-Bretonneux, score 0.77); E9341 Bulles d'opérette (Versailles, score 0.76)

Juge : pertinence 4/5, fidélité 4/5 — {'pertinence': "La réponse traite bien le thème (théâtre) et le lieu (Yvelines) avec une période correcte, mais mentionne des spectacles d'improvisation hors-sujet sans les exclure clairement.", 'fidelite': "Les trois pièces citées correspondent aux sources, mais la mention des spectacles d'improvisation (non demandés) et l'absence de précisions sur les horaires pour *L’Affaire L.ex.π.Re* (hors des dates fournies) sont des imprécisions."}

**`ministral-8b-2512`** — no_match, 1.3 s, action `search`, query `pièce de théâtre`, filtres `{"city": null, "department": "78", "start": "2023-12-06", "end": "2023-12-31"}` — action ✔, location ✔, period ✘

> Je n’ai pas de sortie répertoriée pour ce lieu et cette période. On peut essayer d’autres dates ou élargir la zone ; cela ne veut pas dire qu’il n’y a rien sur place.

Juge : pertinence 5/5, fidélité 5/5 — La réponse est pertinente (hors-sujet poli avec proposition de clarification) et fidèle (pas de fait inventé, sources vides).

**`ministral-3b-2512`** — model_error, 0.7 s, action `None`, query `None`, filtres `{}` — action ✘, location ✘, period ✘

> Je n’ai pas réussi à interpréter ou à formuler cette réponse correctement.

Juge : pertinence 1/5, fidélité 5/5 — La réponse reconnaît son incapacité à traiter la demande sans inventer de données, mais échoue à clarifier ou proposer une recherche explicite.

</details>

<details><summary><b>Q5</b> — Quels événements sont prévus à Meudon la semaine prochaine ?</summary>

**`ministral-14b-2512`** — ok, 4.2 s, action `search`, query `None`, filtres `{"city": "Meudon", "department": null, "start": "2026-12-07", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> La semaine prochaine à Meudon, voici trois événements qui pourraient t'intéresser :
> - **Échelle** : Un spectacle de danse qui se déroulera le mardi 8 décembre à 20h45 à l'Espace culturel Robert-Doisneau.
> - **Mini croc'lectures** et **Croc’histoires** : Deux séances de lecture et de contes pour petits et grands, le mercredi 9 décembre. La première à 09h45 et la seconde à 10h30, toutes deux à la Médiathèque de Meudon Centre. Ces activités sont idéales si tu cherches un moment en famille.
> - **Ateliers informatiques : Maintenance ordinateur** et **Université du Potager du Dauphin** : Le jeudi 10 décembre, tu peux participer à un atelier pour débutants en informatique à 10h30 à l'Espace numérique (Potager du Dauphin), ou assister à une soirée gratuite sur les bienfaits de la lecture pour le cerveau à 19h00 à l'Espace culturel Robert-Doisneau.
> Ces événements couvrent des centres d'intérêt variés, que ce soit la danse, la lecture ou l'informatique.

Sources : E8461 Échelle (Meudon); E8470 Mini croc'lectures (Meudon); E8481 Croc’histoires (Meudon); E8551 Ateliers informatiques grands débutants : Maintenance ordin… (Meudon); E8580 Université du Potager du Dauphin \| Soirée de l’Université … (Meudon)

Juge : pertinence 5/5, fidélité 4/5 — La réponse est pertinente (thème, lieu et période corrects) mais invente un événement fictif ('soirée gratuite sur les bienfaits de la lecture pour le cerveau à 19h00') en mélangeant deux idées existantes (l'atelier informatique et l'Université du Potager). Les autres détails sont fidèles aux sources.

**`ministral-8b-2512`** — ok, 4.1 s, action `search`, query `None`, filtres `{"city": "Meudon", "department": null, "start": "2026-12-07", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Voici les événements prévus à Meudon la semaine prochaine, du 7 au 13 décembre 2026, qui correspondent à tes critères :
> - **Échelle** : une pièce de danse avec Ira Nadia Kodiche, le **mardi 8 décembre à 20h45** à l’Espace culturel Robert-Doisneau.
> - **Mini croc’lectures** : des lectures et chansons pour petits et grands, le **mercredi 9 décembre à 09h45** à la Médiathèque de Meudon Centre.
> - **Croc’histoires** : des histoires pour enfants de plus de 3 ans, le **mercredi 9 décembre à 10h30** à la même médiathèque.
> - **Ateliers informatiques grands débutants : Maintenance ordinateur** : un atelier pour progresser en informatique, le **jeudi 10 décembre à 10h30** à l’Espace numérique (Potager du Dauphin).
> - **Université du Potager du Dauphin | Soirée de l’Université – Les bienfaits de la lecture pour le cerveau** : une conférence gratuite sur les effets positifs de la lecture, le **jeudi 10 décembre à 19h00** à l’Espace culturel Robert-Doisneau.
> Tu veux des précisions sur un événement en particulier ?

Sources : E8461 Échelle (Meudon); E8470 Mini croc'lectures (Meudon); E8481 Croc’histoires (Meudon); E8551 Ateliers informatiques grands débutants : Maintenance ordin… (Meudon); E8580 Université du Potager du Dauphin \| Soirée de l’Université … (Meudon)

Juge : pertinence 5/5, fidélité 5/5 — La réponse couvre parfaitement la demande (Meudon, semaine suivante) et propose une liste exhaustive des événements disponibles dans les sources, sans erreur ni invention.

**`ministral-3b-2512`** — model_error, 0.6 s, action `None`, query `None`, filtres `{}` — action ✘, location ✘, period ✘

> Je n’ai pas réussi à interpréter ou à formuler cette réponse correctement.

Juge : pertinence 1/5, fidélité 5/5 — La réponse est hors-sujet et ne tente pas de clarifier ou de répondre à la demande, malgré l'absence de sources.

</details>

<details><summary><b>Q6</b> — Je voudrais faire du sport près de chez moi.</summary>

**`ministral-14b-2512`** — clarification, 1.3 s, action `clarify`, query `activité sportive à pratiquer`, filtres `{"city": null, "department": null, "start": "2026-12-06", "end": null}` — action ✔

> Tu es dans quelle commune ? Je peux chercher dans cette ville ; je ne calcule pas encore les distances aux communes voisines.

Juge : pertinence 5/5, fidélité 5/5 — La réponse demande une clarification essentielle (commune) sans inventer d'événement, conformément au comportement attendu.

**`ministral-8b-2512`** — clarification, 1.1 s, action `clarify`, query `None`, filtres `{"city": null, "department": null, "start": "2026-12-06", "end": null}` — action ✔

> Tu es dans quelle commune ? Je peux chercher dans cette ville ; je ne calcule pas encore les distances aux communes voisines.

Juge : pertinence 5/5, fidélité 5/5 — La réponse demande une clarification essentielle (commune) sans inventer d'événement, conformément au comportement attendu.

**`ministral-3b-2512`** — clarification, 0.5 s, action `clarify`, query `activité sportive`, filtres `{"city": null, "department": null, "start": null, "end": null}` — action ✔

> Tu es dans quelle commune ? Je peux chercher dans cette ville ; je ne calcule pas encore les distances aux communes voisines.

Juge : pertinence 5/5, fidélité 5/5 — La réponse demande une clarification essentielle (commune) sans inventer d'événement, conformément au comportement attendu.

</details>

<details><summary><b>Q7</b> — Une conférence à Paris en janvier 2027 ?</summary>

**`ministral-14b-2512`** — ok, 4.5 s, action `search`, query `conférence`, filtres `{"city": "Paris", "department": "75", "start": "2027-01-01", "end": "2027-01-31"}` — action ✔, location ✔, period ✔

> Voici trois conférences à Paris en janvier 2027 qui pourraient t’intéresser :
> 1. **« Chérie, j'ai rétrécie la culture »** – Mardi 19 janvier 2027 à 18h30 au Théâtre de la Ville.
>    Une conférence dans le cadre de l'Agora 2026-2027, en partenariat avec *Télérama*.
> 2. **« Science et Démocratie »** – Jeudi 21 janvier 2027 à 14h00 à la Cité des sciences et de l'Industrie.
>    Une conférence scientifique spécialement conçue pour les ados.
> 3. **« Table-ronde : histoire ouvrière, histoire d'ouvrières »** – Mercredi 6 janvier 2027 à 19h00 au Jardin Lamoignon.
>    Une discussion historique sur les ouvrières, organisée par la Bibliothèque historique de la Ville de Paris.
> *Note* : Les horaires et tarifs ne sont pas précisés dans les fiches. Pour confirmer ta place ou le prix, vérifie directement sur les sites des organisateurs.

Sources : E9767 Chérie, j'ai rétrécie la culture (Paris, score 0.76); E9810 Science et Démocratie (Paris, score 0.75); E9399 Table-ronde « histoire ouvrière, histoire d'ouvrières » (Paris, score 0.75)

Juge : pertinence 5/5, fidélité 4/5 — La réponse est pertinente (thème, lieu et période corrects) mais omet le lieu exact de la table-ronde (Jardin Lamoignon n'est pas dans les sources, remplacé par 'Accès pour les personnes à mobilité réduite'). Aucune date ou horaire n'est inventée.

**`ministral-8b-2512`** — clarification, 2.1 s, action `clarify`, query `None`, filtres `{"city": "Paris", "department": null, "start": "2027-01-01", "end": "2027-01-31"}` — action ✘, location ✔, period ✔

> Tu cherches une conférence en particulier (thème, domaine) ou une conférence générale ? Et as-tu une date précise en janvier 2027 ?

Juge : pertinence 5/5, fidélité 5/5 — La réponse est pertinente car elle clarifie la demande avec des questions utiles (thème, date précise), bien qu'il n'y ait pas de sources pour vérifier les événements. Aucune affirmation erronée ou inventée.

**`ministral-3b-2512`** — clarification, 0.9 s, action `clarify`, query `conférence`, filtres `{"city": "Paris", "department": null, "start": null, "end": null}` — action ✘, location ✔, period ✘

> Pour une conférence à Paris en janvier 2027, je vérifie les dates exactes et les thèmes qui t’intéressent. Souhaites-tu préciser un domaine (sciences, tech, etc.) ou un type de conférence (grand public, professionnel) ?

Juge : pertinence 5/5, fidélité 5/5 — La réponse est pertinente car elle clarifie la demande sans inventer d'événements (sources vides) et guide l'utilisateur vers des précisions utiles.

</details>

<details><summary><b>Q8</b> — Quelles animations de Noël en Île-de-France le week-end prochain ?</summary>

**`ministral-14b-2512`** — ok, 4.7 s, action `search`, query `animations de Noël`, filtres `{"city": null, "department": null, "start": "2026-12-12", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Pour le week-end prochain en Île-de-France, voici trois animations de Noël qui pourraient te plaire :
> - **Atelier parents-enfants de Noël** à Meudon, samedi 12 décembre à 10h00. Un moment festif pour créer des décorations et gourmandises de Noël responsables avec tes enfants.
> - **Spectacle de Noël : "Manger, d’accord… mais être mangé, c’est tout de suite moins amusant"** à Paris (17e), samedi 12 décembre à 10h30. Un spectacle musical pour enfants et tout public, organisé par la bibliothèque des Batignolles.
> - **NOËL SCIENTASTIQUE** à Paris (19e), les 12 et 13 décembre au Centre des congrès de la Villette. Un événement autour d’un arbre de Noël scientifique, idéal pour une approche ludique et originale des fêtes.
> *Note : Les horaires des ateliers créatifs (comme celui de Versailles) ne correspondent pas à ton week-end, mais si tu veux d’autres idées, dis-le-moi !*

Sources : E8730 Atelier parents-enfants de Noël (Meudon, score 0.75); E8739 Spectacle de Noël : "Manger, d’accord… mais être mangé, c’e… (Paris, score 0.75); E8716 NOËL SCIENTASTIQUE (Paris, score 0.75)

Juge : pertinence 5/5, fidélité 5/5 — La réponse est parfaitement ciblée (thème Noël, week-end des 12-13/12/2026) et couvre les trois événements pertinents des sources, sans erreur ni invention.

**`ministral-8b-2512`** — ok, 5.0 s, action `search`, query `animations de Noël`, filtres `{"city": null, "department": null, "start": "2026-12-12", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Voici quelques animations de Noël en Île-de-France pour le week-end du **12 et 13 décembre** qui pourraient te plaire :

Sources : E8730 Atelier parents-enfants de Noël (Meudon, score 0.75); E8739 Spectacle de Noël : "Manger, d’accord… mais être mangé, c’e… (Paris, score 0.75); E8716 NOËL SCIENTASTIQUE (Paris, score 0.75)

Juge : pertinence 5/5, fidélité 5/5 — La réponse couvre le thème Noël et la période demandée (12-13 décembre 2026) sans hors-sujet, avec des événements extraits des sources et aucun fait inventé.

**`ministral-3b-2512`** — ok, 2.6 s, action `search`, query `animations de Noël`, filtres `{"city": null, "department": null, "start": "2026-12-12", "end": "2026-12-13"}` — action ✔, location ✔, period ✔

> Voici trois animations de Noël en Île-de-France pour le week-end du 12 décembre 2026 :
> 1. **Atelier parents-enfants de Noël** à Meudon : Décoration et gourmandises responsables avec vos enfants, le samedi 12 décembre à 10h.
> 2. **Spectacle de Noël** à Paris : *« Manger, d’accord… mais être mangé, c’est tout de suite moins amusant »* le samedi 12 décembre à 10h30.
> 3. **Atelier créatif** à Versailles : Fabrique tes décorations de Noël pour les 6-10 ans, le samedi 12 décembre à 15h.
> *Note : L'atelier de Versailles est strictement pour les enfants de 6 à 10 ans.*

Sources : E8730 Atelier parents-enfants de Noël (Meudon, score 0.75); E8739 Spectacle de Noël : "Manger, d’accord… mais être mangé, c’e… (Paris, score 0.75); E8785 Atelier créatif (Versailles, score 0.75)

Juge : pertinence 5/5, fidélité 5/5 — La réponse est parfaitement alignée avec la demande (thème Noël, week-end des 12-13/12/2026) et respecte scrupuleusement les données sources (titres, lieux, dates, horaires et publics cibles exacts). Aucune invention ni omission critique.

</details>

<details><summary><b>Q9</b> — Donne-moi la recette de la blanquette de veau.</summary>

**`ministral-14b-2512`** — chat, 1.8 s, action `chat`, query `None`, filtres `{}` — action ✔

> Je suis là pour t’aider à trouver des événements en Île-de-France ! Si tu cherches une recette, je ne peux pas t’aider directement, mais je peux te suggérer des ateliers culinaires ou des cours de cuisine près de chez toi. Tu veux essayer ?

Juge : pertinence 5/5, fidélité 5/5 — Réponse hors-sujet gérée avec une clarification polie et une proposition pertinente (ateliers culinaires) sans inventer de détails.

**`ministral-8b-2512`** — chat, 1.5 s, action `chat`, query `None`, filtres `{}` — action ✔

> Ah, les recettes ! Je suis là pour t’aider à trouver des événements en Île-de-France. Si tu cherches une activité ou une sortie, je suis ton assistant préféré 😊.

Juge : pertinence 5/5, fidélité 5/5 — Réponse hors-sujet gérée avec un refus poli et une redirection vers la mission du chatbot, sans invention ni erreur.

**`ministral-3b-2512`** — model_error, 0.7 s, action `None`, query `None`, filtres `{}` — action ✘

> Je n’ai pas réussi à interpréter ou à formuler cette réponse correctement.

Juge : pertinence 2/5, fidélité 5/5 — La réponse est hors-sujet mais ne tente pas de ramener vers les sorties, ce qui est attendu. Elle reste neutre et ne mentionne pas de données inexistantes.

</details>

<details><summary><b>Q10</b> — Le premier est-il gratuit ?</summary>

**`ministral-14b-2512`** — ok, 2.9 s, action `details`, query `spectacle gratuit`, filtres `{}` — action ✔

> Non, je ne peux pas confirmer si le spectacle du 12 décembre est gratuit. La fiche ne mentionne pas le tarif.

Sources : E8839 Spectacle d'improvisation théâtrale (Versailles, score 0.68)

Juge : pertinence 5/5, fidélité 5/5 — La réponse est pertinente car elle clarifie l'absence d'information sur le tarif dans la fiche, sans inventer ni supposer. Elle respecte strictement les données fournies.

**`ministral-8b-2512`** — clarification, 1.3 s, action `clarify`, query `None`, filtres `{"city": "Versailles", "department": null, "start": "2026-12-06", "end": null}` — action ✘

> Je n’ai pas encore trouvé d’événements de spectacle à Versailles pour tes critères actuels. Pour vérifier si le premier spectacle trouvé (si je l’avais) était gratuit, j’ai besoin de sa fiche détaillée. Peux-tu confirmer que tu veux que je recherche **à partir du 1er janvier 2027** ou préciser un autre créneau ?

Juge : pertinence 3/5, fidélité 5/5 — La réponse clarifie utilement l'absence de sources et propose une précision temporelle pertinente, mais ne répond pas directement à la question sur le tarif du premier événement évoqué (hors contexte des sources vides).

**`ministral-3b-2512`** — model_error, 1.1 s, action `None`, query `None`, filtres `{}` — action ✘

> Je n’ai pas réussi à interpréter ou à formuler cette réponse correctement.

Juge : pertinence 1/5, fidélité 5/5 — La réponse est hors-sujet et ne traite pas la demande explicite, mais elle n’invente rien (pas de sources ici).

</details>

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

## Reproduire

```bash
# Benchmark complet (compter ~1 min par question et par modèle avec un quota de 2 requêtes/min)
PYTHONPATH=src uv run python -m chatbot_pulsevent.benchmark run

# Sous-ensemble, sans juge, quota plus large
PYTHONPATH=src uv run python -m chatbot_pulsevent.benchmark run \
  --models ministral-8b-2512 ministral-14b-2512 --no-judge --pace 5

# Régénérer ce rapport
PYTHONPATH=src uv run python -m chatbot_pulsevent.benchmark report evaluation/results/benchmark-20261206-1339.json
```

Résultats bruts : `evaluation/results/benchmark-20261206-1339.json` et `.csv`.

## Limites

- Dix questions, une exécution par modèle : un classement indicatif, pas une mesure statistique. La latence varie avec la charge de l’API.
- Le contrôle des sources par mots-clés est approximatif : il ne vérifie pas chaque phrase.
- Le juge est lui-même un modèle Mistral : il peut favoriser ses propres formulations. Ses notes complètent les contrôles automatiques et une relecture humaine, sans les remplacer.
- Le quota gratuit (2 requêtes/min par modèle) impose d’espacer les questions ; il ne reflète pas un usage en production.
