import pytest
from orchestrator.planner import Planner
from workflow.scenario1 import build_task

def test_planner_csv():
    planner = Planner()
    task = build_task()
    plan = planner.plan(task)
    assert len(plan) <= 3
    assert 'read_csv' in plan

def test_pruning():
    # Mock - check logs or metrics
    pass

# Run pytest tests/test_orchestrator.py

