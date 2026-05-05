from tools.visualisation import plot_revenue_by_region
from tools.schemas import BuildReportInput, ToolOutputBase

def build_report(input_data: dict):
    try:
        input_model = BuildReportInput(**input_data)
        data = input_model.data

        # Chercher top_regions dans data ou data["kpis"]
        kpis = data.get("kpis") or data
        chart_b64 = plot_revenue_by_region(kpis)

        return ToolOutputBase(success=True, data={
            "report":    data,
            "kpis":      kpis,          # Remonté pour le Critic
            "chart_b64": chart_b64,     # PNG base64 pour GUI et main.py
        })
    except Exception as e:
        return ToolOutputBase(success=False, error=str(e))