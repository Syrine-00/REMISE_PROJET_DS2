import matplotlib
matplotlib.use('Agg')  # DOIT être avant tout autre import matplotlib
import matplotlib.pyplot as plt
import io
import base64

def plot_revenue_by_region(data: dict) -> str:
    """Génère un bar chart et retourne une image PNG en base64 (sans plt.show())."""
    top_regions = data.get("top_regions") or data.get("kpis", {}).get("top_regions", {})
    if not top_regions:
        return None

    regions  = list(top_regions.keys())
    revenues = list(top_regions.values())

    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(regions, revenues, color="#1D9E75", edgecolor="#0F6E56", linewidth=0.8)
    ax.set_title("Revenue par région — Tourisme Tunisien", fontsize=13, pad=10)
    ax.set_xlabel("Région")
    ax.set_ylabel("Revenu (TND)")
    ax.bar_label(bars, fmt="%,.0f", padding=3, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120)
    plt.close(fig)  # Libérer la mémoire — jamais plt.show()
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")