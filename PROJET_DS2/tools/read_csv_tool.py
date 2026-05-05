import pandas as pd
from tools.schemas import ReadCSVInput, ToolOutputBase, validate_tool_input
import re

def read_csv_file(input_data: dict):
    # Schema validation
    if not validate_tool_input('read_csv', input_data):
        return ToolOutputBase(success=False, error="Schema validation failed")
    
    try:
        input_model = ReadCSVInput(**input_data)
        df = pd.read_csv(input_model.file_path)
        data_dict = df.to_dict('records')  # Serializable
        return ToolOutputBase(success=True, data={"rows": data_dict, "shape": df.shape})
    except Exception as e:
        return ToolOutputBase(success=False, error=str(e))
