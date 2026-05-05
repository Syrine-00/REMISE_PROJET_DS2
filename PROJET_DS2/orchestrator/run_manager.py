import uuid, json, os, random, asyncio
from datetime import datetime
from typing import Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential

from orchestrator.planner import Planner
from orchestrator.executor import Executor
from orchestrator.critic import Critic

def _adapt_api_to_rows(api_data: dict) -> list:
    top_regions = api_data.get("top_regions", {})
    avg_occ     = api_data.get("average_occupancy_rate", 75) / 100
    return [
        {"region": r, "revenue": rev, "occupancy_rate": avg_occ}
        for r, rev in top_regions.items()
    ]

# ── Failure injection helpers ──────────────────────────────────────────────────
FAILURE_TYPES = {
    "none":        "Aucune panne",
    "random":      "Panne aléatoire (prob. 30 %)",
    "bad_path":    "Mauvais chemin fichier CSV",
    "timeout":     "Timeout HTTP simulé",
    "http_429":    "HTTP 429 Rate-Limit simulé",
    "bad_column":  "Colonne manquante dans les données",
    "div_zero":    "Division par zéro dans le KPI",
}

# BUG FIX 3: Map each failure type to the step it should actually target.
# Previously, "timeout" and "http_429" targeted "call_api" unconditionally.
# On scenario 1, there is no call_api step → the failure was silently ignored
# and the run succeeded. The fix: network failures target "call_api" on
# scenario 2, but target "read_csv" (simulating a slow/hung file read)
# on scenario 1 so that the injection is always observable.
def _resolve_failure_step(failure_type: str, step: str, plan: list) -> bool:
    """
    Return True if this (failure_type, step) combination should trigger.
    The plan list is used to detect which steps are actually present,
    so every failure type always hits a real step regardless of scenario.

    Mapping rules:
      bad_path  → read_csv  if in plan (scenario 1)
                  call_api  if in plan (scenario 2 — no read_csv)
      timeout   → call_api  if in plan (scenario 2)
                  read_csv  if in plan (scenario 1 — no call_api)
      http_429  → same as timeout
      bad_column→ compute_kpis (present in both scenarios)
      div_zero  → compute_kpis (present in both scenarios)
    """
    ft = failure_type
    has_api_step = "call_api" in plan
    has_csv_step = "read_csv" in plan

    if ft == "bad_path":
        # scenario 1 has read_csv; scenario 2 does not → redirect to call_api
        if has_csv_step:
            return step == "read_csv"
        else:
            return step == "call_api"

    if ft in ("timeout", "http_429"):
        if has_api_step:
            return step == "call_api"
        else:
            return step == "read_csv"

    if ft == "bad_column":
        return step == "compute_kpis"

    if ft == "div_zero":
        return step == "compute_kpis"

    return False  # "none" and "random" handled separately


class RunManager:
    def __init__(self, failure_inject_prob: float = 0.0,
                 failure_type: str = "none",
                 planning_mode: str = "bt_dp"):
        self.run_id        = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        self.logs          = []
        self.failure_prob  = failure_inject_prob
        self.failure_type  = failure_type
        self.planning_mode = planning_mode
        self.planner_metrics: Dict[str, Any] = {}
        self._plan: list = []  # stored after planning so execute_step can read it

    def log_step(self, step_id: str, step_name: str, event: str):
        entry = {
            "run_id":    self.run_id,
            "step_id":   step_id,
            "step_name": step_name,
            "event":     event,
            "timestamp": datetime.now().isoformat(),
        }
        self.logs.append(entry)
        print(f"[{self.run_id}] {step_id} {step_name}: {event}")

    def save_logs(self):
        os.makedirs("logs", exist_ok=True)
        with open(f"logs/{self.run_id}.json", "w") as f:
            json.dump(self.logs, f, indent=2)

    def _should_inject_random(self) -> bool:
        return self.failure_type == "random" and random.random() < self.failure_prob

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def execute_step(self, step: str, input_data: Dict[str, Any]) -> Dict[str, Any]:
        ft = self.failure_type

        # ── Typed failure injection (BUG FIX 3 applied here) ──────────────────
        if ft not in ("none", "random") and _resolve_failure_step(ft, step, self._plan):
            if ft == "bad_path":
                raise Exception("Injected bad_path: file not found '../hack.csv'")
            if ft == "timeout":
                raise Exception(
                    f"Injected timeout on step '{step}': "
                    + ("HTTPx ReadTimeout after 8s" if step == "call_api"
                       else "FileSystem ReadTimeout after 8s")
                )
            if ft == "http_429":
                raise Exception(
                    f"Injected HTTP 429 on step '{step}': "
                    + ("Rate-Limit — retry after 60s" if step == "call_api"
                       else "Simulated rate-limit on file read")
                )
            if ft == "bad_column":
                input_data = {"data": [{"wrong_col": 0}]}  # corrupt data silently
            if ft == "div_zero":
                raise Exception("Injected ZeroDivisionError in KPI aggregation")

        # ── Random failure injection ───────────────────────────────────────────
        if self._should_inject_random():
            raise Exception(f"Injected random failure on step '{step}'")

        executor = Executor()
        result = executor.execute(step, input_data)
        if hasattr(result, "model_dump"):
            return result.model_dump()
        return result if isinstance(result, dict) else {"success": False, "error": str(result)}

    async def run(self, task: Dict[str, Any], max_steps: int = 20) -> Dict[str, Any]:
        planner = Planner(mode=self.planning_mode)
        critic  = Critic()

        steps, self.planner_metrics = planner.plan_with_metrics(task)
        self._plan = steps  # make plan visible to execute_step for BUG FIX 3

        if len(steps) > max_steps:
            return {"error": "Plan trop long — élagué"}

        step_data: Dict[str, Any] = {}

        for i, step in enumerate(steps):
            step_id = f"STEP_{(i+1):03d}"

            if step == "read_csv":
                input_data = {"file_path": task.get("file")}
            elif step == "compute_kpis":
                if task.get("type") == "api":
                    rows = _adapt_api_to_rows(step_data.get("call_api") or {})
                else:
                    rows = (step_data.get("read_csv") or {}).get("rows", [])
                input_data = {"data": rows}
            elif step == "report":
                input_data = {"data": step_data.get("compute_kpis") or {}}
            elif step == "call_api":
                input_data = {}
            else:
                input_data = {}

            self.log_step(step_id, step, "STARTED")
            try:
                result = await self.execute_step(step, input_data)
                if result.get("success"):
                    step_data[step] = result.get("data")
                    self.log_step(step_id, step, "SUCCESS")
                else:
                    # Step returned success=False (e.g. bad_column corrupt data)
                    # Must break — do NOT continue to downstream steps
                    step_data[step] = None
                    self.log_step(step_id, step, f"FAILED: {result.get('error', 'success=False')}")
                    break
            except Exception as e:
                self.log_step(step_id, step, f"FAILED: {e}")
                step_data[step] = None
                break

        if critic.validate(step_data, task):
            self.log_step("FINAL", "CRITIC", "APPROVED")
        else:
            self.log_step("FINAL", "CRITIC", "REJECTED")

        self.save_logs()
        return step_data