def build_task(failure_mode=False):
    task = {
        "name": "Tunisian Tourism KPI Dashboard from Local Data",
        "type": "csv",
        "file": "data_synthetic/tourism_big.csv",
        "objectives": ["data_load", "kpi_compute", "report"],
        "budget": 10,
        "expected": {
            "kpis": {"average_occupancy_rate": float, "top_regions": dict}
        }
    }
    return task
