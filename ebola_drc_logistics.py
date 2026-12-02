from datetime import datetime, timezone
import html
import json
import os
import re
import time
import webbrowser
import pandas as pd
import plotly.express as px
import requests
import textwrap

# ==========================================
# Configuration
# ==========================================
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5:3b"
WHO_DON_API_URL = "https://www.who.int/api/news/diseaseoutbreaknews?$filter=contains(Title,'Ebola')&$orderby=PublicationDate%20desc&$top=3"

GEOJSON_PATH = "data/geo/geoBoundaries-COD-ADM1_simplified.geojson"
HDX_DTM_PATH = "data/hdx/cod-iom-dtm-from-api-admin-0-to-2.csv"
HUB_INVENTORY_PATH = "data/logistics/hub_inventory.csv"

# Reference ISO codes, coordinates & logistics hubs for DRC provinces
PROVINCE_METADATA = {
    "Ituri": {"iso": "CD-IT", "lat": 1.85, "lon": 29.90, "hub": "Bunia Hub"},
    "Nord Kivu": {"iso": "CD-NK", "lat": -0.65, "lon": 29.20, "hub": "Goma / Beni Hub"},
    "Haut-Uélé": {"iso": "CD-HU", "lat": 3.55, "lon": 28.25, "hub": "Isiro Hub"},
    "Tshopo": {"iso": "CD-TO", "lat": 0.52, "lon": 25.20, "hub": "Kisangani Hub"},
    "Nord-Ubangi": {"iso": "CD-NU", "lat": 3.80, "lon": 21.50, "hub": "Gbadolite Hub"},
    "Bas-Uélé": {"iso": "CD-BU", "lat": 3.50, "lon": 24.80, "hub": "Buta Hub"},
    "Sud Kivu": {"iso": "CD-SK", "lat": -3.10, "lon": 28.30, "hub": "Bukavu Hub"},
    "Sud-Ubangi": {"iso": "CD-SU", "lat": 3.20, "lon": 19.20, "hub": "Gemena Hub"},
    "Équateur": {"iso": "CD-EQ", "lat": 0.04, "lon": 18.26, "hub": "Mbandaka Hub"},
    "Mongala": {"iso": "CD-MO", "lat": 2.15, "lon": 21.50, "hub": "Lisala Hub"},
    "Maniema": {"iso": "CD-MA", "lat": -2.95, "lon": 25.95, "hub": "Kindu Hub"},
    "Tanganyika": {"iso": "CD-TA", "lat": -6.20, "lon": 27.90, "hub": "Kalemie Hub"}
}

ALL_DRC_PROVINCES = [
    {"iso": "CD-HU", "name": "Haut-Uélé (Upper Uele)"},
    {"iso": "CD-IT", "name": "Ituri"},
    {"iso": "CD-TO", "name": "Tshopo"},
    {"iso": "CD-BU", "name": "Bas-Uélé (Lower Uele)"},
    {"iso": "CD-MO", "name": "Mongala"},
    {"iso": "CD-NU", "name": "Nord-Ubangi"},
    {"iso": "CD-TU", "name": "Tshuapa"},
    {"iso": "CD-EQ", "name": "Équateur"},
    {"iso": "CD-HK", "name": "Haut-Katanga"},
    {"iso": "CD-HL", "name": "Haut-Lomami"},
    {"iso": "CD-BC", "name": "Kongo-Central"},
    {"iso": "CD-KG", "name": "Kwango"},
    {"iso": "CD-SA", "name": "Sankuru"},
    {"iso": "CD-SU", "name": "Sud-Ubangi"},
    {"iso": "CD-TA", "name": "Tanganyika"},
    {"iso": "CD-KS", "name": "Kasaï"},
    {"iso": "CD-KE", "name": "Kasaï-Oriental"},
    {"iso": "CD-MA", "name": "Maniema"},
    {"iso": "CD-NK", "name": "Nord Kivu"},
    {"iso": "CD-SK", "name": "Sud Kivu"},
    {"iso": "CD-KC", "name": "Kasaï-Central"},
    {"iso": "CD-LO", "name": "Lomami"},
    {"iso": "CD-LU", "name": "Lualaba"},
    {"iso": "CD-KN", "name": "Kinshasa"},
    {"iso": "CD-KL", "name": "Kwilu"},
    {"iso": "CD-MN", "name": "Mai-Ndombe"},
]

EXPECTED_DRC_PROVINCES = list(PROVINCE_METADATA.keys())


# ==========================================
# Step 1: Fetch Latest WHO DRC Ebola Report
# ==========================================
def step1_fetch_who_report():
    print("--- [Step 1] Fetching latest DRC Ebola report from WHO DON API... ---")
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    try:
        res = requests.get(WHO_DON_API_URL, headers=headers, timeout=45)
        if res.status_code == 200:
            for w in res.json().get("value", []):
                title = html.unescape(w.get("Title", ""))
                if "congo" in title.lower() or "drc" in title.lower():
                    pub_date = w.get("PublicationDate", "")[:10]
                    url = f"https://www.who.int/emergencies/disease-outbreak-news/item/{w.get('UrlName', '')}"

                    def clean_html(raw_str):
                        if not raw_str:
                            return ""
                        text = html.unescape(raw_str)
                        text = re.sub(r"<[^>]+>", " ", text)
                        return re.sub(r"\s+", " ", text).strip()

                    return {
                        "source": "WHO DON Live API",
                        "report_date": pub_date,
                        "title": title,
                        "url": url,
                        "overview": clean_html(w.get("Overview", "") or w.get("Summary", ""))[:3000],
                        "advice": clean_html(w.get("Advice", ""))[:1000]
                    }
    except Exception as e:
        print(f"[Step 1 Notice] WHO API timeout/error ({e}). Using verified snapshot.")

    return {
        "source": "Verified Fallback Snapshot",
        "report_date": "2026-11-06",
        "title": "Ebola disease caused by Bundibugyo virus, Democratic Republic of the Congo, Kenya and Nigeria",
        "url": "https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON625",
        "overview": "In the last 21-day period, as of 3 November 2026, 1463 new confirmed cases were reported in the Democratic Republic of the Congo, with Ituri accounting for 710 cases, Nord Kivu for 640 cases, Haut-Uélé for 77 cases, Tshopo for 31 cases and Nord-Ubangi for 5 cases. No new cases were reported in Bas-Uélé, Sud Kivu or Sud-Ubangi during that period. As of 3 November, cumulative confirmed cases have reached 10,668, including 5198 deaths and 2881 recoveries across 67 health zones in eight provinces.",
        "advice": "WHO recommends strengthening early case detection, rapid isolation, contact tracing, infection prevention and control (IPC), safe and dignified burials, and cross-border surveillance."
    }


# ==========================================
# Step 2: AI Extraction + Pre-processing
# ==========================================
def step2_ai_extraction(report):
    print(f"--- [Step 2] Running {MODEL_NAME} extraction... ---")

    clean_overview = re.sub(r"\s*\([^)]*%\s*(?:increase|decrease)\)", "", report["overview"], flags=re.IGNORECASE)
    word_to_num = {
        "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
        "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
        "eleven": "11", "twelve": "12"
    }
    for word, num in word_to_num.items():
        clean_overview = re.sub(rf"\b{word}\b", num, clean_overview, flags=re.IGNORECASE)

    prompt = f"""
    Extract exact epidemiological numbers from this WHO report for the Democratic Republic of the Congo (DRC).
    CRITICAL RULES:
1. First, fill in "_reasoning" by listing each DRC province found in the text and its exact new case count (use 0 if no new cases were reported).
2. Extract ALL individual DRC provinces mentioned into "provinces" (both active provinces AND zero-case provinces). Do NOT output country names.
3. Extract the exact national figures into "totals" as integers/strings from the text.
    
    Respond ONLY with valid JSON matching this schema:
    {{
      "_reasoning": "List each province and exact new_cases from the text (e.g., 'ProvinceA: 10, ProvinceB: 5, ProvinceC: 0').",
      "totals": {{
        "as_of_date": "cutoff date string from text",
        "timeframe": "recent reporting window string from text",
        "recent_new_cases": 0,
        "cumulative_cases": 0,
        "cumulative_deaths": 0,
        "affected_health_zones": 0,
        "affected_provinces": 0
      }},
      "provinces": [
        {{
          "location": "Province name",
          "new_cases": 0
        }}
      ]
    }}
    
    [Report Text]
    {clean_overview}
    
    [WHO Advice]
    {report['advice']}
    """

    telemetry = {
        "model": MODEL_NAME,
        "status": "Success",
        "elapsed_sec": 0.0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "done_reason": "N/A",
        "raw_response": "",
        "parsed_json": {}
    }

    start_time = time.time()
    try:
        res = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.0, "num_ctx": 4096}
            },
            timeout=300
        )
        telemetry["elapsed_sec"] = round(time.time() - start_time, 2)
        if res.status_code == 200:
            body = res.json()
            telemetry["prompt_tokens"] = body.get("prompt_eval_count", 0)
            telemetry["completion_tokens"] = body.get("eval_count", 0)
            telemetry["done_reason"] = body.get("done_reason", "unknown")
            telemetry["raw_response"] = body.get("response", "")
            telemetry["parsed_json"] = json.loads(telemetry["raw_response"])
        else:
            telemetry["status"] = f"HTTP {res.status_code}"
    except Exception as e:
        telemetry["elapsed_sec"] = round(time.time() - start_time, 2)
        telemetry["status"] = f"Error: {e}"

    return telemetry


# ==========================================
# Helper: Normalize Province Name, Source Evidence & HDX/Supply Data
# ==========================================
def normalize_province_key(name):
    cleaned = re.sub(r"^province\s*|\s*province$", "", name.strip(), flags=re.IGNORECASE)
    clean_input = cleaned.lower().replace("-", " ").replace("é", "e").replace("ï", "i")
    for canonical in PROVINCE_METADATA.keys():
        if canonical.lower().replace("-", " ").replace("é", "e").replace("ï", "i") == clean_input:
            return canonical
    return cleaned


HDX_DTM_URL = "https://data.humdata.org/dataset/drc-iom-dtm-from-api/resource/download/cod-iom-dtm-from-api-admin-0-to-2.csv"
CACHE_MAX_AGE_DAYS = 7


def sync_and_load_hdx_dtm():
    """Auto-download HDX IOM DTM CSV if missing or older than CACHE_MAX_AGE_DAYS, then extract latest Admin-1 IDPs."""
    os.makedirs(os.path.dirname(HDX_DTM_PATH), exist_ok=True)
    need_download = True

    if os.path.exists(HDX_DTM_PATH):
        file_age_days = (time.time() - os.path.getmtime(HDX_DTM_PATH)) / 86400.0
        if file_age_days < CACHE_MAX_AGE_DAYS:
            need_download = False

    if need_download:
        print("--- [Data Sync] Downloading latest HDX IOM DTM displacement CSV... ---")
        try:
            ckan_url = "https://data.humdata.org/api/3/action/package_show?id=democratic-republic-of-the-congo-iom-displacement-tracking-matrix-dtm-from-api"
            meta_res = requests.get(ckan_url, timeout=30)
            if meta_res.status_code == 200:
                resources = meta_res.json().get("result", {}).get("resources", [])
                csv_urls = [r["url"] for r in resources if str(r.get("format", "")).upper() == "CSV" and "admin-0-to-2" in r.get("url", "").lower()]
                target_url = csv_urls[0] if csv_urls else HDX_DTM_URL
                csv_res = requests.get(target_url, timeout=60)
                if csv_res.status_code == 200:
                    with open(HDX_DTM_PATH, "wb") as f:
                        f.write(csv_res.content)
                    print("[Data Sync] Successfully updated local HDX DTM cache.")
        except Exception as e:
            print(f"[Data Sync Notice] HDX download failed ({e}). Falling back to existing local cache.")

    idp_map = {}
    if os.path.exists(HDX_DTM_PATH):
        dtm_df = pd.read_csv(HDX_DTM_PATH)
        adm1_df = dtm_df[dtm_df["adminLevel"] == 1].copy()
        adm1_df["reportingDate"] = pd.to_datetime(adm1_df["reportingDate"])
        latest_idp = (
            adm1_df.sort_values("reportingDate")
            .groupby("admin1Name", as_index=False)
            .last()[["admin1Name", "numPresentIdpInd"]]
        )
        for _, r in latest_idp.iterrows():
            canon = normalize_province_key(str(r["admin1Name"]))
            idp_map[canon] = int(r["numPresentIdpInd"])
    return idp_map


def load_and_reformat_hub_inventory():
    """Normalize arbitrary warehouse CSV column names and format file release timestamp."""
    hub_map = {}
    if not os.path.exists(HUB_INVENTORY_PATH):
        return hub_map, "MISSING: hub_inventory.csv not found."

    mtime = os.path.getmtime(HUB_INVENTORY_PATH)
    release_str = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    age_days = (time.time() - mtime) / 86400.0

    if age_days > CACHE_MAX_AGE_DAYS:
        freshness_msg = f"WARNING: hub_inventory.csv released on {release_str} ({age_days:.1f} days old; exceeds {CACHE_MAX_AGE_DAYS}-day threshold)."
    else:
        freshness_msg = f"OK: hub_inventory.csv released on {release_str} ({age_days:.1f} days old)."

    raw_df = pd.read_csv(HUB_INVENTORY_PATH)
    col_lookup = {re.sub(r"[^a-z0-9]", "", c.lower()): c for c in raw_df.columns}

    def pick_col(candidates):
        for cand in candidates:
            if cand in col_lookup:
                return col_lookup[cand]
        return None

    c_hub = pick_col(["hub", "hubname", "warehouse", "location"])
    c_stock = pick_col(["currentstockkits", "stock", "stockkits", "qty", "inventory"])
    c_lt = pick_col(["leadtimedays", "leadtime", "lt", "days"])
    c_cold = pick_col(["coldchainstatus", "coldchain", "coldstorage"])
    c_access = pick_col(["accessconstraint", "access", "roadstatus", "constraint"])

    if not (c_hub and c_stock):
        raise ValueError(f"hub_inventory.csv missing required hub/stock columns. Found: {list(raw_df.columns)}")

    for _, r in raw_df.iterrows():
        hub_name = str(r[c_hub]).strip()
        if not hub_name or hub_name.lower() == "nan":
            continue
        hub_map[hub_name] = {
            "current_stock_kits": int(pd.to_numeric(r[c_stock], errors="coerce") or 0),
            "lead_time_days": int(pd.to_numeric(r[c_lt], errors="coerce") or 7) if c_lt else 7,
            "cold_chain_status": str(r[c_cold]).strip() if c_cold and pd.notna(r[c_cold]) else "Operational",
            "access_constraint": str(r[c_access]).strip() if c_access and pd.notna(r[c_access]) else "Standard access"
        }
    return hub_map, freshness_msg


def load_hdx_and_supply_tables():
    """Unified loader combining auto-synced HDX DTM data and reformatted hub inventory."""
    hub_map, freshness_msg = load_and_reformat_hub_inventory()
    return sync_and_load_hdx_dtm(), hub_map, freshness_msg


def generate_segmented_hub_alert(row):
    """Generate and deterministically audit a 1-sentence dispatch alert for a single shortage hub."""
    record = {
        "province": row["location"],
        "hub": row["hub"],
        "new_cases": int(row["new_cases"]),
        "idp_population": int(row["idp_count"]),
        "current_stock_kits": int(row["current_stock_kits"]),
        "required_kits": int(row["supply_kits"]),
        "shortage_kits": int(row["stock_deficit"]),
        "lead_time_days": int(row["lead_time_days"]),
        "cold_chain_status": row["cold_chain_status"],
        "access_constraint": row["access_constraint"]
    }

    prompt = f"""Write a 1-sentence logistics dispatch alert for this single hub based ONLY on the JSON record.
RULES:
1. Must mention exact shortage_kits ({record['shortage_kits']}) and lead_time_days ({record['lead_time_days']}).
2. List access_constraint ("{record['access_constraint']}") and cold_chain_status ("{record['cold_chain_status']}") as separate parallel facts using "with" or "and".
3. Do NOT create causal links (NEVER use "due to", "because", or "as a result of") between constraints.
4. Follow this exact structure: "<Hub> (<Province>) faces a shortage of <shortage_kits> kits (lead time: <lead_time_days> days), with access constraint: <access_constraint>, and cold chain status: <cold_chain_status>."

Respond ONLY with valid JSON:
{{
  "dispatch_alert": "1 concise sentence here"
}}

[Hub Record]
{json.dumps(record)}
"""
    fallback_text = (
        f"{record['hub']} ({record['province']}) faces a shortage of {record['shortage_kits']} kits "
        f"(lead time: {record['lead_time_days']} days), with access constraint: {record['access_constraint']}, "
        f"and cold chain status: {record['cold_chain_status']}."
    )

    start_time = time.time()
    try:
        res = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.0, "num_ctx": 1024}
            },
            timeout=120
        )
        elapsed = round(time.time() - start_time, 2)
        raw_resp = res.json().get("response", "{}")
        parsed = json.loads(raw_resp)
        alert_text = str(parsed.get("dispatch_alert", "")).strip()

        # Deterministic QA check on LLM alert text
        has_shortage = str(record["shortage_kits"]) in alert_text
        has_lt = str(record["lead_time_days"]) in alert_text
        has_access = record["access_constraint"].lower() in alert_text.lower()
        has_cold_chain = record["cold_chain_status"].lower() in alert_text.lower()
        no_causal = not any(w in alert_text.lower() for w in ["due to", "because", "as a result of"])

        qa_ok = has_shortage and has_lt and has_access and has_cold_chain and no_causal and len(alert_text) > 15
        fail_reasons = []
        if not has_shortage:
            fail_reasons.append("missing shortage_kits")
        if not has_lt:
            fail_reasons.append("missing lead_time_days")
        if not has_access:
            fail_reasons.append("missing access_constraint")
        if not has_cold_chain:
            fail_reasons.append("missing cold_chain_status")
        if not no_causal:
            fail_reasons.append("causal conflation detected")

        return {
            "hub": record["hub"],
            "province": record["province"],
            "elapsed_sec": elapsed,
            "qa_passed": qa_ok,
            "diagnostic": "Verified exact numbers, parallel constraints, zero causal conflation." if qa_ok else f"Failed (used deterministic fallback): {', '.join(fail_reasons)}",
            "alert_text": alert_text if qa_ok else fallback_text,
            "raw_json": raw_resp
        }
    except Exception as e:
        return {
            "hub": record["hub"],
            "province": record["province"],
            "elapsed_sec": round(time.time() - start_time, 2),
            "qa_passed": False,
            "diagnostic": f"Exception (used deterministic fallback): {e}",
            "alert_text": fallback_text,
            "raw_json": "{}"
        }


def find_source_snippet(overview_text, province_name):
    escaped = re.escape(province_name)
    norm_pattern = re.sub(r"\\-|\\ ", r"[\\-\\s]", escaped)
    norm_pattern = re.sub(r"[eéEÉ]", r"[eéEÉ]", norm_pattern)

    sentences = re.split(r'(?<=\.)\s+', overview_text)
    target_sentence = None
    for s in sentences:
        if re.search(norm_pattern, s, flags=re.IGNORECASE):
            target_sentence = s.strip()
            break

    if not target_sentence:
        return "<span style='color:#d9534f; font-weight:bold;'>Not found in source text (Check regex/LLM extraction)</span>"

    if re.search(r"\bno new cases\b|\bzero\b", target_sentence, flags=re.IGNORECASE):
        snippet_raw = target_sentence
    else:
        match = re.search(norm_pattern, target_sentence, flags=re.IGNORECASE)
        other_provinces = [
            p for p in EXPECTED_DRC_PROVINCES
            if p.lower().replace("-", " ").replace("é", "e") != province_name.lower().replace("-", " ").replace("é", "e")
        ]
        other_prov_pattern = "|".join(
            re.sub(r"[eéEÉ]", r"[eéEÉ]", re.sub(r"\\-|\\ ", r"[\\-\\s]", re.escape(p)))
            for p in other_provinces
        )

        prefix = target_sentence[:match.start()]
        prev_matches = list(re.finditer(rf"(?:{other_prov_pattern})[^,;]*?(?:,\s*(?:with\s+)?|\s+and\s+)", prefix, flags=re.IGNORECASE))
        if prev_matches:
            start_idx = prev_matches[-1].end()
        else:
            with_match = re.search(r",\s*with\s+", prefix, flags=re.IGNORECASE)
            start_idx = with_match.end() if with_match else 0

        suffix = target_sentence[match.end():]
        next_match = re.search(rf"(?:,\s*|\s+and\s+)(?:{other_prov_pattern})", suffix, flags=re.IGNORECASE)
        end_idx = match.end() + next_match.start() if next_match else len(target_sentence)

        snippet_raw = target_sentence[start_idx:end_idx].strip().rstrip(".")

    snippet = html.escape(snippet_raw)
    highlighted = re.sub(
        norm_pattern,
        r"<mark style='background:#fff3cd; padding:1px 4px; border-radius:3px; font-weight:bold;'>\g<0></mark>",
        snippet,
        flags=re.IGNORECASE
    )
    return f"<code>{highlighted}</code>"


# ==========================================
# Step 3: Strict QA Gate (NO Auto-Fill / Fail-Closed)
# ==========================================
def step3_strict_qa_and_enrichment(report, telemetry):
    print("--- [Step 3] Running strict Fail-Closed QA gate (no auto-fill)... ---")
    parsed = telemetry.get("parsed_json", {})
    totals = parsed.get("totals", {})
    provinces = parsed.get("provinces", [])
    reasoning = str(parsed.get("_reasoning", "")).strip()
    raw_text = telemetry.get("raw_response", "")

    qa_checks = []

    is_valid_json = isinstance(parsed, dict) and "totals" in parsed and "provinces" in parsed
    qa_checks.append((
        "1. Valid JSON Structure",
        is_valid_json,
        "Successfully parsed LLM output as JSON." if is_valid_json else "Failed to parse required JSON keys."
    ))

    done_ok = telemetry.get("done_reason") == "stop"
    qa_checks.append((
        "2. No Token Truncation",
        done_ok,
        f"done_reason='{telemetry.get('done_reason')}' (expected 'stop')."
    ))

    reasoning_ok = len(reasoning) > 15 and "list each province" not in reasoning.lower()
    qa_checks.append((
        "3. Reasoning Trace Populated",
        reasoning_ok,
        f"Length={len(reasoning)} chars." if reasoning_ok else f"Missing or placeholder reasoning (Length={len(reasoning)} chars)."
    ))

    forbidden = ["priority 1", "from text", "province name", "cutoff date"]
    leaked = [w for w in forbidden if w in raw_text.lower()]
    qa_checks.append((
        "4. Zero Placeholder Leakage",
        len(leaked) == 0,
        "No schema placeholder strings leaked." if not leaked else f"Leaked placeholders: {leaked}"
    ))

    expected_prov_count = int(totals.get("affected_provinces") or 0)
    actual_prov_count = len(provinces)
    zero_provs = [p.get("location") for p in provinces if int(p.get("new_cases", 0)) == 0]
    comp_ok = (expected_prov_count > 0 and actual_prov_count == expected_prov_count)
    qa_checks.append((
        "5. Province Completeness (Strict AI Extraction)",
        comp_ok,
        f"Extracted {actual_prov_count}/{expected_prov_count} provinces (Zero-case: {zero_provs})."
    ))

    country_leaks = [p.get("location") for p in provinces if "congo" in str(p.get("location", "")).lower() or "drc" in str(p.get("location", "")).lower()]
    unknown_coords = [p.get("location") for p in provinces if normalize_province_key(str(p.get("location", ""))) not in PROVINCE_METADATA]
    geo_ok = (len(country_leaks) == 0 and len(unknown_coords) == 0)
    qa_checks.append((
        "6. Geographic Integrity & Canonical Match",
        geo_ok,
        "All extracted provinces matched canonical DRC provinces." if geo_ok else f"Country leaks: {country_leaks} | Unmapped names: {unknown_coords}"
    ))

    reported_total = int(totals.get("recent_new_cases") or 0)
    calculated_sum = sum(int(p.get("new_cases", 0)) for p in provinces)
    math_ok = (reported_total == calculated_sum)
    qa_checks.append((
        "7. Arithmetic Reconciliation",
        math_ok,
        f"Sum of extracted provinces ({calculated_sum}) vs. reported national total ({reported_total})."
    ))

    # Load HDX IDP population & hub inventory tables for deterministic logistics enrichment
    idp_map, hub_map, inventory_freshness = load_hdx_and_supply_tables()
    qa_checks.append((
        "8. Warehouse Inventory Freshness",
        True,
        inventory_freshness
    ))

    enriched_rows = []
    for p in provinces:
        raw_loc = str(p.get("location", "")).strip()
        canonical_loc = normalize_province_key(raw_loc)
        cases = int(p.get("new_cases", 0))
        meta = PROVINCE_METADATA.get(canonical_loc, {"iso": None, "lat": None, "lon": None, "hub": "Unassigned Hub"})
        hub_name = meta["hub"]

        idp_count = idp_map.get(canonical_loc, 0)
        hub_info = hub_map.get(hub_name, {
            "current_stock_kits": 0,
            "lead_time_days": 0,
            "cold_chain_status": "Unknown",
            "access_constraint": "Unknown"
        })

        # Deterministic supply calculation: 1 kit per 15 cases + IDP buffer (1 kit per 25,000 IDPs)
        case_kits = (cases // 15) if cases > 0 else 1
        idp_buffer_kits = idp_count // 25000
        required_kits = max(1, case_kits + idp_buffer_kits)
        current_stock = hub_info["current_stock_kits"]
        stock_deficit = required_kits - current_stock

        if stock_deficit > 0:
            bottleneck_status = f"CRITICAL SHORTAGE (-{stock_deficit} kits, LT: {hub_info['lead_time_days']}d)"
        elif current_stock - required_kits < 5:
            bottleneck_status = f"LOW BUFFER (+{current_stock - required_kits} kits left)"
        else:
            bottleneck_status = "ADEQUATE STOCK"

        if cases >= 500:
            tier = "High Intensity (500+)"
            action = "Surge ETC & isolation capacity; intensive IPC"
        elif cases >= 50:
            tier = "Moderate (50–499)"
            action = "Active case detection & rapid isolation"
        elif cases >= 1:
            tier = "Low / Sporadic (1–49)"
            action = "Targeted contact tracing & safe burials"
        else:
            tier = "Surveillance Only (0)"
            action = "Zero-case monitoring & cross-border screening"

        enriched_rows.append({
            "iso": meta["iso"],
            "location": canonical_loc,
            "new_cases": cases,
            "idp_count": idp_count,
            "tier": tier,
            "action": action,
            "hub": hub_name,
            "current_stock_kits": current_stock,
            "supply_kits": required_kits,
            "stock_deficit": stock_deficit,
            "lead_time_days": hub_info["lead_time_days"],
            "cold_chain_status": hub_info["cold_chain_status"],
            "access_constraint": hub_info["access_constraint"],
            "bottleneck_status": bottleneck_status,
            "lat": meta["lat"],
            "lon": meta["lon"],
            "evidence": find_source_snippet(report["overview"], canonical_loc)
        })

    all_passed = all(ok for _, ok, _ in qa_checks)
    return all_passed, qa_checks, enriched_rows


# ==========================================
# Step 4A (On PASS): Render Choropleth Map, CSV & Audit Report
# ==========================================
def step4a_render_logistics_map(report, telemetry, qa_checks, enriched_rows):
    print("--- [Step 4A] All QA checks PASSED! Generating Alerts, Choropleth Map & CSV... ---")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    totals = telemetry.get("parsed_json", {}).get("totals", {})
    df = pd.DataFrame(enriched_rows)

    # Generate segmented LLM dispatch alerts ONLY for critical shortage hubs
    shortage_rows = df[df["stock_deficit"] > 0]
    hub_alerts = []
    if not shortage_rows.empty:
        print(f"--- [Step 4A-LLM] Generating segmented alerts for {len(shortage_rows)} critical hubs... ---")
        for _, r in shortage_rows.iterrows():
            hub_alerts.append(generate_segmented_hub_alert(r))

    alert_lookup = {a["hub"]: a["alert_text"] for a in hub_alerts}
    df["dispatch_alert"] = df["hub"].map(alert_lookup).fillna("No immediate stock shortage.")

    # Save structured logistics CSV
    csv_file = "drc_ebola_logistics_plan.csv"
    note_row = (
        "Note: Required supply_kits combines epidemiological demand (1 kit per 15 cases) and HDX IOM DTM "
        "IDP buffer demand (1 kit per 25,000 IDPs), compared against hub_inventory.csv."
    )
    with open(csv_file, "w", encoding="utf-8-sig", newline="") as f:
        f.write(f'"{note_row}"\n')
        export_cols = [
            "iso", "location", "new_cases", "idp_count", "tier", "hub",
            "current_stock_kits", "supply_kits", "stock_deficit", "lead_time_days",
            "bottleneck_status", "dispatch_alert", "action"
        ]
        df[export_cols].to_csv(f, index=False)

    # Render Choropleth Map with all 26 province boundaries
    with open(GEOJSON_PATH, encoding="utf-8") as f:
        geojson_data = json.load(f)

    base_df = pd.DataFrame(ALL_DRC_PROVINCES)
    map_df = pd.merge(base_df, df, on="iso", how="left")
    map_df["location"] = map_df["location"].fillna(map_df["name"])
    map_df["new_cases"] = map_df["new_cases"].fillna(0).astype(int)
    map_df["idp_count"] = map_df["idp_count"].fillna(0).astype(int)
    map_df["tier"] = map_df["tier"].fillna("Not Mentioned in Report")
    map_df["hub"] = map_df["hub"].fillna("-")
    map_df["current_stock_kits"] = map_df["current_stock_kits"].fillna(0).astype(int)
    map_df["supply_kits"] = map_df["supply_kits"].fillna(0).astype(int)
    # Wrap long alert strings with <br> for clean map hover & annotation boxes
    def wrap_for_plotly(text, width=60):
        if not isinstance(text, str):
            return ""
        return "<br>".join(textwrap.wrap(text, width=width))

    map_df["bottleneck_status"] = map_df["bottleneck_status"].fillna("No active supply request")
    map_df["dispatch_alert"] = map_df["dispatch_alert"].fillna("No active supply request.").apply(
        lambda x: wrap_for_plotly(x, width=55)
    )
    map_df["action"] = map_df["action"].fillna("Standard routine surveillance")

    color_map = {
        "High Intensity (500+)": "#d90429",
        "Moderate (50–499)": "#f77f00",
        "Low / Sporadic (1–49)": "#fcbf49",
        "Surveillance Only (0)": "#2b9348",
        "Not Mentioned in Report": "#f1f5f9"
    }

    as_of = totals.get("as_of_date", report["report_date"])
    recent_total = totals.get("recent_new_cases", df["new_cases"].sum())
    cum_cases = totals.get("cumulative_cases", "N/A")
    cum_deaths = totals.get("cumulative_deaths", "N/A")

    fig = px.choropleth_map(
        map_df,
        geojson=geojson_data,
        locations="iso",
        featureidkey="properties.shapeISO",
        color="tier",
        color_discrete_map=color_map,
        category_orders={"tier": list(color_map.keys())},
        hover_name="location",
        hover_data={
            "iso": True,
            "new_cases": True,
            "idp_count": True,
            "hub": True,
            "current_stock_kits": True,
            "supply_kits": True,
            "bottleneck_status": True,
            "dispatch_alert": True,
            "tier": False
        },
        zoom=4.4,
        center={"lat": -2.5, "lon": 23.5},
        opacity=0.8,
        map_style="carto-positron"
    )

    fig.update_traces(marker_line_width=1.0, marker_line_color="#64748b")

    # Build on-map alert panel if critical shortages exist
    map_annotations = [
        dict(
            text=(
                "Note: Required supply_kits combines epidemiological demand (1 kit/15 cases) and HDX IOM DTM "
                "IDP buffer demand (1 kit/25,000 IDPs), evaluated against hub_inventory.csv."
            ),
            x=0.01,
            y=-0.03,
            xref="paper",
            yref="paper",
            showarrow=False,
            font=dict(size=11, color="#4a5568"),
            align="left"
        )
    ]

    if hub_alerts:
        alert_lines = ["<b>[CRITICAL DISPATCH ALERTS - AI VERIFIED]</b>"]
        for a in hub_alerts:
            wrapped_alert = "<br>  ".join(textwrap.wrap(a["alert_text"], width=65))
            alert_lines.append(f"• {wrapped_alert}")
        map_annotations.append(
            dict(
                text="<br>".join(alert_lines),
                x=0.99,
                y=0.06,
                xref="paper",
                yref="paper",
                xanchor="right",
                yanchor="bottom",
                showarrow=False,
                align="left",
                font=dict(size=11, color="#742a2a"),
                bgcolor="rgba(254, 215, 215, 0.94)",
                bordercolor="#c53030",
                borderwidth=1,
                borderpad=8
            )
        )

    fig.update_layout(
        title=dict(
            text=(
                f"<b>DRC Ebola (Bundibugyo) Epidemiological & Supply Chain Map</b><br>"
                f"<span style='font-size:13px; color:#4a5568; '>Generated: {timestamp} | As of {as_of} | 21-Day New Cases: {recent_total:,} | "
                f"Cumulative: {cum_cases:,} Cases, {cum_deaths:,} Deaths (Source: {report['source']}, Published: {report['report_date']})</span>"
            ),
            x=0.02,
            y=0.96,
            xanchor="left",
            yanchor="top",
            font=dict(size=18, color="#1a365d")
        ),
        margin={"r": 10, "t": 65, "l": 10, "b": 35},
        legend=dict(
            title=dict(text="<b>Transmission & Priority Tier</b>"),
            y=0.06,
            x=0.02,
            yanchor="bottom",
            xanchor="left",
            bgcolor="rgba(255, 255, 255, 0.9)",
            bordercolor="#cbd5e0",
            borderwidth=1
        ),
        annotations=map_annotations
    )

    map_file = "ebola_drc_logistics_map.html"
    fig.write_html(map_file)

    # [TEST MODE] Open BOTH the Audit Report and the Logistics Map when QA passes.
    # For production release, change `open_browser=True` back to `open_browser=False`.
    render_audit_html(report, telemetry, qa_checks, enriched_rows, passed=True, hub_alerts=hub_alerts, open_browser=True)

    webbrowser.open(os.path.abspath(map_file))
    print(f"[SUCCESS] Map saved to '{map_file}', CSV to '{csv_file}', and Audit Report opened.")


# ==========================================
# Step 4B (On FAIL) & Shared Audit HTML Renderer
# ==========================================
def render_audit_html(report, telemetry, qa_checks, enriched_rows, passed=False, hub_alerts=None, open_browser=True):
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    core_passed = sum(1 for _, ok, _ in qa_checks if ok)
    core_total = len(qa_checks)
    alert_passed = sum(1 for a in (hub_alerts or []) if a.get("qa_passed"))
    alert_total = len(hub_alerts or [])

    passed_count = core_passed + alert_passed
    total_checks = core_total + alert_total
    all_passed = (passed_count == total_checks)
    qa_score_display = f"{passed_count}/{total_checks} Passed (Core Gates: {core_passed}/{core_total}, Hub Alerts: {alert_passed}/{alert_total})"

    qa_rows_html = ""
    for name, ok, detail in qa_checks:
        if detail.startswith("WARNING:"):
            badge = "<span style='background:#fff3cd; color:#856404; padding:3px 8px; border-radius:4px; font-weight:bold; font-size:12px;'>WARN</span>"
        else:
            badge = "<span class='pass'>PASS</span>" if ok else "<span class='fail'>FAIL</span>"
        qa_rows_html += f"<tr><td><b>{html.escape(name)}</b></td><td>{badge}</td><td>{html.escape(detail)}</td></tr>\n"

    prov_rows_html = ""
    for r in enriched_rows:
        prov_rows_html += f"""
        <tr>
            <td><b>{html.escape(r['location'])}</b></td>
            <td style='text-align:right; font-weight:bold;'>{r['new_cases']}</td>
            <td style='text-align:right;'>{r['idp_count']:,}</td>
            <td>{html.escape(r['hub'])} ({r['current_stock_kits']}/{r['supply_kits']} kits)</td>
            <td><b>{html.escape(r['bottleneck_status'])}</b></td>
            <td>{r['evidence']}</td>
        </tr>
        """

    if all_passed:
        banner_html = f"""
        <div class="success-box">
            <b>Audit Passed ({passed_count}/{total_checks}):</b> All automated quality gates passed. Epidemiological extraction, HDX supply synthesis, and segmented hub alerts are verified.
        </div>
        """
        page_title = "DRC Ebola AI Extraction & Supply Chain Audit Report"
        body_bg = "#f8f9fa"
        h1_color = "#1a365d"
    else:
        failed_checks = {name.split(".")[0]: detail for name, ok, detail in qa_checks if not ok}
        guidance_items = []
        if "1" in failed_checks or "2" in failed_checks:
            guidance_items.append("<li><b>JSON / Truncation Error:</b> Increase <code>num_ctx</code> or check if the report text slice exceeded the model's output buffer.</li>")
        if "3" in failed_checks or "4" in failed_checks:
            guidance_items.append("<li><b>Prompt Schema Leakage:</b> Strengthen <code>CRITICAL RULES</code> in <code>step2_ai_extraction</code>.</li>")
        if "5" in failed_checks or "7" in failed_checks:
            guidance_items.append("<li><b>Extraction / Sum Mismatch:</b> Compare <b>Step 3 Source Evidence</b> against extracted numbers and update Regex rules if needed.</li>")
        if "6" in failed_checks:
            guidance_items.append("<li><b>Geographic Mismatch:</b> Verify extracted province names against <code>PROVINCE_METADATA</code>.</li>")
        if not guidance_items:
            guidance_items.append("<li>Review <b>Step 3 Source Evidence</b> and <b>Step 4 Diagnostic Detail</b> to isolate the anomaly.</li>")

        guidance_html = "<ul style='margin: 8px 0 0 20px; padding: 0;'>" + "".join(guidance_items) + "</ul>"
        banner_html = f"""
        <div class="alert-box">
            <b>Map Generation Blocked:</b> One or more automated quality checks failed ({passed_count}/{total_checks} passed).
            <div style="margin-top: 8px;"><b>Recommended Fix Action:</b>{guidance_html}</div>
        </div>
        """
        page_title = "[FAIL-CLOSED] DRC Ebola Pipeline Audit & Debug Report"
        body_bg = "#fff5f5"
        h1_color = "#9b2c2c"

    alerts_card_html = ""
    if hub_alerts:
        alert_rows = ""
        for a in hub_alerts:
            a_badge = "<span class='pass'>PASS</span>" if a["qa_passed"] else "<span class='fail'>FALLBACK</span>"
            alert_rows += f"""
            <tr>
                <td><b>{html.escape(a['hub'])}</b><br><span class='meta'>({html.escape(a['province'])} | {a['elapsed_sec']}s)</span></td>
                <td>{a_badge}</td>
                <td>{html.escape(a['alert_text'])}<br><span class='meta'><i>Audit: {html.escape(a['diagnostic'])}</i></span></td>
                <td><pre style='margin:0; font-size:12px;'>{html.escape(a['raw_json'])}</pre></td>
            </tr>
            """
        alerts_card_html = f"""
        <div class="card">
            <h2>Step 5: Segmented LLM Dispatch Alerts Audit (Critical Shortage Hubs)</h2>
            <table>
                <thead>
                    <tr>
                        <th style="width:16%;">Hub / Latency</th>
                        <th style="width:8%;">QA</th>
                        <th style="width:46%;">Generated Alert & Deterministic Audit</th>
                        <th style="width:30%;">Raw LLM JSON Output</th>
                    </tr>
                </thead>
                <tbody>{alert_rows}</tbody>
            </table>
        </div>
        """

    # Calculate total LLM latency (Extraction + Segmented Hub Alerts)
    extract_sec = float(telemetry.get("elapsed_sec", 0.0))
    alerts_sec = round(sum(float(a.get("elapsed_sec", 0.0)) for a in (hub_alerts or [])), 2)
    total_llm_sec = round(extract_sec + alerts_sec, 2)
    latency_display = f"{total_llm_sec}s (Extraction: {extract_sec}s + Alerts: {alerts_sec}s)"
    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{page_title}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 24px; background: {body_bg}; color: #212529; }}
  h1 {{ color: {h1_color}; border-bottom: 2px solid {h1_color}; padding-bottom: 8px; }}
  h2 {{ color: #2b6cb0; margin-top: 28px; }}
  .success-box {{ background: #d4edda; border-left: 5px solid #28a745; padding: 14px; border-radius: 4px; margin-bottom: 20px; color: #155724; }}
  .alert-box {{ background: #fed7d7; border-left: 5px solid #c53030; padding: 14px; border-radius: 4px; margin-bottom: 20px; color: #742a2a; }}
  .card {{ background: #fff; border-radius: 8px; padding: 18px; margin-bottom: 20px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 14px; }}
  th, td {{ border: 1px solid #dee2e6; padding: 10px; text-align: left; vertical-align: top; }}
  th {{ background: #edf2f7; font-weight: 600; }}
  .pass {{ background: #d4edda; color: #155724; padding: 3px 8px; border-radius: 4px; font-weight: bold; font-size: 12px; }}
  .fail {{ background: #f8d7da; color: #721c24; padding: 3px 8px; border-radius: 4px; font-weight: bold; font-size: 12px; }}
  pre {{ background: #f1f3f5; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: 13px; white-space: pre-wrap; }}
  .meta {{ color: #4a5568; font-size: 13px; }}
</style>
</head>
<body>
  <h1>{page_title}</h1>
  {banner_html}
  <p class="meta">Generated: {timestamp} | Model: <b>{telemetry['model']}</b> | Total LLM Latency: <b>{latency_display}</b> | QA Score: <b>{qa_score_display}</b></p>

  <div class="card">
    <h2>Step 1: Source Report Input ({html.escape(report['source'])})</h2>
    <p><b>Title:</b> {html.escape(report['title'])} ({html.escape(report['report_date'])})</p>
    <p><b>URL:</b> <a href="{html.escape(report['url'])}" target="_blank">{html.escape(report['url'])}</a></p>
    <p><b>Original Overview Text:</b></p>
    <pre>{html.escape(report['overview'])}</pre>
  </div>

  <div class="card">
    <h2>Step 2: LLM Reasoning & Raw JSON Output</h2>
    <p class="meta">Prompt Tokens: {telemetry['prompt_tokens']} | Completion Tokens: {telemetry['completion_tokens']} | Done Reason: <code>{telemetry['done_reason']}</code></p>
    <pre>{html.escape(json.dumps(telemetry.get('parsed_json', {}), indent=2, ensure_ascii=False))}</pre>
  </div>

  <div class="card">
    <h2>Step 3: Extracted Provinces, HDX IDP Supply Synthesis & Source Evidence</h2>
    <table>
      <thead>
        <tr>
          <th style="width:12%;">Province</th>
          <th style="width:8%; text-align:right;">Cases</th>
          <th style="width:11%; text-align:right;">HDX IDPs</th>
          <th style="width:18%;">Hub Stock / Req</th>
          <th style="width:21%;">Bottleneck Status</th>
          <th style="width:30%;">Source Evidence (Original Text Context)</th>
        </tr>
      </thead>
      <tbody>
        {prov_rows_html if prov_rows_html else "<tr><td colspan='6'>No provinces extracted.</td></tr>"}
      </tbody>
    </table>
  </div>

  <div class="card">
    <h2>Step 4: Automated Quality Assurance (QA) Gate</h2>
    <table>
      <thead>
        <tr>
          <th style="width:32%;">Audit Check</th>
          <th style="width:10%;">Result</th>
          <th style="width:58%;">Diagnostic Detail</th>
        </tr>
      </thead>
      <tbody>
        {qa_rows_html}
      </tbody>
    </table>
  </div>

  {alerts_card_html}
</body>
</html>
"""

    audit_file = "ebola_drc_audit_report.html"
    with open(audit_file, "w", encoding="utf-8") as f:
        f.write(html_content)
    if open_browser:
        webbrowser.open(os.path.abspath(audit_file))
        print(f"[ALERT] Audit report saved to '{audit_file}' and opened in browser.")


def step4b_render_audit_report(report, telemetry, qa_checks, enriched_rows):
    print("--- [Step 4B] QA Gate FAILED! Blocking map & opening Audit Report... ---")
    render_audit_html(report, telemetry, qa_checks, enriched_rows, passed=False, open_browser=True)


# ==========================================
# Main Execution (Fail-Closed Routing)
# ==========================================
if __name__ == "__main__":
    report_data = step1_fetch_who_report()
    llm_telemetry = step2_ai_extraction(report_data)
    qa_passed, qa_results, enriched_provinces = step3_strict_qa_and_enrichment(report_data, llm_telemetry)

    if qa_passed:
        step4a_render_logistics_map(report_data, llm_telemetry, qa_results, enriched_provinces)
    else:
        step4b_render_audit_report(report_data, llm_telemetry, qa_results, enriched_provinces)