from datetime import datetime, timezone
import html
import json
import os
import re
import time
import webbrowser
import requests

# ==========================================
# Configuration
# ==========================================
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5:3b"
WHO_DON_API_URL = "https://www.who.int/api/news/diseaseoutbreaknews?$filter=contains(Title,'Ebola')&$orderby=PublicationDate%20desc&$top=3"

EXPECTED_DRC_PROVINCES = [
    "Ituri", "Nord Kivu", "Haut-Uélé", "Tshopo",
    "Nord-Ubangi", "Bas-Uélé", "Sud Kivu", "Sud-Ubangi",
    "Équateur", "Mongala", "Maniema", "Tanganyika"
]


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
# Step 2: AI Extraction + Telemetry Capture
# ==========================================
def step2_ai_extraction_with_debug(report):
    print(f"--- [Step 2] Running {MODEL_NAME} with _reasoning & telemetry capture... ---")

    # Pre-processing: Normalize parenthetical percentages & spelled-out numbers for 3B stability
    clean_overview = re.sub(r"\s*\([^)]*%\s*(?:increase|decrease)\)", "", report["overview"], flags=re.IGNORECASE)
    word_to_num = {
        "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
        "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
        "eleven": "11", "twelve": "12"
    }
    for word, num in word_to_num.items():
        clean_overview = re.sub(rf"\b{word}\b", num, clean_overview, flags=re.IGNORECASE)

    # Keep [WHO Advice] at the tail as an attention anchor so 3B doesn't drop zero-case sentences at the end of [Report Text]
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

    return prompt, clean_overview, telemetry


# ==========================================
# Helper: Normalize Province Name & Extract Source Evidence
# ==========================================
def normalize_province_key(name):
    """Strip accidental 'Province' prefixes/suffixes and match against EXPECTED_DRC_PROVINCES."""
    cleaned = re.sub(r"^province\s*|\s*province$", "", name.strip(), flags=re.IGNORECASE)
    clean_input = cleaned.lower().replace("-", " ").replace("é", "e")
    for canonical in EXPECTED_DRC_PROVINCES:
        if canonical.lower().replace("-", " ").replace("é", "e") == clean_input:
            return canonical
    return cleaned


def find_source_snippet(overview_text, province_name):
    """Extract a clean, sentence- and clause-aware evidence snippet for a specific province."""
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
# Step 3: Strict Deterministic QA Checks + Enrichment
# ==========================================
def step3_qa_and_enrichment(report, telemetry):
    print("--- [Step 3] Running deterministic QA checks & data enrichment... ---")
    parsed = telemetry.get("parsed_json", {})
    totals = parsed.get("totals", {})
    provinces = parsed.get("provinces", [])
    reasoning = str(parsed.get("_reasoning", "")).strip()
    raw_text = telemetry.get("raw_response", "")

    qa_checks = []

    # 1. Valid JSON Structure
    is_valid_json = isinstance(parsed, dict) and "totals" in parsed and "provinces" in parsed
    qa_checks.append((
        "1. Valid JSON Structure",
        is_valid_json,
        "Successfully parsed LLM output as JSON." if is_valid_json else "Failed to parse required JSON keys."
    ))

    # 2. No Token Truncation
    done_ok = telemetry.get("done_reason") == "stop"
    qa_checks.append((
        "2. No Token Truncation",
        done_ok,
        f"done_reason='{telemetry.get('done_reason')}' (expected 'stop')."
    ))

    # 3. Reasoning Trace Populated
    reasoning_ok = len(reasoning) > 15 and "list each province" not in reasoning.lower()
    qa_checks.append((
        "3. Reasoning Trace Populated",
        reasoning_ok,
        f"Length={len(reasoning)} chars." if reasoning_ok else f"Missing or placeholder reasoning (Length={len(reasoning)} chars)."
    ))

    # 4. Zero Placeholder Leakage
    forbidden = ["priority 1", "from text", "province name", "cutoff date"]
    leaked = [w for w in forbidden if w in raw_text.lower()]
    qa_checks.append((
        "4. Zero Placeholder Leakage",
        len(leaked) == 0,
        "No schema placeholder strings leaked." if not leaked else f"Leaked placeholders: {leaked}"
    ))

    # 5. Province Completeness (Strict AI Extraction)
    expected_prov_count = int(totals.get("affected_provinces") or 0)
    actual_prov_count = len(provinces)
    zero_provs = [normalize_province_key(str(p.get("location", ""))) for p in provinces if int(p.get("new_cases", 0)) == 0]
    comp_ok = (expected_prov_count > 0 and actual_prov_count == expected_prov_count)
    qa_checks.append((
        "5. Province Completeness (Strict AI Extraction)",
        comp_ok,
        f"Extracted {actual_prov_count}/{expected_prov_count} provinces (Zero-case: {zero_provs})."
    ))

    # 6. Geographic Integrity & Canonical Match
    country_leaks = [p.get("location") for p in provinces if "congo" in str(p.get("location", "")).lower() or "drc" in str(p.get("location", "")).lower()]
    unknown_provs = [p.get("location") for p in provinces if normalize_province_key(str(p.get("location", ""))) not in EXPECTED_DRC_PROVINCES]
    geo_ok = (len(country_leaks) == 0 and len(unknown_provs) == 0)
    qa_checks.append((
        "6. Geographic Integrity & Canonical Match",
        geo_ok,
        "All extracted provinces matched canonical DRC provinces." if geo_ok else f"Country leaks: {country_leaks} | Unrecognized names: {unknown_provs}"
    ))

    # 7. Arithmetic Reconciliation
    reported_total = int(totals.get("recent_new_cases") or 0)
    calculated_sum = sum(int(p.get("new_cases", 0)) for p in provinces)
    math_ok = (reported_total == calculated_sum)
    qa_checks.append((
        "7. Arithmetic Reconciliation",
        math_ok,
        f"Sum of extracted provinces ({calculated_sum}) vs. reported national total ({reported_total})."
    ))

    # Enrich provinces with deterministic tier + Source Evidence snippet
    enriched_rows = []
    for p in provinces:
        raw_loc = str(p.get("location", "")).strip()
        canonical_loc = normalize_province_key(raw_loc)
        cases = int(p.get("new_cases", 0))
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

        evidence_html = find_source_snippet(report["overview"], canonical_loc)
        enriched_rows.append({
            "location": canonical_loc,
            "new_cases": cases,
            "tier": tier,
            "action": action,
            "evidence": evidence_html
        })

    return qa_checks, enriched_rows


# ==========================================
# Step 4: Generate Visual Audit HTML Report
# ==========================================
def step4_generate_audit_html(report, prompt, clean_overview, telemetry, qa_checks, enriched_rows):
    print("--- [Step 4] Generating visual audit HTML report... ---")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    passed_count = sum(1 for _, ok, _ in qa_checks if ok)
    total_checks = len(qa_checks)
    all_passed = (passed_count == total_checks)

    qa_rows_html = ""
    for name, ok, detail in qa_checks:
        badge = "<span class='pass'>PASS</span>" if ok else "<span class='fail'>FAIL</span>"
        qa_rows_html += f"<tr><td><b>{html.escape(name)}</b></td><td>{badge}</td><td>{html.escape(detail)}</td></tr>\n"

    prov_rows_html = ""
    for r in enriched_rows:
        prov_rows_html += f"""
        <tr>
            <td><b>{html.escape(r['location'])}</b></td>
            <td style='text-align:right; font-weight:bold;'>{r['new_cases']}</td>
            <td>{html.escape(r['tier'])}</td>
            <td>{html.escape(r['action'])}</td>
            <td>{r['evidence']}</td>
        </tr>
        """

    # Determine deterministic root-cause guidance if any QA check failed
    if all_passed:
        banner_html = f"""
        <div class="success-box">
            <b>Audit Passed ({passed_count}/{total_checks}):</b> All automated quality gates passed. Extraction pipeline is verified and ready for map rendering.
        </div>
        """
    else:
        failed_checks = {name.split(".")[0]: detail for name, ok, detail in qa_checks if not ok}
        guidance_items = []

        if "1" in failed_checks or "2" in failed_checks:
            guidance_items.append(
                "<li><b>JSON / Truncation Error:</b> Increase <code>num_ctx</code> or check if the report text slice (<code>[:3000]</code>) exceeded the model's output buffer.</li>"
            )
        if "3" in failed_checks or "4" in failed_checks:
            guidance_items.append(
                "<li><b>Prompt Schema Leakage:</b> The LLM copied placeholder instructions instead of source values. Strengthen <code>CRITICAL RULES</code> in <code>step2_ai_extraction_with_debug</code>.</li>"
            )
        if "5" in failed_checks and "7" in failed_checks:
            guidance_items.append(
                "<li><b>Missing Province(s) & Sum Mismatch:</b> A province was dropped entirely. Check <b>Step 1</b> for unmapped spelled-out numbers (update <code>word_to_num</code>) or verify that the <code>[WHO Advice]</code> tail anchor is intact so zero-case sentences are not skipped.</li>"
            )
        elif "7" in failed_checks:
            guidance_items.append(
                "<li><b>Numeric Misread (All Provinces Found, Sum Mismatch):</b> Compare <b>Step 3 Source Evidence</b> against extracted numbers. If new parenthetical notes or symbols appear next to a number, add a Regex normalization rule to <code>clean_overview</code>.</li>"
            )
        elif "5" in failed_checks:
            guidance_items.append(
                "<li><b>Province Count Mismatch:</b> Verify whether <code>totals.affected_provinces</code> was misread or if a zero-case province was omitted.</li>"
            )
        if "6" in failed_checks:
            guidance_items.append(
                "<li><b>Geographic / Canonical Mismatch:</b> A country name leaked into <code>provinces</code> or an unrecognized province name was extracted. Update <code>EXPECTED_DRC_PROVINCES</code> or <code>normalize_province_key</code>.</li>"
            )

        if not guidance_items:
            guidance_items.append("<li>Review <b>Step 3 Source Evidence</b> and <b>Step 4 Diagnostic Detail</b> to isolate the anomaly.</li>")

        guidance_html = "<ul style='margin: 8px 0 0 20px; padding: 0;'>" + "".join(guidance_items) + "</ul>"
        banner_html = f"""
        <div class="alert-box">
            <b>Audit Failed ({passed_count}/{total_checks} Passed):</b> One or more automated quality checks failed.
            <div style="margin-top: 8px;"><b>Recommended Fix Action:</b>{guidance_html}</div>
        </div>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>DRC Ebola Pipeline Audit Report</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 24px; background: #f8f9fa; color: #212529; }}
  h1 {{ color: #1a365d; border-bottom: 2px solid #1a365d; padding-bottom: 8px; }}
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
  <h1>DRC Ebola AI Extraction & Pipeline Audit Report</h1>
  {banner_html}
  <p class="meta">Generated: {timestamp} | Model: <b>{telemetry['model']}</b> | Latency: <b>{telemetry['elapsed_sec']}s</b> | QA Score: <b>{passed_count}/{total_checks} Passed</b></p>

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
    <h2>Step 3: Extracted Provinces, Deterministic Status & Source Evidence</h2>
    <table>
      <thead>
        <tr>
          <th style="width:14%;">Province</th>
          <th style="width:10%; text-align:right;">New Cases</th>
          <th style="width:18%;">Severity Tier</th>
          <th style="width:24%;">Response Priority</th>
          <th style="width:34%;">Source Evidence (Original Text Context)</th>
        </tr>
      </thead>
      <tbody>
        {prov_rows_html if prov_rows_html else "<tr><td colspan='5'>No provinces extracted.</td></tr>"}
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
</body>
</html>
"""

    out_file = "ebola_drc_audit_report.html"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html_content)
    webbrowser.open(os.path.abspath(out_file))
    print(f"Audit report saved to '{out_file}' and opened in browser.")


# ==========================================
# Main Execution
# ==========================================
if __name__ == "__main__":
    report_data = step1_fetch_who_report()
    prompt_str, cleaned_text, llm_telemetry = step2_ai_extraction_with_debug(report_data)
    qa_results, enriched_provinces = step3_qa_and_enrichment(report_data, llm_telemetry)
    step4_generate_audit_html(report_data, prompt_str, cleaned_text, llm_telemetry, qa_results, enriched_provinces)