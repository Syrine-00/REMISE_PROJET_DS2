import pandas as pd
from tools.schemas import ComputeKPIsInput, ToolOutputBase

def compute_kpis(input_data: dict):
    try:
        input_model = ComputeKPIsInput(**input_data)
        df = pd.DataFrame(input_model.data)
        
        kpis = {}

        kpis["average_occupancy_rate"] = df["occupancy_rate"].mean()
        kpis["total_revenue"] = df["revenue"].sum()

        revenue_by_region = df.groupby("region")["revenue"].sum()

        kpis["top_regions"] = revenue_by_region.sort_values(
            ascending=False
        ).to_dict()

        return ToolOutputBase(success=True, data={"kpis": kpis})
    except Exception as e:
        return ToolOutputBase(success=False, error=str(e))
