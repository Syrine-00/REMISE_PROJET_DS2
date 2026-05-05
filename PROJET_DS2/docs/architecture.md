# Architecture — Tunisia Tourism Multi-Agent Orchestrator

## 1. Vue d'ensemble

Le système est un orchestrateur multi-agent conçu pour analyser des données touristiques tunisiennes. Il suit la boucle agentique classique **Plan → Act → Observe → Critique** et expose deux scénarios : traitement de données CSV locales (Scénario 1) et récupération d'indicateurs macro via API HTTP (Scénario 2).

```
┌─────────────────────────────────────────────────────────────┐
│                        GUI (Streamlit)                       │
│              app.py — lanceur + historique runs              │
└──────────────────────────┬──────────────────────────────────┘
                           │ asyncio
┌──────────────────────────▼──────────────────────────────────┐
│                      RunManager                              │
│   run_id · logs · failure_type · planning_mode               │
│   ┌──────────┐   ┌──────────┐   ┌──────────┐               │
│   │ Planner  │──▶│ Executor │──▶│  Critic  │               │
│   └──────────┘   └──────────┘   └──────────┘               │
└──────────────────────────────────────────────────────────────┘
         │                  │
┌────────▼──────┐  ┌────────▼───────────────────────┐
│  orchestrator/ │  │           tools/                │
│  planner.py    │  │  read_csv_tool.py               │
│  executor.py   │  │  compute_kpis.py                │
│  critic.py     │  │  api_tool.py                    │
│  run_manager   │  │  report.py · visualisation.py   │
└────────────────┘  │  schemas.py                     │
                    └─────────────┬───────────────────┘
                                  │
                    ┌─────────────▼───────────────────┐
                    │          security/               │
                    │          policy.py               │
                    │  ALLOWED_PATHS · ALLOWED_HOSTS   │
                    └─────────────────────────────────┘
```

## 2. Composants principaux

### 2.1 Orchestrator

| Fichier | Rôle |
|---|---|
| `planner.py` | Génère un plan d'exécution (liste de steps) via BT ou BT+DP |
| `executor.py` | Exécute chaque tool, valide les schémas, retourne `ToolOutputBase` |
| `critic.py` | Valide la chaîne complète de résultats selon le type de tâche |
| `run_manager.py` | Orchestre la boucle, injecte les pannes, persiste les logs JSON |

### 2.2 Tools

| Fichier | Type | Description |
|---|---|---|
| `read_csv_tool.py` | Read-only | Lit `tourism_big.csv`, valide le schéma Pydantic |
| `compute_kpis.py` | Read-only | Calcule `average_occupancy_rate`, `total_revenue`, `top_regions` via pandas |
| `api_tool.py` | Read-only | Appelle Open-Meteo (Tunis), fallback mock si hors-ligne |
| `report.py` | Read-only | Génère le rapport final + graphique base64 |
| `visualisation.py` | Read-only | Bar chart matplotlib → PNG base64 |
| `schemas.py` | — | Modèles Pydantic pour tous les inputs/outputs + helpers de validation |

### 2.3 Security

`security/policy.py` est la **source unique de vérité** pour les allow-lists :

```python
ALLOWED_PATHS  = ["data_synthetic/tourism_big.csv", "data_synthetic/tourism_kpis.csv"]
ALLOWED_HOSTS  = ["api.open-meteo.com", "api.worldbank.org"]
```

Toute tentative d'accès hors allow-list est bloquée au niveau du schéma Pydantic (`field_validator`) avant même l'exécution.

### 2.4 Workflow

```
workflow/
  scenario1.py  →  build_task() type="csv"
  scenario2.py  →  build_task() type="api"
```

Chaque tâche définit : `name`, `type`, `objectives`, `budget`, `expected`.

## 3. Flux d'exécution détaillé

```
main.py / GUI
    │
    ▼
RunManager.__init__()          # run_id = RUN-{uuid8}
    │
    ▼
Planner.plan_with_metrics()    # BT + DP, retourne steps[] + metrics{}
    │
    ├── BT : backtrack_search() → explored, pruned, bt_plan
    └── DP : dp_search() via lru_cache → cache_hits, dp_plan
    │
    ▼  (pour chaque step dans steps[])
RunManager.execute_step()      # @retry(stop=3, wait=exponential)
    │
    ├── [Typed failure injection] _resolve_failure_step()
    │       bad_path  → read_csv  (S1) | call_api  (S2)
    │       timeout   → call_api  (S2) | read_csv  (S1)
    │       http_429  → call_api  (S2) | read_csv  (S1)
    │       bad_column→ compute_kpis   (S1 + S2)
    │       div_zero  → compute_kpis   (S1 + S2)
    │
    ├── Executor.execute(step, input_data)
    │       → validate_tool_input()   # schéma Pydantic
    │       → tool function()         # appel réel
    │       → ToolOutputBase(success, data, error)
    │
    └── si success=False → log FAILED + break  ← arrêt immédiat
    │
    ▼
Critic.validate(step_data, task)
    │
    ├── type="csv"  : read_csv ∧ compute_kpis.kpis ∧ occupancy≥0 ∧ top_regions
    └── type="api"  : call_api ∧ top_regions ∧ rate≥0 ∧ compute_kpis ∧ report
    │
    ▼
RunManager.save_logs()         # logs/{run_id}.json
```

## 4. Modèle de données

### ToolOutputBase (tous les tools)
```python
class ToolOutputBase(BaseModel):
    success: bool
    data:    Optional[Dict[str, Any]]
    error:   Optional[str]
```

### step_data (accumulé par RunManager)
```python
step_data = {
    "read_csv":     {"rows": [...], "shape": (N, M)},   # S1
    "call_api":     {"top_regions": {...}, "average_occupancy_rate": float, ...},  # S2
    "compute_kpis": {"kpis": {"average_occupancy_rate": float, "total_revenue": float, "top_regions": {...}}},
    "report":       {"report": {...}, "kpis": {...}, "chart_b64": "..."},
}
```

## 5. Concurrence

Chaque `RunManager` instancié porte son propre `run_id`, `logs[]`, et `_plan[]`. Il n'y a **aucun état global mutable** partagé entre runs. Le `lru_cache` du Planner est attaché à l'instance via closure, isolé par instance. Les tests de concurrence (`tests/test_orchestrator.py`) vérifient l'absence de leakage avec `threading.Thread` × 10 runs parallèles.

## 6. Dépendances principales

```
pydantic>=2.0        # schémas et validation
pandas               # compute_kpis, read_csv
httpx                # api_tool (timeout explicite)
tenacity             # bounded retries (stop=3, wait=exponential)
matplotlib           # visualisation (backend Agg)
streamlit            # GUI
pytest + pytest-asyncio  # tests
```