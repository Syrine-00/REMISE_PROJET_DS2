# Design — Backtracking, Dynamic Programming & Sécurité

## 1. Modélisation du planning comme recherche contrainte

### 1.1 Espace d'états

Un **état** est un tuple `(objectifs_restants, budget_restant)` :

```
state = (remaining: Tuple[str, ...], budget: int)
```

Deux branches sont **différentes** si et seulement si elles diffèrent sur au moins un de ces deux composants. Le vecteur d'état est donc minimal et bien défini.

### 1.2 Ensemble de décisions à chaque nœud

Pour chaque objectif `obj = remaining[0]`, les candidats sont définis dans `OBJECTIVE_CANDIDATES` :

```python
OBJECTIVE_CANDIDATES = {
    "data_load":   ["read_csv",     "read_parquet"],
    "kpi_compute": ["compute_kpis", "quick_stats"],
    "api_fetch":   ["call_api",     "call_api_v2"],
    "report":      ["report"],
}
```

Chaque candidat a un coût entier dans `TOOL_COST`. La décision est : quel tool choisir pour satisfaire l'objectif courant ?

### 1.3 Prédicats de faisabilité

Un branch est **pruné** si l'une des conditions suivantes est vraie :

| Condition | Raison |
|---|---|
| `budget <= 0` | Budget épuisé — aucun tool ne peut s'exécuter |
| `len(path) >= 20` | Max-step policy — prévient les boucles infinies |
| `TOOL_COST[tool] > budget` | Tool trop coûteux pour le budget restant |
| `obj not in OBJECTIVE_CANDIDATES` | Objectif inconnu — dead-end garanti |

---

## 2. Backtracking (mode `bt_only`)

### 2.1 Algorithme

```python
def recurse(rem, bgt, path):
    explored[0] += 1
    if not rem:                        # plan complet trouvé
        best[0] = list(path); return
    if bgt <= 0 or len(path) >= 20:    # PRUNING — budget ou depth
        pruned[0] += 1; return
    obj = rem[0]
    candidates = OBJECTIVE_CANDIDATES.get(obj)
    if not candidates:                 # PRUNING — objectif inconnu
        pruned[0] += 1; return
    for tool in candidates:
        cost = TOOL_COST.get(tool, 1)
        if cost > bgt:                 # PRUNING — tool trop cher
            pruned[0] += 1; continue
        recurse(rem[1:], bgt - cost, path + [tool])
        if best[0] is not None:        # early exit dès le 1er plan valide
            return
```

### 2.2 Métriques collectées

- `bt_explored` : nombre de nœuds visités
- `bt_pruned` : nombre de branches coupées
- `bt_latency_ms` : temps de recherche en millisecondes
- `bt_plan` : premier plan valide trouvé

---

## 3. Dynamic Programming (mode `bt_dp`)

### 3.1 Définition de l'état DP

```
DP[remaining][budget] = (plan_optimal, coût_minimal)
```

- `remaining` : tuple des objectifs restants (hashable, immuable)
- `budget` : entier (discrétisation naturelle — pas d'approximation nécessaire)

### 3.2 Récurrence

```
DP[(obj, *rest), b] = min over tool in CANDIDATES[obj] where COST[tool] <= b of:
    (tool,) + DP[rest, b - COST[tool]]
```

Cas de base : `DP[(), b] = ((), 0)` pour tout `b`.

### 3.3 Validité de la clé de cache

La clé `(remaining, budget)` est **saine** car :
1. `remaining` est un tuple immuable d'objectifs — deux appels avec la même clé ont exactement les mêmes candidats disponibles.
2. `budget` est discret et exact — pas de collapse ou approximation.
3. Les `OBJECTIVE_CANDIDATES` et `TOOL_COST` sont des constantes globales — ils ne varient pas entre runs.

Donc deux appels avec la même clé produisent **toujours** le même plan optimal. Le cache ne peut pas introduire d'erreur de correction.

### 3.4 Implémentation

```python
@lru_cache(maxsize=2048)
def _cached_dp(remaining: Tuple[str, ...], budget: int) -> Tuple[Tuple, int]:
    ...
```

Le `lru_cache` est attaché à l'**instance** Planner via closure — isolé par run, pas de leakage cross-run.

### 3.5 Métriques collectées

- `cache_hits` / `cache_misses` : via `lru_cache.cache_info()`
- `cache_hit_ratio` = hits / (hits + misses)
- `dp_latency_ms`
- `dp_plan`, `dp_cost`

---

## 4. Comparaison empirique BT vs BT+DP

### 4.1 Protocole

| Paramètre | Valeur |
|---|---|
| Simulateur | Même `Executor` + même `RunManager` |
| Scénarios | Scenario1 (CSV) et Scenario2 (API) |
| Budget | 10 (identique pour les deux modes) |
| Failure injector | Même `_resolve_failure_step()` |
| Répétitions | Via GUI — runs multiples visibles dans l'historique |

### 4.2 Résultats attendus

Pour ces scénarios à faible branchement (2-3 candidats par objectif, 3 objectifs) :

- **BT** : rapide en première exécution, re-explore à chaque appel
- **DP** : première exécution similaire à BT, mais les appels suivants (même sous-problème) bénéficient du cache → latency ≈ 0 ms pour les hits

Le bénéfice du cache est surtout visible avec des runs concurrents ou répétés sur la même tâche.

---

## 5. Idempotence et effets de bord

Tous les tools du projet sont **read-only** (lecture CSV, appel API GET, calcul, rapport). Aucun tool ne mute de données persistantes.

| Tool | Type | Idempotent ? | Remarque |
|---|---|---|---|
| `read_csv` | Read-only | ✅ Oui | Même fichier → même résultat |
| `compute_kpis` | Read-only | ✅ Oui | Fonction pure sur les données |
| `call_api` | Read-only | ✅ Oui | GET sans side-effect ; fallback mock si réseau indisponible |
| `report` | Read-only | ✅ Oui | Génère un PNG en mémoire, pas de write disque |

Les retries via `tenacity` (stop=3, wait=exponential) ne risquent donc pas de double-application.

---

## 6. Modèle de sécurité (threat model)

### 6.1 Risques identifiés et contrôles

| Risque | Contrôle |
|---|---|
| **Path traversal** (ex: `../../etc/passwd`) | `field_validator` Pydantic dans `ReadCSVInput` — appel à `is_path_allowed()` |
| **Exfiltration via arguments** (URL arbitraire) | `field_validator` dans `CallAPIInput` — appel à `is_host_allowed()` |
| **HTTP non borné** | `httpx.get(..., timeout=8.0)` + allow-list des hosts |
| **Leakage de secrets dans les logs** | Logs contiennent uniquement les clés de résultats, pas les valeurs brutes ; pas de tokens/passwords dans le code |
| **Cross-run data leakage** | Chaque `RunManager` a ses propres `logs[]`, `_plan[]`, `run_id` — pas de mutable global |
| **Injection de chemin via GUI** | Le sélecteur de scénario dans `app.py` est un `selectbox` contrôlé — pas d'input libre |

### 6.2 Allow-lists (source unique : `security/policy.py`)

```python
ALLOWED_PATHS = [
    "data_synthetic/tourism_big.csv",
    "data_synthetic/tourism_kpis.csv",
]

ALLOWED_HOSTS = [
    "api.open-meteo.com",
    "api.worldbank.org",
]
```

Tout accès hors de ces listes lève une `ValueError` Pydantic avant l'exécution du tool.

### 6.3 Données synthétiques

Le dataset `tourism_big.csv` est entièrement synthétique — aucune donnée personnelle réelle, aucun secret commercial. Les colonnes (`region`, `revenue`, `occupancy_rate`) sont représentatives du secteur touristique tunisien mais générées programmatiquement.