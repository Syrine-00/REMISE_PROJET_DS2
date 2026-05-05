# PROJET DS2 - Orchestration Multi-Agents Tourisme Tunisien

## Installation
```bash
pip install -r requirements.txt
```

## Run
```bash
python main.py  # CLI 1/2 tourism
streamlit run gui/app.py  # GUI
python -m pytest tests/ -v  # Tests (Windows fix)
```

## Structure
- orchestrator/ : Agents (Planner BT/DP, Executor, Critic)
- tools/ : CSV/KPI/API + Pydantic schemas
- workflow/ : Scenarios tourism CSV/API
- data_synthetic/ : tourism_big.csv
- docs/ : rapport_final.md
- logs/ : RUN-*.json evidence

## Evidence
- Pruning : 20k branches
- DP : cache >3, cost optimal 3
- KPIs : occupancy 78%, top Tunis

