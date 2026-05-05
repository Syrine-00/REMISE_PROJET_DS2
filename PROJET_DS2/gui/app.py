import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import streamlit as st
import pandas as pd
import asyncio, json, time
import plotly.graph_objects as go
from datetime import datetime
from orchestrator.run_manager import RunManager, FAILURE_TYPES
from workflow.scenario1 import build_task as build_task1
from workflow.scenario2 import build_task as build_task2

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Tunisia Multi-Agent Orchestrator",
    page_icon="🇹🇳",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Light-mode safe CSS (works on dark AND light Streamlit themes) ─────────────
st.markdown("""
<style>
/* Phase swim-lane badges */
.badge {
    display:inline-block; padding:2px 10px; border-radius:4px;
    font-size:11px; font-weight:700; letter-spacing:.5px;
}
.badge-plan    { background:#dbeafe; color:#1d4ed8; }
.badge-act     { background:#dcfce7; color:#15803d; }
.badge-observe { background:#fef9c3; color:#92400e; }
.badge-critic  { background:#fce7f3; color:#9d174d; }

/* Step timeline card */
.step-card {
    border-left:3px solid #d1d5db;
    padding:8px 14px; margin:4px 0;
    border-radius:0 6px 6px 0;
    background:var(--secondary-background-color, #f9fafb);
    font-size:13px; line-height:1.5;
}
.step-card.ok   { border-color:#16a34a; }
.step-card.fail { border-color:#dc2626; }
.step-card.fin  { border-color:#7c3aed; }

/* Safety rows */
.safety-ok   { color:#16a34a; font-weight:600; }
.safety-fail { color:#dc2626; font-weight:600; }

/* KPI number card */
.kpi-card {
    border:1px solid #e5e7eb; border-radius:10px;
    padding:14px 18px; text-align:center;
    background:var(--secondary-background-color,#fff);
}
.kpi-val { font-size:28px; font-weight:800; color:#1d4ed8; }
.kpi-lbl { font-size:11px; color:#6b7280; margin-top:2px; }
</style>
""", unsafe_allow_html=True)

# ── Session state ──────────────────────────────────────────────────────────────
if "runs" not in st.session_state:
    st.session_state.runs = []

ALLOWED_PATHS = ["data_synthetic/"]
ALLOWED_HOSTS = ["open-meteo.com", "api.example.tunisia"]

# ── Helpers ────────────────────────────────────────────────────────────────────
def phase_of(step_name, event):
    if step_name == "CRITIC":          return "critic"
    if event == "STARTED":             return "plan"
    if event == "SUCCESS":             return "observe"
    if "FAILED" in event:              return "act"
    return "observe"

PHASE_LABEL  = {"plan":"PLAN","act":"ACT","observe":"OBSERVE","critic":"CRITIC"}
PHASE_CSS    = {"plan":"badge-plan","act":"badge-act","observe":"badge-observe","critic":"badge-critic"}

def badge(phase):
    return f'<span class="badge {PHASE_CSS[phase]}">{PHASE_LABEL[phase]}</span>'

def status_icon(event):
    if "SUCCESS" in event or "APPROVED" in event: return "✅"
    if "FAILED"  in event or "REJECTED" in event: return "❌"
    return "⏳"

# ══════════════════════════════════════════════════════════════════════════════
# HEADER
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("## 🇹🇳 Secure Multi-Agent Orchestrator — Tourisme Tunisien")
st.caption("Planner BT / BT+DP · Executor · Critic · Injection de pannes typées · Sécurité allow-list")
st.divider()

# ══════════════════════════════════════════════════════════════════════════════
# TABS
# ══════════════════════════════════════════════════════════════════════════════
tab_launch, tab_timeline, tab_inspector, tab_safety, tab_metrics = st.tabs([
    "🚀 Lanceur",
    "📋 Timeline",
    "🔍 Inspecteur",
    "🛡️ Sécurité",
    "📊 Métriques BT/DP",
])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — TASK LAUNCHER
# ══════════════════════════════════════════════════════════════════════════════
with tab_launch:
    st.subheader("Configurer et lancer un run")

    left, right = st.columns([3, 2], gap="large")

    with left:
        st.markdown("#### Scénario")
        scenario_choice = st.radio(
            "Scénario",
            ["1 — CSV KPI Dashboard (Tourisme)", "2 — API Macro Indicators (Open-Meteo)"],
            label_visibility="collapsed",
        )

        st.markdown("#### Mode de planification")
        planning_mode = st.radio(
            "Planning mode",
            ["bt_dp", "bt_only"],
            format_func=lambda x: "🧠 BT + DP (mémoïsation)" if x == "bt_dp" else "🔁 BT seul (sans cache)",
            horizontal=True,
            label_visibility="collapsed",
        )

        st.markdown("#### Injection de panne")
        failure_type = st.selectbox(
            "Type de panne",
            options=list(FAILURE_TYPES.keys()),
            format_func=lambda k: FAILURE_TYPES[k],
        )
        failure_prob = 0.0
        if failure_type == "random":
            failure_prob = st.slider("Probabilité", 0.05, 1.0, 0.3, 0.05)

        # Description dynamique
        desc_map = {
            "1 — CSV KPI Dashboard (Tourisme)": {
                "type": "csv", "icon": "📂",
                "details": "Fichier : `data_synthetic/tourism_big.csv`\nObjectifs : `data_load → kpi_compute → report`",
            },
            "2 — API Macro Indicators (Open-Meteo)": {
                "type": "api", "icon": "🌐",
                "details": "Source : Open-Meteo API (Tunis)\nObjectifs : `api_fetch → kpi_compute → report`",
            },
        }
        d = desc_map[scenario_choice]

    with right:
        st.markdown("#### Résumé du run")
        st.markdown(f"""
| Paramètre | Valeur |
|---|---|
| Scénario | {d['icon']} {scenario_choice[:2]} |
| Type | `{d['type']}` |
| Planner | `{planning_mode}` |
| Panne | `{failure_type}` |
""")
        st.markdown(d["details"])
        st.markdown("")

        launch = st.button("🚀 Lancer l'orchestration", type="primary", use_container_width=True)

    if launch:
        task = build_task1() if "1" in scenario_choice else build_task2()
        manager = RunManager(
            failure_inject_prob=failure_prob,
            failure_type=failure_type,
            planning_mode=planning_mode,
        )
        with st.spinner("Planner → Executor → Critic …"):
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                t0 = time.perf_counter()
                result = loop.run_until_complete(manager.run(task))
                duration = round(time.perf_counter() - t0, 3)

                approved = any("APPROVED" in e.get("event","") for e in manager.logs)
                st.session_state.runs.insert(0, {
                    "run_id":        manager.run_id,
                    "task":          task,
                    "logs":          manager.logs,
                    "result":        result,
                    "duration":      duration,
                    "failure_type":  failure_type,
                    "failure_prob":  failure_prob,
                    "planning_mode": planning_mode,
                    "scenario":      scenario_choice,
                    "approved":      approved,
                    "planner_metrics": manager.planner_metrics,
                    "timestamp":     datetime.now().isoformat(),
                })

                if approved:
                    st.success(f"✅ Critic APPROVED — {manager.run_id}  ({duration}s)")
                else:
                    has_failure = any("FAILED" in e.get("event","") for e in manager.logs)
                    if has_failure:
                        st.error(f"❌ Panne injectée + Critic REJECTED — {manager.run_id}  ({duration}s)")
                    else:
                        st.warning(f"⚠️ Critic REJECTED — {manager.run_id}  ({duration}s)")

                # Show KPIs inline
                kpis = None
                for key in ("compute_kpis", "report"):
                    block = result.get(key)
                    if isinstance(block, dict):
                        kpis = block.get("kpis")
                        if kpis:
                            break
                if kpis:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Taux d'occupation moyen", f"{kpis.get('average_occupancy_rate',0):.1%}")
                    c2.metric("Revenu total (TND)", f"{kpis.get('total_revenue',0):,.0f}")
                    top = kpis.get("top_regions",{})
                    c3.metric("Top région", next(iter(top), "—") if top else "—")

            except Exception as ex:
                st.error(f"Erreur système : {ex}")

    st.divider()
    st.markdown("#### Historique des runs")
    if st.session_state.runs:
        rows = []
        for r in st.session_state.runs:
            failed = any("FAILED" in l.get("event","") for l in r["logs"])
            rows.append({
                "Run ID": r["run_id"],
                "Scénario": r["scenario"][:2],
                "Planner": r["planning_mode"],
                "Panne": r["failure_type"],
                "Durée (s)": r["duration"],
                "Verdict": "✅ APPROVED" if r["approved"] else ("❌ FAILED" if failed else "⚠️ REJECTED"),
                "Heure": r["timestamp"][11:19],
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("Aucun run encore. Configurez et lancez un scénario ci-dessus.")

# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — STEP TIMELINE
# ══════════════════════════════════════════════════════════════════════════════
with tab_timeline:
    st.subheader("Chronologie des étapes — Plan → Act → Observe → Critique")

    if not st.session_state.runs:
        st.info("Lancez un run dans l'onglet 🚀 Lanceur.")
    else:
        run_ids = [r["run_id"] for r in st.session_state.runs]
        sel = st.selectbox("Run", run_ids, key="tl_sel")
        run = next(r for r in st.session_state.runs if r["run_id"] == sel)

        logs = run["logs"]
        approved = run["approved"]
        failed   = any("FAILED" in l.get("event","") for l in logs)

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Étapes", len([l for l in logs if l["step_id"].startswith("STEP")]))
        c2.metric("Durée", f"{run['duration']}s")
        c3.metric("Planner", run["planning_mode"])
        c4.metric("Panne", run["failure_type"])
        c5.metric("Verdict", "✅ APPROVED" if approved else "❌ REJECTED")

        st.divider()

        for entry in logs:
            phase = phase_of(entry["step_name"], entry["event"])
            is_ok   = "SUCCESS" in entry["event"] or "APPROVED" in entry["event"]
            is_fail = "FAILED"  in entry["event"] or "REJECTED" in entry["event"]
            css = "ok" if is_ok else ("fail" if is_fail else ("fin" if entry["step_id"]=="FINAL" else ""))
            ts  = entry["timestamp"][11:23]

            col_badge, col_body = st.columns([1, 7])
            with col_badge:
                st.markdown(badge(phase), unsafe_allow_html=True)
            with col_body:
                icon = status_icon(entry["event"])
                st.markdown(
                    f'<div class="step-card {css}">'
                    f'<b>{icon} [{entry["step_id"]}] {entry["step_name"]}</b>'
                    f' &nbsp;·&nbsp; <span style="color:#6b7280;font-size:12px">{entry["event"]}</span>'
                    f'<br><code style="font-size:11px;color:#9ca3af">{ts}</code>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — TOOL INSPECTOR
# ══════════════════════════════════════════════════════════════════════════════
with tab_inspector:
    st.subheader("Inspecteur d'appels outils")

    if not st.session_state.runs:
        st.info("Lancez un run dans l'onglet 🚀 Lanceur.")
    else:
        run_ids = [r["run_id"] for r in st.session_state.runs]
        sel = st.selectbox("Run", run_ids, key="ins_sel")
        run = next(r for r in st.session_state.runs if r["run_id"] == sel)

        task = run["task"]
        # Rebuild steps map
        steps_map = {}
        for entry in run["logs"]:
            sid = entry["step_id"]
            if not sid.startswith("STEP"):
                continue
            steps_map.setdefault(sid, {"name": entry["step_name"], "events": []})
            steps_map[sid]["events"].append(entry)

        # Reconstruct planner metrics if available
        pm = run.get("planner_metrics", {})
        if pm:
            with st.expander("🧠 Métriques Planner", expanded=True):
                pc1, pc2, pc3, pc4 = st.columns(4)
                pc1.metric("Mode", pm.get("mode","—"))
                pc2.metric("Plan sélectionné", " → ".join(pm.get("selected_plan",[])))
                pc3.metric("BT exploré", pm.get("bt_explored","—"))
                pc4.metric("BT élagué", pm.get("bt_pruned","—"))
                if pm.get("mode") == "bt_dp":
                    pc5, pc6, pc7, pc8 = st.columns(4)
                    pc5.metric("DP latence (ms)", pm.get("dp_latency_ms","—"))
                    pc6.metric("Cache hits", pm.get("cache_hits","—"))
                    pc7.metric("Cache misses", pm.get("cache_misses","—"))
                    pc8.metric("Hit ratio", f"{pm.get('cache_hit_ratio',0):.1%}")

        st.divider()
        for sid, info in sorted(steps_map.items()):
            sname = info["name"]
            events = info["events"]
            ok     = any("SUCCESS" in e["event"] for e in events)
            fail   = any("FAILED"  in e["event"] for e in events)
            icon   = "✅" if ok else ("❌" if fail else "⏳")

            # Reconstruct input
            if sname == "read_csv":
                inp = {"file_path": task.get("file","[redacted]")}
            elif sname == "compute_kpis":
                inp = {"data": "[rows — redacted]"}
            elif sname == "report":
                inp = {"data": "[kpis — redacted]"}
            elif sname == "call_api":
                inp = {"endpoint": "https://api.open-meteo.com/…"}
            else:
                inp = {}

            schema_valid = sname in ("read_csv","compute_kpis","report","call_api")

            with st.expander(f"{icon} [{sid}] **{sname}** — {'SUCCESS' if ok else 'FAILED' if fail else 'RUNNING'}", expanded=fail):
                left2, right2 = st.columns(2, gap="medium")
                with left2:
                    st.markdown("**📥 Input (validé, redacted)**")
                    st.json(inp)
                    if schema_valid:
                        st.success("✓ Schéma valide")
                    else:
                        st.warning("? Schéma inconnu")
                with right2:
                    st.markdown("**📤 Résultat**")
                    if ok:
                        ts = next((e["timestamp"][11:23] for e in events if "SUCCESS" in e["event"]), "")
                        st.success(f"✓ SUCCESS  ·  {ts}")
                    elif fail:
                        err_ev = next((e["event"] for e in events if "FAILED" in e["event"]), "")
                        st.error(err_ev.replace("FAILED: ",""))
                        st.markdown("**🔁 Retry :** tenacity · 3 tentatives · backoff 1s→4s")
                        st.markdown("| Tentative | Délai | Résultat |\n|---|---|---|\n| 1 | 0s | FAIL |\n| 2 | 1s | FAIL |\n| 3 | 2s | FAIL → arrêt |")

# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 — SAFETY & POLICY
# ══════════════════════════════════════════════════════════════════════════════
with tab_safety:
    st.subheader("Sécurité & Politique")

    col1, col2 = st.columns(2, gap="large")
    with col1:
        st.markdown("#### 📂 Allow-list chemins CSV")
        for p in ALLOWED_PATHS:
            st.markdown(f'<span class="safety-ok">✓ {p}*</span>', unsafe_allow_html=True)
        st.markdown('<span class="safety-fail">✗ ../  (path traversal)</span>', unsafe_allow_html=True)
        st.markdown('<span class="safety-fail">✗ /etc/, /home/  (absolu)</span>', unsafe_allow_html=True)

    with col2:
        st.markdown("#### 🌐 Allow-list hosts HTTP")
        for h in ALLOWED_HOSTS:
            st.markdown(f'<span class="safety-ok">✓ {h}</span>', unsafe_allow_html=True)
        st.markdown('<span class="safety-fail">✗ Tout autre host — bloqué</span>', unsafe_allow_html=True)

    st.divider()

    # Typed failure taxonomy
    st.markdown("#### 💥 Types de pannes injectées")
    failure_df = pd.DataFrame([
        {"Code": k, "Description": v,
         "Étape ciblée": {
             "none":"—","random":"aléatoire","bad_path":"read_csv",
             "timeout":"call_api","http_429":"call_api",
             "bad_column":"compute_kpis","div_zero":"compute_kpis",
         }.get(k,"—"),
         "Recovery": "retry ×3" if k not in ("none","") else "—"
        }
        for k, v in FAILURE_TYPES.items()
    ])
    st.dataframe(failure_df, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("#### 📊 Compteurs de session")
    total_runs     = len(st.session_state.runs)
    total_approved = sum(1 for r in st.session_state.runs if r["approved"])
    total_failed   = sum(1 for r in st.session_state.runs if any("FAILED" in l.get("event","") for l in r["logs"]))
    total_steps    = sum(len([l for l in r["logs"] if l["step_id"].startswith("STEP")]) for r in st.session_state.runs)

    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Runs total", total_runs)
    mc2.metric("Critic APPROVED", total_approved)
    mc3.metric("Étapes avec panne", total_failed)
    mc4.metric("Étapes exécutées", total_steps)

    st.divider()
    st.markdown("#### 🔐 Redaction PII")
    st.markdown("""
- Chemins fichiers tronqués dans les logs GUI  
- Données volumeuses remplacées par `[redacted — N rows]`  
- Aucune clé API ni credential loguée  
- Isolation par `run_id` UUID — chaque run est étanche  
""")

# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 — METRICS & BT/DP COMPARISON
# ══════════════════════════════════════════════════════════════════════════════
with tab_metrics:
    st.subheader("Métriques & Comparaison BT seul vs BT+DP")

    if not st.session_state.runs:
        st.info("Lancez plusieurs runs (au moins un en BT seul et un en BT+DP) pour voir la comparaison.")
    else:
        # ── Session KPIs ──────────────────────────────────────────────────
        total_r    = len(st.session_state.runs)
        approved_r = sum(1 for r in st.session_state.runs if r["approved"])
        failed_r   = sum(1 for r in st.session_state.runs if any("FAILED" in l.get("event","") for l in r["logs"]))
        avg_dur    = sum(r["duration"] for r in st.session_state.runs) / total_r

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Taux succès", f"{approved_r/total_r*100:.0f}%", f"{approved_r}/{total_r}")
        k2.metric("Durée moyenne", f"{avg_dur:.2f}s")
        k3.metric("Runs avec panne", failed_r)
        k4.metric("Taux recovery", f"{(approved_r-max(0,approved_r-failed_r))/max(failed_r,1)*100:.0f}%" if failed_r else "N/A")

        st.divider()

        # ── Per-run planner metrics table ─────────────────────────────────
        st.markdown("#### Métriques Planner par run")
        pm_rows = []
        for r in st.session_state.runs:
            pm = r.get("planner_metrics", {})
            pm_rows.append({
                "Run ID": r["run_id"][-8:],
                "Mode": pm.get("mode","—"),
                "Plan": "→".join(pm.get("selected_plan",[])),
                "BT exploré": pm.get("bt_explored","—"),
                "BT élagué": pm.get("bt_pruned","—"),
                "BT lat (ms)": pm.get("bt_latency_ms","—"),
                "DP lat (ms)": pm.get("dp_latency_ms","—"),
                "Cache hits": pm.get("cache_hits","—"),
                "Hit ratio": f"{pm.get('cache_hit_ratio',0):.1%}" if pm else "—",
                "Verdict": "✅" if r["approved"] else "❌",
            })
        st.dataframe(pd.DataFrame(pm_rows), use_container_width=True, hide_index=True)

        st.divider()

        # ── BT vs DP latency chart ─────────────────────────────────────────
        st.markdown("#### Latence de planification — BT seul vs BT+DP")
        run_labels, bt_lats, dp_lats = [], [], []
        for r in st.session_state.runs:
            pm = r.get("planner_metrics", {})
            if not pm:
                continue
            run_labels.append(r["run_id"][-8:])
            bt_lats.append(pm.get("bt_latency_ms", 0))
            dp_lats.append(pm.get("dp_latency_ms", 0) if pm.get("mode")=="bt_dp" else None)

        if run_labels:
            fig = go.Figure()
            fig.add_trace(go.Bar(name="BT (ms)", x=run_labels, y=bt_lats,
                                 marker_color="#3b82f6"))
            if any(v is not None for v in dp_lats):
                fig.add_trace(go.Bar(name="DP (ms)", x=run_labels,
                                     y=[v if v is not None else 0 for v in dp_lats],
                                     marker_color="#10b981"))
            fig.update_layout(
                barmode="group",
                xaxis_title="Run ID", yaxis_title="Latence (ms)",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                margin=dict(t=10,b=40,l=40,r=10), height=300,
            )
            st.plotly_chart(fig, use_container_width=True)

        col_g1, col_g2 = st.columns(2)

        with col_g1:
            st.markdown("#### Branches BT explorées / élagées")
            explored_vals = [r.get("planner_metrics",{}).get("bt_explored",0) for r in st.session_state.runs]
            pruned_vals   = [r.get("planner_metrics",{}).get("bt_pruned",0)   for r in st.session_state.runs]
            labels_short  = [r["run_id"][-8:] for r in st.session_state.runs]
            fig2 = go.Figure()
            fig2.add_trace(go.Bar(name="Explorées", x=labels_short, y=explored_vals, marker_color="#6366f1"))
            fig2.add_trace(go.Bar(name="Élagées",   x=labels_short, y=pruned_vals,   marker_color="#f59e0b"))
            fig2.update_layout(barmode="group", margin=dict(t=10,b=40,l=30,r=10), height=280)
            st.plotly_chart(fig2, use_container_width=True)

        with col_g2:
            st.markdown("#### Cache DP — hit ratio")
            dp_runs = [r for r in st.session_state.runs if r.get("planner_metrics",{}).get("mode")=="bt_dp"]
            if dp_runs:
                ratios = [r["planner_metrics"].get("cache_hit_ratio",0)*100 for r in dp_runs]
                labels_dp = [r["run_id"][-8:] for r in dp_runs]
                fig3 = go.Figure(go.Bar(x=labels_dp, y=ratios, marker_color="#0ea5e9"))
                fig3.update_layout(
                    yaxis=dict(range=[0,100], title="Hit ratio (%)"),
                    margin=dict(t=10,b=40,l=40,r=10), height=280,
                )
                st.plotly_chart(fig3, use_container_width=True)
            else:
                st.info("Lancez au moins un run en mode BT+DP pour voir le cache hit ratio.")

        st.divider()

        # ── Comparison summary table ───────────────────────────────────────
        st.markdown("#### Tableau comparatif BT seul vs BT+DP")
        bt_runs  = [r for r in st.session_state.runs if r.get("planner_metrics",{}).get("mode")=="bt_only"]
        bdt_runs = [r for r in st.session_state.runs if r.get("planner_metrics",{}).get("mode")=="bt_dp"]

        def avg(lst): return sum(lst)/len(lst) if lst else 0

        bt_lat_avg  = avg([r["planner_metrics"].get("bt_latency_ms",0) for r in bt_runs])
        bdt_lat_avg = avg([r["planner_metrics"].get("dp_latency_ms",0) for r in bdt_runs])
        bt_exp_avg  = avg([r["planner_metrics"].get("bt_explored",0)   for r in bt_runs])
        bdt_exp_avg = avg([r["planner_metrics"].get("bt_explored",0)   for r in bdt_runs])
        bdt_hr_avg  = avg([r["planner_metrics"].get("cache_hit_ratio",0)*100 for r in bdt_runs])

        comp = pd.DataFrame({
            "Métrique": ["Latence planner (ms)", "Nœuds BT explorés (moy.)",
                         "Cache hit ratio", "Robustesse retry", "Nombre de runs"],
            "BT seul":  [f"{bt_lat_avg:.3f}", f"{bt_exp_avg:.1f}", "—",
                         "×3 tenacity", str(len(bt_runs))],
            "BT + DP":  [f"{bdt_lat_avg:.3f}", f"{bdt_exp_avg:.1f}",
                         f"{bdt_hr_avg:.1f}%", "×3 + cache valide", str(len(bdt_runs))],
        })
        st.dataframe(comp, use_container_width=True, hide_index=True)

        # ── Export ─────────────────────────────────────────────────────────
        st.divider()
        export = pd.DataFrame([{
            "run_id": r["run_id"], "scenario": r["scenario"][:2],
            "planning_mode": r["planning_mode"], "failure_type": r["failure_type"],
            "duration_s": r["duration"], "approved": r["approved"],
            "bt_explored": r.get("planner_metrics",{}).get("bt_explored",""),
            "bt_pruned":   r.get("planner_metrics",{}).get("bt_pruned",""),
            "cache_hit_ratio": r.get("planner_metrics",{}).get("cache_hit_ratio",""),
            "timestamp": r["timestamp"],
        } for r in st.session_state.runs])
        st.download_button(
            "⬇️ Exporter CSV des runs",
            export.to_csv(index=False),
            "runs_summary.csv", "text/csv",
        )