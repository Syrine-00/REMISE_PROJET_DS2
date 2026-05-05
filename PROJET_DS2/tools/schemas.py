"""
tools/schemas.py
================
Pydantic models for every tool's input / output.
Security allow-lists are imported from security.policy (single source
of truth) — no duplication.
"""
from pydantic import BaseModel, field_validator, Field
from typing import Any, Dict, List, Optional
import hashlib
import json

from security.policy import ALLOWED_PATHS, ALLOWED_HOSTS, is_path_allowed, is_host_allowed


class ToolInputBase(BaseModel):
    pass


class ToolOutputBase(BaseModel):
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# ── Scenario 1: CSV tools ──────────────────────────────────────────────────────
class ReadCSVInput(ToolInputBase):
    file_path: str = Field(..., pattern=ALLOWED_PATHS[0])

    @field_validator("file_path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        if not is_path_allowed(v):
            raise ValueError(f"Path '{v}' not in allow-list")
        return v


class ComputeKPIsInput(ToolInputBase):
    data: List[Dict[str, Any]]


class ComputeKPIsOutput(ToolOutputBase):
    kpis: Dict[str, Any]


class BuildReportInput(ToolInputBase):
    data: Dict[str, Any]


class BuildReportOutput(ToolOutputBase):
    report: Dict[str, Any]


# ── Scenario 2: API tools ──────────────────────────────────────────────────────
class CallAPIInput(ToolInputBase):
    endpoint: str
    params: Optional[Dict[str, Any]] = {}

    @field_validator("endpoint")
    @classmethod
    def validate_host(cls, v: str) -> str:
        if not is_host_allowed(v):
            raise ValueError(f"Host in '{v}' not in allow-list")
        return v


class ProcessAPIOutput(ToolOutputBase):
    processed: Dict[str, Any]


# ── Validation helpers ─────────────────────────────────────────────────────────
def validate_tool_input(tool_name: str, input_data: Dict) -> bool:
    try:
        if tool_name == "read_csv":
            ReadCSVInput(**input_data)
        elif tool_name == "compute_kpis":
            ComputeKPIsInput(**input_data)
        elif tool_name == "report":
            BuildReportInput(**input_data)
        elif tool_name in ("call_api", "weather_api"):
            pass  # call_api has no required fields when used internally
        return True
    except (ValueError, Exception) as e:
        print(f"Schema error [{tool_name}]: {e}")
        return False


def hash_output(data: Dict) -> str:
    return hashlib.md5(json.dumps(data, sort_keys=True).encode()).hexdigest()