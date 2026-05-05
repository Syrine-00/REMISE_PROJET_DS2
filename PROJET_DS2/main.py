import asyncio
from orchestrator.run_manager import RunManager
from workflow import scenario1, scenario2

async def main():
    choice = input("Choose scenario (1 or 2, f for failure inject): ")
    failure_prob = 0.3 if 'f' in choice else 0.0

    if '1' in choice:
        task = scenario1.build_task()
    elif '2' in choice:
        task = scenario2.build_task()
    else:
        print("Invalid choice")
        return

    manager = RunManager(failure_inject_prob=failure_prob)
    result = await manager.run(task)

    # ── Résumé lisible ─────────────────────────────────────────────────
    print("\n" + "="*55)
    print(f"  Run ID  : {manager.run_id}")
    approved = any("APPROVED" in e.get("event", "") for e in manager.logs)
    print(f"  Verdict : {'✅ CRITIC APPROVED' if approved else '❌ CRITIC REJECTED'}")
    print("="*55)

    kpis = None
    for key in ("report", "compute_kpis"):
        block = result.get(key)
        if isinstance(block, dict):
            kpis = block.get("kpis") or (block.get("report") or {}).get("kpis")
            if kpis:
                break

    if kpis:
        print("\n📊 KPIs:")
        print(f"  Taux d'occupation moyen : {kpis.get('average_occupancy_rate', 0):.1%}")
        print(f"  Revenu total            : {kpis.get('total_revenue', 0):,.0f} TND")
        top = kpis.get("top_regions", {})
        if top:
            print("  Top régions par revenu  :")
            for region, rev in list(top.items())[:5]:
                print(f"    • {region:<12} {rev:>10,.0f} TND")
    else:
        print("\nRésultat (clés):", list(result.keys()))

    # ── Afficher la figure directement dans le terminal ────────────────
    report_block = result.get("report") or {}
    chart_b64 = report_block.get("chart_b64")
    if chart_b64:
        import base64, os, io
        import matplotlib
        matplotlib.use("TkAgg")          # Backend interactif pour CLI Windows/Linux
        import matplotlib.pyplot as plt
        import matplotlib.image as mpimg

        # Sauvegarder pour les logs / evidence de soutenance
        os.makedirs("logs", exist_ok=True)
        chart_path = f"logs/{manager.run_id}_chart.png"
        img_bytes = base64.b64decode(chart_b64)
        with open(chart_path, "wb") as f:
            f.write(img_bytes)

        # Afficher directement
        img = mpimg.imread(io.BytesIO(img_bytes))
        plt.figure(figsize=(8, 5))
        plt.imshow(img)
        plt.axis("off")
        plt.tight_layout()
        print(f"\n📈 Chart sauvegardé : {chart_path}")
        plt.show()  # Fenêtre interactive — se ferme normalement

    print()

if __name__ == "__main__":
    asyncio.run(main())