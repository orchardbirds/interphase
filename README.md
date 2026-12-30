# `interphase`

**Coupled chemo-mechanical, electronic passivation, ionic-blocking, voltage-sweep, air/H<sub>2</sub>S, and dual-stable coating screening for solid-state battery interfaces — local-first, backed by the full 190,000+ Materials Project DFT hull, and fast on Apple Silicon.**

[![CI](https://github.com/orchardbirds/interphase/actions/workflows/ci.yml/badge.svg)](https://github.com/orchardbirds/interphase/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/ssb-interphase.svg)](https://pypi.org/project/ssb-interphase/)
[![Interactive Web App](https://img.shields.io/badge/Web%20App-Live%20Explorer-2dd4bf.svg)](https://orchardbirds.github.io/interphase/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **Try the zero-install interactive explorer in your browser:** [https://orchardbirds.github.io/interphase/](https://orchardbirds.github.io/interphase/) (pre-computed on the full **190,247-phase Materials Project 2026-09-28 DFT hull**).

---

## Why `interphase`?

Standard computational interface screening (`pymatgen` `InterfacialReactivity`) evaluates a single number—peak bulk reaction energy ΔE<sub>rxn</sub>—in isolation. In real all-solid-state batteries (ASSBs), **ΔE<sub>rxn</sub> alone frequently misclassifies working vs. failing cells**:

- **Self-passivating SEIs look "unstable" thermodynamically:** Li | Li<sub>6</sub>PS<sub>5</sub>Cl (ΔE<sub>rxn</sub> = −614 meV/atom on the full MP hull) and Li | LiPON (−401 meV/atom) decompose into **electronically insulating, Li<sup>+</sup>-conducting** interphases (Li<sub>2</sub>S + Li<sub>3</sub>P + LiCl, 0% metal) that self-passivate.
- **Peak-kink screening misses metallic MIEC failure:** At Li | LGPS and Li | LATP, per-atom normalization shifts the single deepest kink slightly away from Li-rich metallic reduction phases (Li<sub>15</sub>Ge<sub>4</sub>, TiP). Scanning the **full stratified tie-line** catches metallic mixed ionic-electronic conductors (MIECs) that cause runaway degradation.
- **Real cell engineering needs five more checks:** ion-blocking vs. ion-conducting SEIs, high-voltage cathode oxidation sweeps (`2.5–4.6 V`), dry-room / moisture H<sub>2</sub>S gas hazards, co-sintering temperature ΔG(T), and dual-stable protective coating search.

`interphase` unifies all of these into a zero-infrastructure (**DuckDB + Parquet**, no MongoDB/SLURM) Python library, CLI, and interactive web app.

---

## Experimental Validation Benchmark (24 Literature Pairs)

Validated on **both** the built-in offline dataset and the **full 190,247-phase Materials Project 2026-09-28 DFT convex hull** (streamed directly from AWS Open Data with **zero API key** via `interphase download-db` and evaluated in **1.5 seconds** on a laptop):

| Phase Database | Method | 3-Class Accuracy (`stable` / `passivating` / `unstable`) | Macro-F1 | Binary Viable-vs-Unstable Accuracy |
| :--- | :--- | :---: | :---: | :---: |
| **Full MP 2026-09-28 DFT Hull (190,247 phases)** | Naive \|ΔE<sub>rxn</sub>\| only | 58.3% | 0.444 | 58.3% |
| **Full MP 2026-09-28 DFT Hull (190,247 phases)** | **Coupled `interphase` engine** | **91.7%** | **0.911** | **95.8%** |
| Built-in Curated Reference (offline) | Naive \|ΔE<sub>rxn</sub>\| only | 66.7% | 0.524 | 66.7% |
| Built-in Curated Reference (offline) | **Coupled `interphase` engine** | **91.7%** | **0.922** | **91.7%** |

---

## Live Apple Silicon (M3) CHGNet + OBELiX Benchmark

Measured locally on a 16 GB Apple Silicon MacBook Air (`macOS-15.3-arm64`, PyTorch 2.16, CHGNet v0.3.0 CPU) over 8 ordered experimental CIF structures ingested from **OBELiX** (`NRC-Mila/OBELiX`, 526 experimental electrolytes / 257 CIFs cached in DuckDB):

- **CHGNet load time:** `0.04 s` · **Single-point:** `14.3–47.1 ms` (`1.12 ms/atom` for 42-atom Li<sub>7</sub>P<sub>3</sub>S<sub>11</sub>)
- **Live Ridge CHGNet → MP ΔH<sub>f</sub> calibration RMSE:** **`15.6 meV/atom`** (12 reference phases)
- **End-to-end runtime (relaxation + bulk modulus + calibration + Li/LCO screening for 8 CIFs):** **`11 s` total**

| OBELiX ID | Formula | Atoms | SP (ms) | 35-Step BFGS (s) | CHGNet B (GPa) | Calibrated ΔH<sub>f</sub> (eV/at) | vs. Li Metal | vs. LiCoO<sub>2</sub> |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `obelix-4p7` | Li<sub>3</sub>ClO | 5 | 32.8 | 0.16 | 44.3 | -2.090 | Stable (100) | Stable (100) |
| `obelix-mdp` | Li<sub>7</sub>P<sub>3</sub>S<sub>11</sub> | 42 | 47.1 | 1.92 | 46.0 | -1.141 | Passivating SEI (58) | MIEC Fail (5) |
| `obelix-p81` | LiAlCl<sub>4</sub> | 24 | 31.6 | 1.22 | 36.4 | -2.002 | MIEC Fail (5) | MIEC Fail (21) |
| `obelix-0iv` | Li<sub>2</sub>PS<sub>3</sub> | 12 | 26.9 | 0.29 | 51.1 | -1.147 | Passivating SEI (59) | MIEC Fail (5) |
| `obelix-b4c` | Li<sub>4</sub>SiS<sub>4</sub> | 10 | 14.3 | 0.63 | 44.3 | -1.435 | MIEC Fail (5) | MIEC Fail (5) |
| `obelix-bv2` | LiYO<sub>2</sub> | 16 | 39.0 | 1.54 | 109.4 | -3.263 | Stable (100) | Stable (100) |

Reproduce with `uv run python scripts/benchmark_chgnet_m3.py` (raw JSON in [`benchmarks/m3_chgnet_results.json`](benchmarks/m3_chgnet_results.json)).

---

## End-to-End Screening Case Studies (190k MP Hull + OBELiX)

To test `ssb-interphase` in a realistic blind screening workflow, we ran three campaigns (`uv run python scripts/run_discovery_campaigns.py`, **3.5 min total** on a 16 GB MacBook Air) across the full 190,247-phase Materials Project hull and 526 OBELiX electrolytes—full tables in [`discovery/DISCOVERY_REPORT.md`](discovery/DISCOVERY_REPORT.md) and Tab 7 of the [live web explorer](https://orchardbirds.github.io/interphase/).

**Independent literature recovery & structural triage:** Without hard-coding any target formulas, the pipeline independently recovered cutting-edge candidates highlighted in recent battery literature—such as **Li<sub>2</sub>Al(BO<sub>2</sub>)<sub>5</sub>** (a low-reactivity borate coating identified in high-throughput DFT screening) and **Na<sub>3</sub>SO<sub>4</sub>F** (an emerging earth-abundant Na solid electrolyte)—while catching a critical 3D structural pitfall in crystalline **BaLi(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>** (0D isolated Li<sup>+</sup> sites despite high 4.79 V oxidative stability):

| Material | MP ID | vs. LiCoO<sub>2</sub> | vs. LiNiO<sub>2</sub> | vs. Li<sub>6</sub>PS<sub>5</sub>Cl | Ox Limit | Raw Cost | Air Grade | 3D Crystal + CHGNet Check |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| **Li<sub>2</sub>Al(BO<sub>2</sub>)<sub>5</sub>** *(Screen Hit)* | `mp-aaabfsfx` | -30.0 meV | -47.1 meV | **-3.1 meV** | 4.01 V | **$9/kg** | `ambient_stable` | **3D Li<sup>+</sup> percolation**, B = 149.7 GPa, no MIEC onset to 4.6 V |
| **BaLi(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>** *(Screen Hit)* | `mp-aaaabads` | -30.0 meV | -44.0 meV | **-37.5 meV** | **4.79 V** | **$6/kg** | `ambient_stable` | **0D isolated Li sites** (B = 162.7 GPa) → amorphous nanocoating only |
| LiNbO<sub>3</sub> *(Benchmark)* | MP | 0.0 meV | -41.6 meV | -163.6 meV | 3.86 V | $39/kg | `dry_room_required` | MIEC onset at **3.0 V** vs. Li<sub>6</sub>PS<sub>5</sub>Cl |
| LiTaO<sub>3</sub> *(Benchmark)* | MP | 0.0 meV | -39.1 meV | -90.3 meV | 3.91 V | $248/kg | `dry_room_required` | High critical-mineral cost |
| Li<sub>3</sub>PO<sub>4</sub> *(Benchmark)* | MP | 0.0 meV | -28.3 meV | -82.9 meV | 4.19 V | $18/kg | `ambient_stable` | Benchmark phosphate coating |

- **Campaign B (OBELiX Full-Stack Audit):** Among 20 exact MP-matched stoichiometric fast OBELiX conductors (`>= 1e-5 S/cm`), **50%** fail against Li metal via MIEC degradation and **30%** carry toxic H<sub>2</sub>S hydrolysis risk (`0/20` simultaneously achieve fast conduction, ambient stability, and bare Li + LCO compatibility).
- **Campaign C (Earth-Abundant Na-Ion Screening):** Screened 248 MP Na insulators (`<$30/kg`), surfacing **87** dual-stable Na-metal + NaCoO<sub>2</sub> candidates and **35** NaCoO<sub>2</sub> | Na<sub>3</sub>PS<sub>4</sub> coatings—independently recovering 3D-percolating, CHGNet-validated **Na<sub>3</sub>SO<sub>4</sub>F** (`mp-aaabfwta`, `$1.74/kg`, `ambient_stable`, `4.11 V` ox, B = 87.5 GPa), **Na<sub>2</sub>MgSiO<sub>4</sub>** (`mp-aaaaajmk`, `$2/kg`, `0.0 meV` vs. both Na & NaCoO<sub>2</sub>, B = 120.7 GPa), and **NaMgF<sub>3</sub>** (`mp-aaaaaejr`, `0.0–5.99 V` window, `$4.33/kg`, B = 97.0 GPa).

---

## Installation

```bash
pip install ssb-interphase
# or with uv:
# uv add ssb-interphase

# Optional extras:
# pip install "ssb-interphase[mp]"        # Live Materials Project API syncing (mp-api)
# pip install "ssb-interphase[obelix]"    # OBELiX experimental SSE dataset (obelix-data)
# pip install "ssb-interphase[mlip]"      # Universal MLIPs (chgnet)
# pip install "ssb-interphase[mace]"      # MACE universal MLIP (mace-torch)
# pip install "ssb-interphase[transport]" # 3D BVSE ion migration landscapes (bvlain)
```

From source:

```bash
uv sync --extra dev
```

---

## Quick Start (CLI)

```bash
# 0. One-command full Materials Project DFT hull download (190k+ phases, zero API key!)
uv run interphase download-db --db .interphase_cache/mp_full_hull.duckdb

# 1. Screen an Electrode | SSE pair (with optional co-sintering temperature -T in K)
uv run interphase screen Li Li6PS5Cl --db .interphase_cache/mp_full_hull.duckdb
uv run interphase screen LiCoO2 LLZO --temp 1000 --db .interphase_cache/mp_full_hull.duckdb

# 2. Sweep cathode voltage (2.5 V -> 4.6 V) to detect MIEC & gas evolution onsets
uv run interphase sweep-voltage LiCoO2 Li3InCl6 --vmin 2.5 --vmax 4.6 --db .interphase_cache/mp_full_hull.duckdb

# 3. Screen air/moisture (H2O, CO2, O2) stability and toxic H2S/HCl hazards
uv run interphase air-check Li6PS5Cl --db .interphase_cache/mp_full_hull.duckdb
uv run interphase air-check LLZO --db .interphase_cache/mp_full_hull.duckdb

# 4. Recommend dual-stable, ion-conducting protective coatings (Pareto ranked)
uv run interphase coat LiCoO2 Li6PS5Cl --top 8 --max-cost 50 --exclude Ta,Ge

# 5. Run the 24-pair experimental benchmark (offline or against the 190k MP hull)
uv run interphase benchmark --db .interphase_cache/mp_full_hull.duckdb

# 6. Import OBELiX experimental electrolytes + CIFs into DuckDB
uv run interphase import-obelix --db .interphase_cache/battery_phases.duckdb

# 7. Launch the interactive web app + live JSON API locally in your browser
uv run interphase serve --port 8080 --db .interphase_cache/mp_full_hull.duckdb
```

---

## Python API

```python
from interphase import (
    CoatingRecommender,
    InterphaseScreener,
    PhaseStore,
    download_mp_opendata_hull,
    evaluate_air_stability,
    run_experimental_benchmark,
)

# Use built-in offline reference or download full 190k+ MP DFT hull (zero API key)
store = PhaseStore(".interphase_cache/mp_full_hull.duckdb")
# download_mp_opendata_hull(store)

screener = InterphaseScreener(store)
lpscl = screener.screen_pair("Li", "Li6PS5Cl")
print(lpscl.regime, lpscl.passivation.ionic_resistance_class)  # PASSIVATING_SEI, low

sweep = screener.sweep_voltage("LiCoO2", "Li3InCl6", vmin_v=2.5, vmax_v=4.6)
print("Safe upper V:", sweep.safe_upper_voltage_v, "Gas onset:", sweep.gas_evolution_onset_v)

air = evaluate_air_stability(store, "Li6PS5Cl")
print(air.dry_room_grade, "H2S hazard:", air.h2s_gas_risk)  # toxic_h2s_hazard, True

coatings = CoatingRecommender(store).recommend("LiCoO2", "Li6PS5Cl", top_k=5)
for c in coatings:
    print(c.coating_name, c.viability_score, c.pareto_optimal)
```

---

## Citation & JOSS Paper

A JOSS-formatted software manuscript is included in [`paper/paper.md`](paper/paper.md) and [`paper/paper.bib`](paper/paper.bib).

## Development

```bash
uv run pytest -v
uv run ruff check src tests scripts
uv build
```
