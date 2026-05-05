TOOL_TO_OBJ_MAP = {
    'read_csv': 'data_load',
    'compute_kpis': 'kpi_compute', 
    'call_api': 'api_fetch',
    'weather_api': 'api_fetch',
    'report': 'report'
}

OBJ_TO_TOOL_MAP = {v: k for k, v in TOOL_TO_OBJ_MAP.items()}

# Existing imports remain importable
from .read_csv_tool import read_csv_file
from .compute_kpis import compute_kpis
from .report import build_report
from .api_tool import fetch_weather_data, fetch_api_data
from .schemas import validate_tool_input, ToolOutputBase

