import time
import json
import re
import urllib.request
import urllib.error
from datetime import datetime

# ============================================================
# SCENARIO 2 — Corrélation Météo / Taux d'Occupation par Région
# Source : Open-Meteo Historical Weather API (allow-listed)
# Objectif business : identifier les régions tunisiennes où la
# température estivale explique le taux d'occupation hôtelier.
# ============================================================

# ------------------- SECURITY: ALLOW-LIST -------------------
ALLOWED_HOSTS = [
    "archive-api.open-meteo.com",
    "api.open-meteo.com",
    "api.worldbank.org",
]

# ------------------- COORDONNÉES DES RÉGIONS ----------------
# Correspondance région (depuis tourism.csv) → lat/lon Tunisie
REGION_COORDINATES = {
    "Djerba":   (33.87, 10.85),
    "Sousse":   (35.83, 10.64),
    "Hammamet": (36.40, 10.61),
    "Tunis":    (36.82, 10.18),
    "Zarzis":   (33.50, 11.11),
    "Douz":     (33.46, 9.02),
    "Nabeul":   (36.45, 10.73),
    "Mehdia":   (35.50, 10.89),
}

# Taux d'occupation connus depuis le Scenario 1 (tourism.csv)
# Utilisés pour le croisement final
KNOWN_OCCUPANCY = {
    "Djerba":   92.5,
    "Sousse":   85.0,
    "Hammamet": 60.0,
    "Tunis":    62.5,
    "Zarzis":   30.0,
    "Douz":     40.0,
    "Nabeul":   55.0,
    "Mehdia":   80.0,
}

# Période d'analyse : juillet (haute saison touristique Tunisie)
SEASON_START = "2024-07-01"
SEASON_END   = "2024-07-31"


# ============================================================
# TASK CONTRACT (aligné avec le Planner du projet)
# ============================================================

def build_task(failure_mode: str = "none") -> dict:
    """
    Retourne le contrat de tâche pour le Scenario 2.
    Utilisé par le Planner pour sélectionner les objectifs et le budget.

    failure_mode :
      "none"        → exécution normale
      "bad_host"    → hôte hors allow-list (sécurité bloquée)
      "timeout"     → hôte inexistant → timeout réseau
      "missing_region" → région inconnue injectée dans les données
    """
    return {
        "name": "Tunisia Tourism — Corrélation Météo / Occupation par Région",
        "type": "api",
        "scenario": 2,
        "failure_mode": failure_mode,
        "objectives": ["api_fetch", "kpi_compute", "report"],
        "budget": 10,
        "api_source": "Open-Meteo Historical Weather API",
        "allowed_hosts": ALLOWED_HOSTS,
        "season": {"start": SEASON_START, "end": SEASON_END},
        "regions": list(REGION_COORDINATES.keys()),
        "expected": {
            "data": {
                "top_regions": dict,           # {region: occupancy_%}
                "average_occupancy_rate": float,
                "weather_correlation": list,   # [{region, temp_avg, occupancy}]
                "insight": str,
            }
        },
        "constraints": {
            "max_retries_per_call": 3,
            "timeout_seconds": 8,
            "max_regions": len(REGION_COORDINATES),
        },
        "validation_rule": "weather_correlation non vide ET average_occupancy_rate entre 0 et 100",
    }


# ============================================================
# UTILITAIRES
# ============================================================

def redact(text: str) -> str:
    """Masque les URLs complètes et clés dans les logs."""
    result = str(text)
    result = re.sub(r"https?://([^/\s]+)([^\s]*)", r"https://\1/[REDACTED]", result)
    result = re.sub(r"(apikey|token|key)=[^&\s]+", r"\1=[REDACTED]", result, flags=re.IGNORECASE)
    return result


def _build_openmeteo_url(lat: float, lon: float, start: str, end: str) -> str:
    return (
        f"https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={lat}&longitude={lon}"
        f"&start_date={start}&end_date={end}"
        f"&daily=temperature_2m_mean"
        f"&timezone=Africa%2FTunis"
    )


# ============================================================
# HTTP : FETCH AVEC RETRY + BACKOFF
# ============================================================

def fetch_with_retry(url: str, max_retries: int = 3, timeout: int = 8) -> dict | None:
    """
    GET HTTP avec :
    - vérification allow-list
    - retry borné + backoff exponentiel (2^attempt secondes)
    - gestion HTTP 429, 404, timeout réseau
    """
    from urllib.parse import urlparse
    host = urlparse(url).netloc
    if host not in ALLOWED_HOSTS:
        print(f"[SECURITY] ❌ Hôte bloqué : '{host}'")
        print(f"[SECURITY] Hôtes autorisés : {ALLOWED_HOSTS}")
        return None

    print(f"[HTTP] → {redact(url)}")

    for attempt in range(1, max_retries + 1):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Tunisia-Orchestrator/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    print(f"[HTTP] ✅ OK (tentative {attempt}/{max_retries})")
                    return data

        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 2 ** attempt
                print(f"[HTTP] ⏳ 429 — attente {wait}s (tentative {attempt}/{max_retries})")
                time.sleep(wait)
            elif e.code == 404:
                print(f"[HTTP] ❌ 404 — ressource introuvable")
                return None
            else:
                print(f"[HTTP] ❌ HTTP {e.code} (tentative {attempt}/{max_retries})")
                if attempt < max_retries:
                    time.sleep(2 ** attempt)

        except urllib.error.URLError as e:
            print(f"[HTTP] ❌ Réseau : {e.reason} (tentative {attempt}/{max_retries})")
            if attempt < max_retries:
                time.sleep(2 ** attempt)

        except Exception as e:
            print(f"[HTTP] ❌ Inattendu : {e} (tentative {attempt}/{max_retries})")
            if attempt < max_retries:
                time.sleep(1)

    print(f"[HTTP] ❌ Échec après {max_retries} tentatives")
    return None


# ============================================================
# VALIDATION SCHÉMA Open-Meteo
# ============================================================

def validate_openmeteo_response(data: dict, region: str) -> bool:
    """Vérifie que la réponse Open-Meteo contient les champs daily attendus."""
    if not isinstance(data, dict):
        print(f"[Validation] ❌ {region} — réponse non-dict")
        return False
    if "daily" not in data:
        print(f"[Validation] ❌ {region} — champ 'daily' manquant")
        return False
    if "temperature_2m_mean" not in data["daily"]:
        print(f"[Validation] ❌ {region} — 'temperature_2m_mean' absent")
        return False
    temps = data["daily"]["temperature_2m_mean"]
    if not temps or all(t is None for t in temps):
        print(f"[Validation] ❌ {region} — températures vides")
        return False
    return True


# ============================================================
# TRANSFORMATION : météo → moyenne mensuelle par région
# ============================================================

def compute_region_weather(data: dict, region: str) -> dict | None:
    """Calcule la température moyenne juillet pour une région."""
    temps = [t for t in data["daily"]["temperature_2m_mean"] if t is not None]
    if not temps:
        return None
    avg_temp = round(sum(temps) / len(temps), 1)
    return {
        "region": region,
        "temp_avg_juillet": avg_temp,
        "temp_min": round(min(temps), 1),
        "temp_max": round(max(temps), 1),
        "jours_mesures": len(temps),
    }


# ============================================================
# CROISEMENT : météo + occupation → insight business
# ============================================================

def correlate_weather_occupancy(weather_by_region: list) -> dict:
    """
    Croise température juillet et taux d'occupation connu (Scenario 1).
    Produit :
    - weather_correlation : liste triée par occupation décroissante
    - top_regions : dict {region: occupancy}
    - average_occupancy_rate : float
    - insight : texte d'analyse business
    """
    correlation = []
    for w in weather_by_region:
        region = w["region"]
        occupancy = KNOWN_OCCUPANCY.get(region)
        if occupancy is None:
            continue
        correlation.append({
            "region": region,
            "temp_avg_juillet": w["temp_avg_juillet"],
            "temp_min": w["temp_min"],
            "temp_max": w["temp_max"],
            "occupancy_pct": occupancy,
        })

    # Tri par occupation décroissante
    correlation.sort(key=lambda x: x["occupancy_pct"], reverse=True)

    top_regions = {r["region"]: r["occupancy_pct"] for r in correlation[:3]}
    avg_occ = round(
        sum(r["occupancy_pct"] for r in correlation) / len(correlation), 1
    ) if correlation else 0.0

    # Insight automatique : régions côtières vs désertiques
    coastal   = [r for r in correlation if r["temp_avg_juillet"] <= 34]
    desert    = [r for r in correlation if r["temp_avg_juillet"] > 34]

    coastal_occ = round(sum(r["occupancy_pct"] for r in coastal) / len(coastal), 1) if coastal else 0
    desert_occ  = round(sum(r["occupancy_pct"] for r in desert) / len(desert), 1) if desert else 0

    insight = (
        f"Régions côtières (temp ≤34°C) : occupation moyenne {coastal_occ}%. "
        f"Régions désertiques/intérieures (temp >34°C) : occupation moyenne {desert_occ}%. "
        f"Recommandation : appliquer une tarification dynamique haute saison "
        f"sur {', '.join(list(top_regions.keys())[:2])} (occupation >80%)."
    )

    return {
        "top_regions": top_regions,
        "average_occupancy_rate": avg_occ,
        "weather_correlation": correlation,
        "insight": insight,
    }


# ============================================================
# AGENT SCENARIO 2 — Orchestration complète
# ============================================================

def run_scenario2(failure_mode: str = "none") -> dict | None:
    """
    Planner → Executor (fetch météo par région + validate + transform) → Critic

    failure_mode :
      "none"           → exécution normale (toutes les régions)
      "bad_host"       → URL hors allow-list → bloqué par sécurité
      "timeout"        → hôte inexistant → timeout réseau
      "missing_region" → injecte une région sans coordonnées → gestion gracieuse
    """
    print("\n" + "=" * 60)
    print("🌤️  SCENARIO 2 — MÉTÉO / OCCUPATION PAR RÉGION TUNISIENNE")
    print("=" * 60)

    task = build_task(failure_mode)
    journal = [f"[Planner] Tâche : {task['name']}",
               f"[Planner] Mode : {failure_mode}",
               f"[Planner] Objectifs : {task['objectives']}"]
    start = time.time()

    # --- INJECTION DE PANNE : bad_host ---
    if failure_mode == "bad_host":
        bad_url = "https://private-api.example.com/tunisia/meteo"
        print(f"[Planner] 🧪 Test sécurité — hôte non autorisé")
        result = fetch_with_retry(bad_url, max_retries=1)
        status = "FAIL: Hôte non autorisé bloqué par allow-list" if result is None else "FAIL: Sécurité non respectée"
        journal.append(f"[Critic] {status}")
        _save_journal(journal, status, None, failure_mode, time.time() - start)
        return None

    # --- INJECTION DE PANNE : timeout ---
    if failure_mode == "timeout":
        timeout_url = "https://archive-api.open-meteo.com/v1/archive?latitude=0&longitude=0&start_date=1800-01-01&end_date=1800-01-31&daily=temperature_2m_mean&timezone=UTC"
        print(f"[Planner] 🧪 Test timeout — paramètres invalides")
        result = fetch_with_retry(timeout_url, max_retries=2, timeout=3)
        # Open-Meteo retourne une erreur 400 pour dates invalides
        status = "FAIL: Requête invalide ou timeout" if result is None else "FAIL: Timeout non déclenché"
        journal.append(f"[Critic] {status}")
        _save_journal(journal, status, None, failure_mode, time.time() - start)
        return None

    # --- INJECTION DE PANNE : missing_region ---
    regions_to_fetch = dict(REGION_COORDINATES)
    if failure_mode == "missing_region":
        regions_to_fetch["RegionInconnue"] = (0.0, 0.0)  # coordonnées invalides
        print(f"[Planner] 🧪 Injection région inconnue — gestion gracieuse attendue")
        journal.append("[Planner] Région inconnue injectée pour test de robustesse")

    # --- EXECUTOR : fetch météo pour chaque région ---
    print(f"\n[Executor] 🌍 Récupération météo juillet pour {len(regions_to_fetch)} régions...")
    journal.append(f"[Executor] Début fetch — {len(regions_to_fetch)} régions")

    weather_results = []
    failed_regions = []

    for region, (lat, lon) in regions_to_fetch.items():
        url = _build_openmeteo_url(lat, lon, SEASON_START, SEASON_END)
        print(f"\n[Executor] 📍 {region} ({lat}, {lon})")

        raw = fetch_with_retry(url, max_retries=3, timeout=8)

        if raw is None:
            print(f"[Executor] ⚠️  {region} — fetch échoué, région ignorée")
            failed_regions.append(region)
            journal.append(f"[Executor] ❌ {region} — fetch échoué")
            continue

        if not validate_openmeteo_response(raw, region):
            failed_regions.append(region)
            journal.append(f"[Executor] ❌ {region} — validation schéma échouée")
            continue

        weather = compute_region_weather(raw, region)
        if weather:
            weather_results.append(weather)
            journal.append(f"[Executor] ✅ {region} — temp moy. {weather['temp_avg_juillet']}°C")
            print(f"[Executor] ✅ {region} : {weather['temp_avg_juillet']}°C (moy. juillet)")

    # --- EXECUTOR : croisement météo + occupation ---
    if not weather_results:
        status = "FAIL: Aucune donnée météo récupérée"
        journal.append(f"[Critic] {status}")
        _save_journal(journal, status, None, failure_mode, time.time() - start)
        return None

    final_result = correlate_weather_occupancy(weather_results)
    final_result["regions_ok"] = len(weather_results)
    final_result["regions_failed"] = failed_regions
    journal.append(f"[Executor] Corrélation calculée — {len(weather_results)} régions traitées")

    # --- CRITIC ---
    status = _critic_validate(final_result)
    journal.append(f"[Critic] {status}")

    total_time = time.time() - start
    _save_journal(journal, status, final_result, failure_mode, total_time)

    if "SUCCESS" in status:
        _print_report(final_result, total_time)

    return final_result if "SUCCESS" in status else None


# ============================================================
# CRITIC
# ============================================================

def _critic_validate(result: dict) -> str:
    if not result.get("weather_correlation"):
        return "FAIL: weather_correlation vide"
    occ = result.get("average_occupancy_rate", -1)
    if not (0 <= occ <= 100):
        return f"FAIL: average_occupancy_rate hors plage ({occ})"
    if not result.get("top_regions"):
        return "FAIL: top_regions manquant"
    if not result.get("insight"):
        return "FAIL: insight manquant"
    print("[Critic] ✅ Toutes les validations passées")
    return "SUCCESS: Indicateurs météo/occupation prêts pour le dashboard"


# ============================================================
# AFFICHAGE ET SAUVEGARDE
# ============================================================

def _print_report(result: dict, total_time: float):
    print("\n" + "=" * 60)
    print("📊 RAPPORT FINAL — MÉTÉO / OCCUPATION JUILLET 2024")
    print("=" * 60)
    print(f"\n💡 Insight : {result['insight']}")
    print(f"\n🏆 Top régions par occupation :")
    for r, occ in result["top_regions"].items():
        print(f"   {r:15s} : {occ}%")
    print(f"\n📈 Taux d'occupation moyen : {result['average_occupancy_rate']}%")
    print(f"\n🌡️  Corrélation complète :")
    print(f"   {'Région':<15} {'Temp °C':>8} {'Occupation':>12}")
    print(f"   {'-'*37}")
    for row in result["weather_correlation"]:
        print(f"   {row['region']:<15} {row['temp_avg_juillet']:>7.1f}°C {row['occupancy_pct']:>11.1f}%")
    print(f"\n⏱️  Temps total : {total_time:.3f}s")
    print(f"✅ Régions traitées : {result['regions_ok']}")
    if result["regions_failed"]:
        print(f"⚠️  Régions échouées : {result['regions_failed']}")


def _save_journal(journal, status, result, failure_mode, total_time):
    run_id = f"S2_RUN_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    output = {
        "run_id": run_id,
        "scenario": 2,
        "failure_mode": failure_mode,
        "status": status,
        "total_time_s": round(total_time, 4),
        "journal": journal,
        "result": result,
    }
    fname = f"{run_id}.json"
    with open(fname, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=4, ensure_ascii=False)
    print(f"\n💾 Journal sauvegardé : {fname}")


# ============================================================
# POINT D'ENTRÉE
# ============================================================

if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "none"
    # python scenario2.py none
    # python scenario2.py bad_host
    # python scenario2.py missing_region
    # python scenario2.py timeout
    run_scenario2(failure_mode=mode)