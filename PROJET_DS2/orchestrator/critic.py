from tools.schemas import ToolOutputBase
from typing import Dict, Any


class Critic:
    def validate(self, result: Dict[str, Any], task: Dict[str, Any] = None) -> bool:
        if not isinstance(result, dict):
            return False

        task_type = task.get("type") if task else None

        # ── Scenario 1 (CSV) ──────────────────────────────────────────────────
        # Required chain: read_csv → compute_kpis → report
        # Every step must have produced a non-None dict.
        if task_type == "csv":
            # read_csv must have succeeded
            if not isinstance(result.get("read_csv"), dict):
                return False

            # compute_kpis must have succeeded and contain kpis
            kpis_block = result.get("compute_kpis")
            if not isinstance(kpis_block, dict):
                return False
            kpis = kpis_block.get("kpis")
            if not isinstance(kpis, dict):
                return False
            if "average_occupancy_rate" not in kpis:
                return False
            if kpis["average_occupancy_rate"] < 0:
                return False
            if "top_regions" not in kpis:
                return False
            return True

        # ── Scenario 2 (API) ──────────────────────────────────────────────────
        # Required chain: call_api → compute_kpis → report
        # ALL three steps must have produced a non-None dict.
        if task_type == "api":
            # Step 1: call_api must have succeeded with required fields
            api_block = result.get("call_api")
            if not isinstance(api_block, dict):
                return False
            if "top_regions" not in api_block:
                return False
            if "average_occupancy_rate" not in api_block:
                return False
            rate = api_block.get("average_occupancy_rate", -1)
            if not isinstance(rate, (int, float)) or rate < 0:
                return False

            # Step 2: compute_kpis must have succeeded
            # (bad_column / div_zero inject here -> must be caught)
            kpis_block = result.get("compute_kpis")
            if not isinstance(kpis_block, dict):
                return False
            kpis = kpis_block.get("kpis")
            if not isinstance(kpis, dict):
                return False

            # Step 3: report must have succeeded
            if not isinstance(result.get("report"), dict):
                return False

            return True

        # ── Generic fallback ──────────────────────────────────────────────────
        kpis_block = result.get("compute_kpis")
        if not isinstance(kpis_block, dict):
            return False
        kpis = kpis_block.get("kpis")
        return isinstance(kpis, dict) and len(kpis) > 0