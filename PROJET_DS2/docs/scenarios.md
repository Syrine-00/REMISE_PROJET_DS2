# Scénarios — Contrats de tâches

## Scénario 1 : Dashboard KPI Tourisme Tunisien (données locales)

### Contexte

**Secteur** : Tourisme et hôtellerie — Tunisie  
**Décideur** : Office National du Tourisme Tunisien (ONTT), cellule analytics  
**Objectif opérationnel** : Produire quotidiennement un rapport KPI à partir des données d'occupation et de revenus hôteliers par région, pour orienter les décisions de promotion et d'allocation budgétaire.

### Contrat d'entrée

```python
{
    "name": "Tunisian Tourism KPI Dashboard from Local Data",
    "type": "csv",
    "file": "data_synthetic/tourism_big.csv",
    "objectives": ["data_load", "kpi_compute", "report"],
    "budget": 10,
}
```

**Fichier** : `data_synthetic/tourism_big.csv`  
**Colonnes requises** : `region`, `revenue`, `occupancy_rate`  
**Encodage** : UTF-8, séparateur virgule

### Sortie attendue

```json
{
    "kpis": {
        "average_occupancy_rate": 0.742,
        "total_revenue": 1250000.0,
        "top_regions": {
            "Djerba": 320000,
            "Sousse": 285000,
            "Hammamet": 210000,
            "Tunis": 180000
        }
    },
    "chart_b64": "<PNG base64>"
}
```

### Contraintes

| Contrainte | Valeur |
|---|---|
| Budget steps | 10 |
| Retries max | 3 (via tenacity) |
| Fichiers autorisés | `ALLOWED_PATHS` dans `security/policy.py` |
| Timeout tool | N/A (lecture locale) |

### Règle de validation (Critic)

```
APPROVED si et seulement si :
  result["read_csv"]     est un dict non-None
  result["compute_kpis"] est un dict non-None
  result["compute_kpis"]["kpis"]["average_occupancy_rate"] >= 0
  result["compute_kpis"]["kpis"]["top_regions"] est présent
```

### Plan généré par le Planner

```
Objectifs : data_load → kpi_compute → report
Plan BT/DP : ["read_csv", "compute_kpis", "report"]
```

### Variantes de panne injectées

| Mode | Step ciblé | Comportement attendu |
|---|---|---|
| `bad_path` | `read_csv` | Exception → break → FAILED |
| `bad_column` | `compute_kpis` | success=False → break → REJECTED |
| `div_zero` | `compute_kpis` | Exception → break → FAILED |
| `timeout` | `read_csv` (redirect) | Exception → break → FAILED |
| `http_429` | `read_csv` (redirect) | Exception → break → FAILED |

---

## Scénario 2 : Indicateurs Macro Tourisme via API

### Contexte

**Secteur** : Tourisme et hôtellerie — Tunisie (macro-économique)  
**Décideur** : Analyste économique, Ministère du Tourisme  
**Objectif opérationnel** : Récupérer automatiquement des indicateurs météo/température pour Tunis via Open-Meteo, dériver une enveloppe de revenus touristiques corrélée à la température, et produire un dashboard chart-ready pour le rapport mensuel.

### Contrat d'entrée

```python
{
    "name": "Tunisia Tourism Macro Indicators from Open API",
    "type": "api",
    "objectives": ["api_fetch", "kpi_compute", "report"],
    "budget": 10,
}
```

**Endpoint** : `https://api.open-meteo.com/v1/forecast?latitude=36.8&longitude=10.18&current_weather=true`  
**Fallback** : Mock statique si réseau indisponible (reproductibilité garantie en air-gapped)

### Sortie attendue

```json
{
    "source": "open-meteo.com (live)",
    "temperature_tunis": 24.5,
    "top_regions": {
        "Tunis": 129800,
        "Sousse": 103840,
        "Djerba": 93660
    },
    "total_revenue": 327300,
    "average_occupancy_rate": 72.1
}
```

### Contraintes

| Contrainte | Valeur |
|---|---|
| Budget steps | 10 |
| Retries max | 3 (via tenacity) |
| Hosts autorisés | `ALLOWED_HOSTS` dans `security/policy.py` |
| Timeout HTTP | 8.0 secondes (httpx) |
| Taille réponse | Non bornée explicitement (Open-Meteo retourne < 5 KB) |

### Règle de validation (Critic)

```
APPROVED si et seulement si :
  result["call_api"]     est un dict avec "top_regions" et "average_occupancy_rate"
  result["call_api"]["average_occupancy_rate"] >= 0
  result["call_api"]["top_regions"] est un dict non-vide
  result["compute_kpis"] est un dict non-None avec "kpis"
  result["report"]       est un dict non-None
```

### Plan généré par le Planner

```
Objectifs : api_fetch → kpi_compute → report
Plan BT/DP : ["call_api", "compute_kpis", "report"]
```

### Variantes de panne injectées

| Mode | Step ciblé | Comportement attendu |
|---|---|---|
| `timeout` | `call_api` | Exception → break → FAILED |
| `http_429` | `call_api` | Exception → break → FAILED |
| `bad_path` | `call_api` (redirect S2) | Exception → break → FAILED |
| `bad_column` | `compute_kpis` | success=False → break → REJECTED |
| `div_zero` | `compute_kpis` | Exception → break → FAILED |

---

## Tableau de couverture des pannes

| Panne | Scénario 1 step | Scénario 2 step | Les deux couverts ? |
|---|---|---|---|
| `bad_path` | `read_csv` | `call_api` | ✅ |
| `timeout` | `read_csv` | `call_api` | ✅ |
| `http_429` | `read_csv` | `call_api` | ✅ |
| `bad_column` | `compute_kpis` | `compute_kpis` | ✅ |
| `div_zero` | `compute_kpis` | `compute_kpis` | ✅ |
| `random` | aléatoire | aléatoire | ✅ |