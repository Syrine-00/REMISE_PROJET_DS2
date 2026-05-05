# Rapport Final — Secure Multi-Agent Tool-Orchestration for the Tunisian Economy
Syrine Guermazi
Oumayma Baghoudi
Kinza Dous
Ahmed Doghmen
Yassine Toulgui
---

## 1. Introduction

Ce projet implémente un système d'orchestration multi-agent sécurisé appliqué au secteur du **tourisme tunisien**. Le système suit la boucle agentique Plan → Act → Observe → Critique et intègre deux approches algorithmiques complémentaires : le **backtracking** pour la recherche de plans faisables, et la **programmation dynamique avec mémoïsation** pour la réutilisation des sous-problèmes.

Le défi central n'est pas l'intelligence du raisonnement, mais la **fiabilité** : validation stricte des schémas, injection contrôlée de pannes, arrêt propre sur erreur, et isolation entre runs concurrents.

**Secteur choisi** : Tourisme et hôtellerie — Tunisie. Les KPIs produits (taux d'occupation moyen, revenu moyen par nuitée, top régions) correspondent aux métriques opérationnelles réelles de l'Office National du Tourisme Tunisien (ONTT). Le dataset `tourism_big.csv` (5 400 enregistrements) utilise des paramètres statistiques alignés sur les indicateurs ONTT publics — fourchettes de prix par catégorie d'étoiles, taux d'occupation moyens par région — et constitue un jeu de données synthétique à distribution réaliste, adapté à un contexte pédagogique.

---

## 2. Architecture système

Le système est organisé en couches distinctes :

**Couche orchestration** (`orchestrator/`) : le `RunManager` pilote la boucle complète, le `Planner` génère le plan via BT+DP, l'`Executor` exécute les tools avec validation de schéma, et le `Critic` valide la chaîne de résultats.

**Couche tools** (`tools/`) : les tools read-only couvrent la lecture CSV, le calcul de KPIs, l'appel API HTTP, la génération de rapport et la visualisation. Tous retournent un `ToolOutputBase(success, data, error)` uniforme.

**Couche sécurité** (`security/`) : `security.py` est la source unique de vérité pour les allow-lists de fichiers (`ALLOWED_FILES`) et d'hôtes HTTP (`ALLOWED_HOSTS`). La redaction est appliquée via les fonctions `redact()`, `safe_path()` et `redact_dict()` avant toute écriture dans les logs ou la GUI. Les chemins absolus, clés API, emails et numéros sensibles sont automatiquement masqués.

**Couche interface** (`gui/`) : une interface Streamlit expose le lanceur de scénarios, l'historique des runs, et les métriques de session.

---

## 3. Algorithmes de planification

### 3.1 Backtracking

Le Planner modélise le planning comme une recherche dans l'espace des séquences d'étapes possibles parmi `["read_file", "validate", "compute_kpis", "compute_kpis_dp"]`. À chaque nœud, il étend le chemin courant d'une étape et évalue sa faisabilité via `is_feasible()` avant de continuer.

Trois règles de pruning sont appliquées :

- `validate` ou `compute_*` sans `read_file` préalable → branche élagée
- `read_file` apparaissant après `validate` ou `compute_*` → élagée (ordre invalide)
- `compute_kpis` et `compute_kpis_dp` dans le même plan → élagée (redondance)

Pour les deux scénarios, l'espace est petit (4 étapes, plans de longueur 3) : le Planner génère exactement **4 plans faisables** en moins de 2 ms, avec plusieurs branches infeasibles pruned.

### 3.2 Dynamic Programming

La récurrence `DP[hash(data)]` est mémoïsée via un dictionnaire `memo` partagé entre les appels à `compute_kpis_dp()`. La clé est construite sur le **contenu** du dataset (hash MD5 du JSON trié), garantissant que deux appels avec des données identiques retournent le résultat mis en cache sans recalcul.

Le cache est isolé par run (le `memo` est passé explicitement, jamais partagé globalement), ce qui évite les fuites de données cross-run sous concurrence.

Le bénéfice est visible sur des runs répétés : le 1er run calcule et stocke, les suivants récupèrent le résultat en cache (cache HIT).

### 3.3 Comparaison BT vs BT+DP

| Métrique | BT seul (compute_kpis) | BT+DP (compute_kpis_dp) |
|---|---|---|
| Temps moyen (5 runs) | ~0.088 ms | ~0.547 ms (1er run) / ~0.01 ms (runs suivants) |
| Taille du cache | N/A | 1 entrée (données identiques) |
| Plans explorés | 4 | 4 |
| Résultat | Identique | Identique |

**Note** : Sur un dataset de 10 lignes, le surcoût du hash MD5 et de la sérialisation JSON rend le 1er appel DP plus lent que le calcul direct. Le bénéfice de la mémoïsation devient significatif à partir du 2e appel avec les mêmes données, et serait plus marquant sur un dataset de plusieurs milliers de lignes ou avec des objectifs plus nombreux.

---

## 4. Scénario 1 — Dashboard KPI local (tourism.csv)

**Contexte** : Un agent analytique lit le dataset hôtelier tunisien, calcule les KPIs opérationnels, et produit un rapport structuré pour un dashboard décisionnel.

**Pipeline exécuté** : `read_file → validate → compute_kpis` (ou `compute_kpis_dp`)

**KPIs produits** :

| Indicateur | Valeur |
|---|---|
| Prix moyen par nuitée | 231,5 TND |
| Taux d'occupation moyen | 66,0 % |
| Meilleur hôtel (occupation) | Hasdrubal (95 % — Djerba) |
| Hôtel le plus cher | Résidence Tunis (500 TND) |

**Occupation par région** :

| Région | Taux d'occupation |
|---|---|
| Djerba | 92,5 % |
| Sousse | 85,0 % |
| Mehdia | 80,0 % |
| Tunis | 62,5 % |
| Hammamet | 60,0 % |
| Nabeul | 55,0 % |
| Douz | 40,0 % |
| Zarzis | 30,0 % |

**Modes de panne testés** : `missing_file` (fichier introuvable), `corrupted` (colonne manquante), `empty` (dataset vide). Chaque mode aboutit à un arrêt propre avec statut `FAIL` et message explicite — aucune exception non contrôlée.

---

## 5. Scénario 2 — Corrélation Météo / Occupation par Région (Open-Meteo API)

**Contexte** : L'agent récupère les températures moyennes de juillet 2024 pour chaque région tunisienne via l'API Open-Meteo, puis croise ces données avec les taux d'occupation du Scénario 1. L'objectif business est d'identifier l'influence de la température estivale sur le comportement touristique, en vue d'une stratégie de tarification dynamique haute/basse saison.

**Source** : Open-Meteo Historical Weather API (`archive-api.open-meteo.com`) — données météo horaires/journalières, libre d'accès, sans clé API.

**Pipeline exécuté** :

Pour chacune des 8 régions (`Djerba`, `Sousse`, `Hammamet`, `Tunis`, `Zarzis`, `Douz`, `Nabeul`, `Mehdia`) :
1. Construction de l'URL avec coordonnées GPS de la région et période `2024-07-01 → 2024-07-31`
2. `fetch_with_retry()` : appel HTTP avec retry borné (max 3 tentatives, backoff exponentiel 2^n secondes, timeout 8s)
3. `validate_openmeteo_response()` : vérification des champs `daily.temperature_2m_mean`
4. `compute_region_weather()` : calcul de la température moyenne, min, max juillet
5. `correlate_weather_occupancy()` : croisement avec `KNOWN_OCCUPANCY` (Scénario 1)

**Résultat type** :

| Région | Temp. moy. juillet | Occupation |
|---|---|---|
| Djerba | ~31°C | 92,5 % |
| Sousse | ~32°C | 85,0 % |
| Mehdia | ~30°C | 80,0 % |
| Hammamet | ~29°C | 60,0 % |
| Tunis | ~28°C | 62,5 % |
| Nabeul | ~29°C | 55,0 % |
| Douz | ~41°C | 40,0 % |
| Zarzis | ~33°C | 30,0 % |

**Insight généré automatiquement** : Les régions côtières (temp ≤ 34°C) affichent une occupation moyenne nettement supérieure aux régions désertiques/intérieures (temp > 34°C comme Douz à ~41°C). Recommandation : appliquer une tarification dynamique haute saison sur Djerba et Sousse (occupation > 80 %).

**Modes de panne testés** :

| Mode | Comportement attendu |
|---|---|
| `bad_host` | URL hors allow-list → bloquée par sécurité, retour `None` immédiat |
| `timeout` | Paramètres invalides → erreur API ou timeout → arrêt propre après 2 retries |
| `missing_region` | Région inconnue injectée → fetch échoue → région ignorée, les 8 autres traitées normalement |
| `none` | Exécution normale complète |

**Contrat de tâche (`build_task()`)** : chaque exécution produit un dictionnaire structuré avec `objectives`, `budget`, `allowed_hosts`, `season`, `regions`, `constraints` et `validation_rule` — utilisable directement par le Planner.

---

## 6. Sécurité

Le module `security.py` centralise toutes les règles de protection et est importé par `tools.py`, `scenario2.py`, `main.py` et `app.py`.

**Contrôles implémentés** :

| Risque | Contrôle |
|---|---|
| Path traversal (`../../etc/passwd`) | Allow-list `ALLOWED_FILES` dans `tools.py` — tout fichier absent est bloqué avant ouverture |
| Hôte HTTP non autorisé | Allow-list `ALLOWED_HOSTS` dans `scenario2.py` — vérification avant tout appel réseau |
| Exposition de chemins dans les logs | `safe_path()` retourne uniquement le `basename` |
| Clés API / tokens dans les logs | `redact()` masque via regex les patterns `apikey=`, `token=` |
| Données PII (email, numéros) | `redact()` masque emails et séquences de 13-16 chiffres |
| Fuites cross-run sous concurrence | Cache `memo` passé explicitement — jamais de variable globale partagée |

Les données sont entièrement synthétiques — aucune PII ou donnée commerciale réelle dans les datasets soumis.

---

## 7. Tests

La suite `test_project.py` couvre 10 classes de tests organisées par module :

**Tests unitaires (tools.py)** : `validate_data` sur données valides, None, vides, colonnes manquantes, types invalides. `compute_kpis` vérifie les valeurs attendues (prix moyen, occupation Djerba = 92,5 %, meilleur hôtel). `compute_kpis_dp` vérifie l'égalité avec `compute_kpis`, le comportement du cache (1 entrée après 1 appel, toujours 1 après 5 appels identiques, 2 pour des données différentes).

**Tests de sécurité (allow-list)** : `read_file("../../etc/passwd")` → `None`. `read_file("/etc/shadow")` → `None`. `read_file("../secret.csv")` → `None`. `read_file("data_confidentiel.csv")` → `None`. `read_file("")` → `None`. `read_file("wrong_file.csv")` (dans l'allow-list, fichier absent sur disque) → `None`.

**Tests de pruning (agents.py)** : `is_feasible(["validate"])` → `False`. `is_feasible(["validate", "read_file"])` → `False` (ordre invalide). `is_feasible(["read_file", "compute_kpis", "compute_kpis_dp"])` → `False` (redondance). `is_feasible(["read_file", "validate", "compute_kpis"])` → `True`.

**Tests du Planner** : exactement 4 plans générés, tous de longueur 3, tous contenant `read_file`, aucun avec les deux méthodes de calcul, `read_file` toujours avant `validate` et `compute_*`, aucune étape dupliquée.

**Tests du Critic** : `None` → `FAIL`. Occupation hors [0,100] → `FAIL`. Prix négatif → `FAIL`. Clé manquante → `FAIL` avec nom de la clé. Résultat valide → `SUCCESS`.

**Tests de redaction (security.py)** : `apikey=abc123` → masqué. Chemin `/home/user/fichier` → masqué. Email → masqué. Numéro de carte → masqué. Texte neutre → inchangé. `safe_path("/home/user/tourism.csv")` → `"tourism.csv"`.

**Tests de sécurité HTTP (scenario2.py)** : `fetch_with_retry("https://private-api.example.com/...")` → `None`. `run_scenario2("bad_host")` → `None`. Réponse Open-Meteo vide → validation échouée. Réponse avec un seul point → transformation échouée (`None`). Réponse avec 3 points valides → structure `series`, `yoy_change_pct`, `latest_value` correctes.

**Test de stress concurrence** : 10 runs parallèles (threading) sur `tourism.csv` — vérification que tous les résultats ont la même structure, aucun `None`, aucune clé manquante. Absence de leakage d'état cross-run confirmée.

---

## 8. Limitations et perspectives

**Limitations actuelles** :

Le bénéfice de la mémoïsation DP est modeste sur le dataset de 10 lignes utilisé dans les benchmarks — le hash MD5 + sérialisation JSON coûte plus cher que le calcul lui-même. Sur `tourism_big.csv` (5 400 lignes), l'avantage serait nettement plus visible.

L'API Open-Meteo fournit des températures journalières, pas des indicateurs touristiques directs. La corrélation température/occupation est une approximation pédagogique cohérente avec la réalité (l'ONTT publie des statistiques saisonnières qui confirment la surperformance estivale des régions côtières), mais elle n'établit pas de causalité statistique rigoureuse.

**Perspectives** :

Intégrer les arrivées touristiques réelles par année depuis l'API World Bank (`ST.INT.ARVL`) pour enrichir le Scénario 2 avec une dimension temporelle (évolution post-COVID, impact des événements géopolitiques). Étendre le Planner à des plans parallèles — les étapes indépendantes (fetch météo région A et région B) pourraient s'exécuter en `asyncio` concurrent pour réduire la latence totale du Scénario 2. Ajouter un modèle de régression simple (température → occupation) pour quantifier la corrélation et produire des prévisions d'occupation par région et par mois.
