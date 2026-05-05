"""
tests/test_tools.py
===================
Unit tests for tools, Critic, Planner, and concurrency.
All async tests carry @pytest.mark.asyncio so pytest-asyncio picks them
up regardless of asyncio_mode setting.
"""
import pytest
import asyncio
from unittest.mock import patch
from tools.read_csv_tool import read_csv_file
from tools.compute_kpis import compute_kpis
from tools.schemas import ReadCSVInput, validate_tool_input
from orchestrator.critic import Critic
from orchestrator.planner import Planner


# ── Fixtures ───────────────────────────────────────────────────────────────────
@pytest.fixture
def sample_data():
    return [
        {"occupancy_rate": 0.75, "revenue": 10000, "region": "Tunis"},
        {"occupancy_rate": 0.65, "revenue": 8000,  "region": "Sousse"},
    ]

@pytest.fixture
def valid_kpi_step_data():
    return {
        "read_csv": {"rows": 2},           # requis par Critic.validate() pour task_type="csv"
        "compute_kpis": {
            "kpis": {
                "average_occupancy_rate": 0.70,
                "total_revenue": 18000,
                "top_regions": {"Tunis": 10000, "Sousse": 8000},
            }
        },
    }


# ── Schema / security tests ────────────────────────────────────────────────────
def test_read_csv_schema_valid():
    model = ReadCSVInput(file_path="data_synthetic/tourism_big.csv")
    assert model.file_path == "data_synthetic/tourism_big.csv"

def test_read_csv_invalid_path():
    with pytest.raises(ValueError):
        ReadCSVInput(file_path="../secret.csv")

def test_schema_validation_blocks_traversal():
    assert not validate_tool_input("read_csv", {"file_path": "../hack.csv"})


# ── compute_kpis ───────────────────────────────────────────────────────────────
def test_compute_kpis_success(sample_data):
    result = compute_kpis({"data": sample_data})
    assert result.success
    kpis = result.data["kpis"]
    assert "average_occupancy_rate" in kpis
    assert kpis["average_occupancy_rate"] > 0
    assert "top_regions" in kpis
    assert len(kpis["top_regions"]) > 0

def test_compute_kpis_empty_data():
    result = compute_kpis({"data": []})
    assert isinstance(result.success, bool)


# ── Critic ─────────────────────────────────────────────────────────────────────
def test_critic_approves_valid_result(valid_kpi_step_data):
    critic = Critic()
    task = {"type": "csv"}
    assert critic.validate(valid_kpi_step_data, task) is True

def test_critic_rejects_missing_kpis():
    critic = Critic()
    task = {"type": "csv"}
    assert critic.validate({"compute_kpis": {"no_kpis": True}}, task) is False

def test_critic_rejects_none_values():
    critic = Critic()
    task = {"type": "csv"}
    assert critic.validate({"compute_kpis": None, "read_csv": None}, task) is False

def test_critic_rejects_non_dict():
    critic = Critic()
    assert critic.validate("not a dict", None) is False


# ── Failure injection ──────────────────────────────────────────────────────────
def test_failure_injection_read_csv():
    result = read_csv_file({"file_path": "data_synthetic/nonexistent_file.csv"})
    assert result.success is False
    assert result.error is not None

def test_failure_injection_bad_kpi_data():
    result = compute_kpis({"data": [{"wrong_col": 1}]})
    assert result.success is False


# ── Planner ────────────────────────────────────────────────────────────────────
def test_planner_csv_plan():
    planner = Planner()
    task = {"type": "csv", "objectives": ["data_load", "kpi_compute", "report"], "budget": 10}
    plan = planner.plan(task)
    assert plan == ["read_csv", "compute_kpis", "report"]

def test_planner_api_plan():
    planner = Planner()
    task = {"type": "api", "objectives": ["api_fetch", "kpi_compute", "report"], "budget": 10}
    plan = planner.plan(task)
    assert plan == ["call_api", "compute_kpis", "report"]

def test_planner_respects_budget():
    planner = Planner()
    task = {"type": "csv", "objectives": ["data_load", "kpi_compute", "report"], "budget": 0}
    plan = planner.plan(task)
    assert isinstance(plan, list)

def test_planner_bt_real_branching():
    """
    BT must explore >1 branch when an objective has multiple candidates.
    data_load  → read_csv | read_parquet
    kpi_compute→ compute_kpis | quick_stats
    """
    planner = Planner()
    plan, explored, pruned = planner.backtrack_search(
        ["data_load", "kpi_compute", "report"], budget=10
    )
    assert explored > 1, "BT should explore more than 1 node with branching objectives"
    assert plan[0] == "read_csv"          # first candidate wins
    assert plan[1] == "compute_kpis"

def test_planner_bt_prunes_on_zero_budget():
    """BT prunes all branches immediately when budget=0."""
    planner = Planner()
    plan, explored, pruned = planner.backtrack_search(
        ["data_load", "kpi_compute", "report"], budget=0
    )
    assert pruned > 0
    assert plan == []

def test_planner_dp_cache_accumulates():
    """
    Cache hit ratio must rise when the same sub-problems are seen in
    repeated plan() calls on the same Planner instance.
    """
    planner = Planner()
    task = {"type": "csv", "objectives": ["data_load", "kpi_compute", "report"], "budget": 10}
    # First call: all misses
    planner.plan(task)
    info_after_1 = planner._cached_dp.cache_info()
    # Second call: sub-problems already cached → hits > 0
    planner.plan(task)
    info_after_2 = planner._cached_dp.cache_info()
    assert info_after_2.hits > info_after_1.hits, (
        "Cache hits should increase on repeated plan() calls"
    )


# ── Concurrency test ───────────────────────────────────────────────────────────
async def _run_isolated(scenario_type: str):
    """Launch a full run and return (run_id, logs)."""
    from orchestrator.run_manager import RunManager
    task = {
        "type": scenario_type,
        "objectives": (
            ["data_load", "kpi_compute", "report"]
            if scenario_type == "csv"
            else ["api_fetch", "kpi_compute", "report"]
        ),
        "file": "data_synthetic/tourism_big.csv",
        "budget": 10,
    }
    manager = RunManager(failure_inject_prob=0.0)
    await manager.run(task)
    return manager.run_id, manager.logs


@pytest.mark.asyncio
async def test_concurrent_runs_isolated():
    """
    3 runs in parallel — each run must have a unique run_id and its
    logs must contain only entries for that run_id (no state leakage).
    """
    results = await asyncio.gather(
        _run_isolated("csv"),
        _run_isolated("csv"),
        _run_isolated("csv"),
    )
    run_ids = [r[0] for r in results]
    assert len(set(run_ids)) == 3, "run_ids must be unique across concurrent runs"

    for run_id, logs in results:
        for entry in logs:
            assert entry["run_id"] == run_id, (
                f"State leak: log entry for {entry['run_id']} "
                f"found in logs of {run_id}"
            )
