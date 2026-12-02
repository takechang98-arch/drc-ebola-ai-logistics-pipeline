# DRC Ebola Epidemiological & Logistics Pipeline (Fail-Closed Local AI)

An automated, zero-hallucination data extraction, quality-auditing, and geospatial supply-chain mapping pipeline for Democratic Republic of the Congo (DRC) Ebola (Bundibugyo virus) outbreaks.

Powered by a lightweight local 3B-parameter LLM (`qwen2.5:3b` via Ollama) paired with deterministic Python verification gates, this pipeline transforms unstructured World Health Organization (WHO) Disease Outbreak News (DON) reports, HDX displacement datasets (IOM DTM), and local warehouse stock tables into actionable provincial logistics plans and interactive choropleth maps—while strictly blocking unverified outputs via a **Fail-Closed** architecture.

## Live Interactive Demos (GitHub Pages)
- **Interactive Choropleth & Supply Chain Map (`ebola_drc_logistics_map.html`):** [View Live Map](https://takechang98-arch.github.io/drc-ebola-ai-logistics-pipeline/samples/ebola_drc_logistics_map.html)
- **Automated 8-Point QA & Segmented Alert Audit Report (`ebola_drc_audit_report.html`):** [View Live Audit Report](https://takechang98-arch.github.io/drc-ebola-ai-logistics-pipeline/samples/ebola_drc_audit_report.html)

---

## Key Architectural Highlights

### 1. Fail-Closed Routing & Dual Audit Transparency (`ebola_drc_logistics.py`)
- **On 100% QA Pass:** Generates an interactive 26-province Plotly choropleth map (`ebola_drc_logistics_map.html`), a structured supply-chain dispatch plan (`drc_ebola_logistics_plan.csv`), and opens both the geospatial map and the full diagnostic audit trail (`ebola_drc_audit_report.html`).
- **On Any QA Failure:** Completely blocks map and CSV generation (zero silent auto-fill of missing provinces) and opens the HTML audit report with automated root-cause guidance.

### 2. Multi-Source Supply Chain Synthesis (HDX IOM DTM + Warehouse Inventory)
- **Automated HDX Displacement Sync:** Automatically fetches and caches Admin-1 Internally Displaced Persons (IDP) population data from the Humanitarian Data Exchange (HDX IOM DTM API) with a 7-day cache lifecycle and offline fallback.
- **Deterministic Cross-Reference & Bottleneck Logic:**
  1. **Province-to-Hub Mapping:** Maps each extracted DRC province to its designated regional logistics hub via `PROVINCE_METADATA` (e.g., `Ituri` → `Bunia Hub`, `Sud Kivu` → `Bukavu Hub`).
  2. **Schema Normalization:** Normalizes column headers and data types from `hub_inventory.csv` (`current_stock_kits`, `lead_time_days`, `cold_chain_status`, `access_constraint`).
  3. **Demand & Deficit Calculation:** Computes required medical kits as `required_kits = max(1, (new_cases // 15) + (idp_count // 25000))` and evaluates `stock_deficit = required_kits - current_stock_kits`:
     - `stock_deficit > 0` → **`CRITICAL SHORTAGE`** (triggers segmented LLM dispatch alert)
     - `0 <= surplus < 5` → **`LOW BUFFER`**
     - `surplus >= 5` → **`ADEQUATE STOCK`**
  4. **Constraint Enrichment:** Attaches hub-level lead times, cold-chain status, and security/road access constraints to shortage records for dispatch briefing synthesis.
- **Inventory Freshness Auditing:** Tracks warehouse CSV release timestamps (UTC) and flags stale stock tables exceeding the 7-day operational threshold (`WARN` badge).

### 3. Segmented Single-Record LLM Dispatch Alerts (Zero Causal Conflation)
- **Row-Isolated Inference:** Invokes `qwen2.5:3b` individually per critical-shortage hub rather than passing multi-row tables, eliminating cross-hub data contamination.
- **Guardrailed Synthesis:** Enforces strict negative constraints (`NEVER use "due to", "because"`) so operational constraints (e.g., armed escorts vs. cold-chain capacity) are reported as parallel facts without hallucinated causal links, verified by a deterministic post-generation QA gate.

### 4. Small-LLM Optimization & 8-Point Automated QA Gate
- **3B Parameter Tuning:** Strips parenthetical percentage noise (`(13% decrease)`) and normalizes spelled-out numbers (`four` → `4`), anchors `[WHO Advice]` at the prompt tail to prevent zero-case omission, and canonicalizes province names (`Haut-Uélé`, `Bas-Uélé`, `Sud Kivu`).
- **8-Point Core QA Gate + Per-Hub Alert Audit:** Validates JSON integrity, token completion (`done_reason == "stop"`), reasoning trace population, zero placeholder leakage, strict province completeness, canonical geographic matching, national arithmetic reconciliation, warehouse data freshness, and per-hub alert accuracy.

---

## Repository Structure

```text
├── ebola_drc_logistics.py          # Unified production & audit pipeline (Fail-Closed)
├── data/
│   ├── geo/
│   │   └── geoBoundaries-COD-ADM1_simplified.geojson  # Simplified 26-province DRC administrative boundaries
│   └── logistics/
│       └── hub_inventory.csv       # Regional warehouse stock, lead time, cold-chain & access constraints
├── samples/                        # Pre-generated sample outputs (hosted on GitHub Pages)
│   ├── ebola_drc_logistics_map.html
│   ├── ebola_drc_audit_report.html
│   └── drc_ebola_logistics_plan.csv
├── requirements.txt                # Python dependencies (plotly<6.0.0, pandas, requests)
├── .gitignore                      # Excludes large HDX cache CSVs and runtime output artifacts
└── README.md                       # Project documentation
```

Note on Warehouse Data (hub_inventory.csv): Simulated regional warehouse stock, lead times, and operational constraints modeled on real DRC humanitarian logistics hubs (Bunia, Goma/Beni, Bukavu, etc.) to benchmark bottleneck detection and Fail-Closed audit gates.

---

## Quick Start

### 1. Prerequisites
- Python 3.10+
- [Ollama](https://ollama.com/) installed and running locally with `qwen2.5:3b`:
  ```bash
  ollama pull qwen2.5:3b
  ```

### 2. Installation & Execution
```bash
git clone https://github.com/takechang98-arch/drc-ebola-ai-logistics-pipeline.git
cd drc-ebola-ai-logistics-pipeline
pip install -r requirements.txt
python ebola_drc_logistics.py
```

---

## Future Roadmap

1. **Dynamic Demand & Safety Stock Modeling**
   - Upgrading the safety stock calculation formula by incorporating fluctuation trends (`% increase/decrease`) from WHO reports and hub-specific lead times (applying epidemiological and inventory forecasting methodologies from DrivenData).
2. **Multi-Layer HDX Crisis Integration**
   - Automated synchronization of data from the Humanitarian Data Exchange (HDX)—including the operational status of Ebola Treatment Centers (ETCs) and security/conflict event data (from ACLED/UCDP)—along with dynamic assessment of access constraints.
3. **Health Zone / Admin-2 Granularity**
   - High-resolution mapping and visualization of logistics routes, shifting from a province-level (Admin-1) to a health zone-level (Admin-2) scale.
4. **Model Scaling & Hardware Upgrade**
   - Migrate inference from the CPU-constrained 3B model (`qwen2.5:3b`) to higher-parameter local models (e.g., 14B–32B class) on dedicated GPU hardware. This will reduce reliance on aggressive regex pre-processing, handle complex multi-country epidemiological narratives natively, and support multi-report longitudinal trend extraction.
