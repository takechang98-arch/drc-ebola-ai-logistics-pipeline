# DRC Ebola Epidemiological & Logistics Pipeline (Fail-Closed Local AI)

An automated, zero-hallucination data extraction, quality-auditing, and geospatial logistics mapping pipeline for Democratic Republic of the Congo (DRC) Ebola (Bundibugyo virus) outbreaks.

Powered by a lightweight local 3B-parameter LLM (`qwen2.5:3b` via Ollama) paired with deterministic Python verification gates, this pipeline transforms unstructured World Health Organization (WHO) Disease Outbreak News (DON) reports into actionable provincial logistics plans and interactive maps—while strictly blocking unverified outputs via a **Fail-Closed architecture**.

## Live Interactive Demos (GitHub Pages)

- **Interactive Logistics Map (`ebola_drc_logistics_map.html`):** [View Live Map](https://takechang98-arch.github.io/drc-ebola-ai-logistics-pipeline/samples/ebola_drc_logistics_map.html)
- **Automated 7-Point QA Audit Report (`ebola_drc_audit_report.html`):** [View Live Audit Report](https://takechang98-arch.github.io/drc-ebola-ai-logistics-pipeline/samples/ebola_drc_audit_report.html)
---

## Key Architectural Highlights

1. **Fail-Closed Routing (`ebola_drc_logistics.py`)**
   - **On 100% QA Pass:** Automatically generates an interactive Plotly geospatial map (`ebola_drc_logistics_map.html`) and a structured supply-chain plan (`drc_ebola_logistics_plan.csv`).
   - **On Any QA Failure:** Completely blocks map generation (no silent auto-fill of missing provinces) and opens an HTML diagnostic audit report (`ebola_drc_audit_report.html`) with automated root-cause guidance.
2. **Small-LLM Optimization (3B Parameter Tuning)**
   - **Deterministic Pre-processing:** Strips parenthetical percentage noise (e.g., `(13% decrease)`) and normalizes spelled-out numbers (`four` → `4`) prior to inference to prevent 3B attention drift.
   - **Tail-Anchor Prompting:** Retains `[WHO Advice]` at the prompt boundary as a recency-bias anchor, preventing the model from dropping zero-case provincial sentences at the end of the narrative.
   - **Canonical Normalization:** Deterministically strips accidental LLM prefixes/suffixes (e.g., `ProvinceIturi` → `Ituri`) and harmonizes hyphens/accents (`Haut-Uélé`, `Bas-Uélé`).
3. **7-Point Automated Quality Assurance (QA) Gate**
   - Validates JSON integrity, token completion (`done_reason == "stop"`), reasoning trace population, zero schema placeholder leakage, strict province completeness (active + zero-case provinces), geographic coordinate integrity, and arithmetic reconciliation against national totals.
4. **Sentence- & Clause-Aware Source Evidence Extraction**
   - Extracts exact, isolated evidence snippets from the original WHO text for each province—preventing cross-province text bleeding—to enable rapid human-in-the-loop verification.

---

## Repository Structure

```text
├── ebola_drc_logistics.py          # Production pipeline (Fail-Closed: Map/CSV on PASS, Audit HTML on FAIL)
├── ebola_drc_audit.py              # Standalone QA & diagnostic sandbox (always outputs full telemetry & audit HTML)
├── requirements.txt                # Python dependencies
├── README.md                       # Project documentation
└── samples/                        # Pre-generated sample outputs (viewable directly in browser)
    ├── ebola_drc_logistics_map.html
    ├── ebola_drc_audit_report.html
    └── drc_ebola_logistics_plan.csv
```

---

## Quick Start

### 1. Prerequisites
- Python 3.10+
- [Ollama](https://ollama.com/) installed and running locally with `qwen2.5:3b`:
  ```bash
  ollama pull qwen2.5:3b
  ```

### 2. Installation
```bash
pip install -r requirements.txt
```

### 3. Execution
- **Run Production Pipeline (Fail-Closed):**
  ```bash
  python ebola_drc_logistics.py
  ```
  *Generates and opens `ebola_drc_logistics_map.html` + `drc_ebola_logistics_plan.csv` if all 7 QA checks pass; otherwise blocks output and opens `ebola_drc_audit_report.html`.*

- **Run Standalone Diagnostic & Audit Sandbox:**
  ```bash
  python ebola_drc_audit.py
  ```
  *Always generates `ebola_drc_audit_report.html` with full LLM telemetry, reasoning traces, and highlighted source evidence snippets.*

---

## Future Roadmap

1. **Model Scaling & Hardware Upgrade**
   - Migrate inference from the CPU-constrained 3B model (`qwen2.5:3b`) to higher-parameter local models (e.g., 14B–32B class) on dedicated GPU hardware. This will reduce reliance on aggressive regex pre-processing, handle complex multi-country epidemiological narratives natively, and support multi-report longitudinal trend extraction.
2. **Supply Chain Data & AI Synthesis**
   - Replace the current rule-based `supply_kits` estimation with real operational datasets—integrating warehouse stock levels, cold-chain capacities, lead times, and regional hub constraints—to enable AI-assisted bottleneck analysis and dynamic medical supply allocation.
3. **High-Precision Choropleth & GeoJSON Mapping**
   - Upgrade from centroid-based proportional bubble markers (`px.scatter_map`) to official administrative boundary polygons (`px.choropleth_map` using DRC provincial/health-zone GeoJSON shapefiles), achieving WHO-dashboard-grade spatial clarity with color-coded intensity shading and border highlighting.
