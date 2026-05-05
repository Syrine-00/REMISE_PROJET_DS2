from tools.read_csv_tool import read_csv_file
from tools.compute_kpis import compute_kpis
from tools.report import build_report
from tools.api_tool import fetch_weather_data, fetch_api_data
from tools.schemas import validate_tool_input


class Executor:
    def execute(self, step, input_data):
        """
        Stateless execution with validation.
        input_data: dict for tool input
        """
        if not validate_tool_input(step, input_data):
            return {'error': 'Invalid tool input schema'}
        
        if step == 'read_csv':
            return read_csv_file(input_data)
        elif step == 'compute_kpis':
            return compute_kpis(input_data)
        elif step == 'call_api':
            return fetch_api_data()
        elif step == 'weather_api':
            return fetch_weather_data(input_data)
        elif step == 'report':
            return build_report(input_data)
        else:
            return {'error': 'Unknown step'}

