"""
orchestrator/planner.py — BT + DP dual-mode planner
====================================================
mode="bt_only" : backtracking search only (no cache reuse)
mode="bt_dp"   : backtracking + lru_cache memoisation (default)

Each objective maps to 2-3 candidate tools so BT has real branches to
explore and prune — making the explored/pruned counts meaningful.
"""
import time
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

OBJECTIVE_CANDIDATES: Dict[str, List[str]] = {
    "data_load":   ["read_csv",     "read_parquet"],
    "kpi_compute": ["compute_kpis", "quick_stats"],
    "api_fetch":   ["call_api",     "call_api_v2"],
    "report":      ["report"],
}
TOOL_COST: Dict[str, int] = {
    "read_csv": 1, "read_parquet": 2,
    "compute_kpis": 1, "quick_stats": 1,
    "call_api": 1, "call_api_v2": 2,
    "report": 1,
}


class Planner:
    def __init__(self, mode: str = "bt_dp"):
        self.mode = mode   # "bt_only" | "bt_dp"

        @lru_cache(maxsize=2048)
        def _cached_dp(remaining: Tuple[str, ...], budget: int) -> Tuple[Tuple, int]:
            if not remaining:
                return (), 0
            if budget <= 0:
                return (), int(1e9)
            obj = remaining[0]
            candidates = OBJECTIVE_CANDIDATES.get(obj)
            if not candidates:
                return (), int(1e9)
            best_plan, best_cost = (), int(1e9)
            for tool in candidates:
                cost = TOOL_COST.get(tool, 1)
                if cost > budget:
                    continue
                sub_plan, sub_cost = _cached_dp(remaining[1:], budget - cost)
                if cost + sub_cost < best_cost:
                    best_cost = cost + sub_cost
                    best_plan = (tool,) + sub_plan
            return best_plan, best_cost

        self._cached_dp = _cached_dp

    # ── DP search ─────────────────────────────────────────────────────────────
    def dp_search(self, remaining: Tuple, budget: int) -> Tuple[List[str], int]:
        plan_tuple, cost = self._cached_dp(remaining, budget)
        return list(plan_tuple), cost

    # ── BT search ─────────────────────────────────────────────────────────────
    def backtrack_search(self, remaining: List[str], budget: int) -> Tuple[List[str], int, int]:
        explored = [0]; pruned = [0]; best: List = [None]
        def recurse(rem, bgt, path):
            explored[0] += 1
            if not rem:
                if best[0] is None:
                    best[0] = list(path)
                return
            if bgt <= 0 or len(path) >= 20:
                pruned[0] += 1; return
            obj = rem[0]
            candidates = OBJECTIVE_CANDIDATES.get(obj)
            if not candidates:
                pruned[0] += 1; return
            for tool in candidates:
                cost = TOOL_COST.get(tool, 1)
                if cost > bgt:
                    pruned[0] += 1; continue
                recurse(rem[1:], bgt - cost, path + [tool])
                if best[0] is not None:
                    return
        recurse(remaining, budget, [])
        return (best[0] or []), explored[0], pruned[0]

    # ── Public API ─────────────────────────────────────────────────────────────
    def plan_with_metrics(self, task: Dict[str, Any]) -> Tuple[List[str], Dict]:
        objectives = task.get("objectives", ["data_load", "kpi_compute", "report"])
        budget     = task.get("budget", 10)
        remaining  = tuple(objectives)

        # ── BT (always run for comparison numbers) ─────────────────────────
        t0 = time.perf_counter()
        bt_plan, bt_explored, bt_pruned = self.backtrack_search(list(remaining), budget)
        bt_latency = time.perf_counter() - t0

        # ── DP (only when mode == bt_dp) ───────────────────────────────────
        dp_plan: List[str] = []
        dp_latency = 0.0
        cache_hits = cache_misses = cache_size = 0

        if self.mode == "bt_dp":
            t0 = time.perf_counter()
            dp_plan, dp_cost = self.dp_search(remaining, budget)
            dp_latency = time.perf_counter() - t0
            info = self._cached_dp.cache_info()
            cache_hits   = info.hits
            cache_misses = info.misses
            cache_size   = info.currsize

        metrics = {
            "mode":          self.mode,
            "bt_latency_ms": round(bt_latency * 1000, 3),
            "bt_explored":   bt_explored,
            "bt_pruned":     bt_pruned,
            "bt_plan":       bt_plan,
            "dp_latency_ms": round(dp_latency * 1000, 3),
            "dp_plan":       dp_plan,
            "cache_hits":    cache_hits,
            "cache_misses":  cache_misses,
            "cache_size":    cache_size,
            "cache_hit_ratio": (
                cache_hits / (cache_hits + cache_misses)
                if (cache_hits + cache_misses) > 0 else 0.0
            ),
        }

        # Select plan
        if self.mode == "bt_dp" and dp_plan:
            selected = dp_plan
        elif bt_plan:
            selected = bt_plan
        else:
            selected = (["read_csv","compute_kpis","report"] if task.get("type")=="csv"
                        else ["call_api","compute_kpis","report"])

        metrics["selected_plan"] = selected
        print(f"Planner [{self.mode}] → {selected} | BT: explored={bt_explored} pruned={bt_pruned} | DP cache: {cache_hits}h/{cache_misses}m")
        return selected, metrics

    def plan(self, task: Dict[str, Any]) -> List[str]:
        plan, _ = self.plan_with_metrics(task)
        return plan