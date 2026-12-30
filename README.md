# `interphase`

**Coupled chemo-mechanical, electronic passivation, ionic-blocking, voltage-sweep, air/$\text{H}_2\text{S}$, and dual-stable coating screening for solid-state battery interfaces — local-first, backed by the full 190,000+ Materials Project DFT hull, and fast on Apple Silicon.**

[![CI](https://github.com/orchardbirds/interphase/actions/workflows/ci.yml/badge.svg)](https://github.com/orchardbirds/interphase/actions/workflows/ci.yml)
[![Interactive Web App](https://img.shields.io/badge/Web%20App-Live%20Explorer-2dd4bf.svg)](https://orchardbirds.github.io/interphase/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **Try the zero-install interactive explorer in your browser:** [https://orchardbirds.github.io/interphase/](https://orchardbirds.github.io/interphase/) (pre-computed on the full **190,247-phase Materials Project 2026-09-28 DFT hull**).

---

## Why `interphase`?

Standard computational interface screening (`pymatgen` `InterfacialReactivity`) evaluates a single number—peak bulk reaction energy $\Delta E_{\text{rxn}}$—in isolation. In real all-solid-state batteries (ASSBs), **$\Delta E_{\text{rxn}}$ alone frequently misclassifies working vs. failing cells**:

- **Self-passivating SEIs look "unstable" thermodynamically:** $\text{Li} \mid \text{Li}_6\text{PS}_5\text{Cl}$ ($\Delta E_{\text{rxn}} = -614\text{ meV/atom}$ on the full MP hull) and $\text{Li} \mid \text{LiPON}$ ($-401\text{ meV/atom}$) decompose into **electronically insulating, $\text{Li}^+$-conducting** interphases ($\text{Li}_2\text{S} + \text{Li}_3\text{P} + \text{LiCl}$, 0% metal) that self-passivate.
- **Peak-kink screening misses metallic MIEC failure:** At $\text{Li} \mid \text{LGPS}$ and $\text{Li} \mid \text{LATP}$, per-atom normalization shifts the single deepest kink slightly away from Li-rich metallic reduction phases ($\text{Li}_{15}\text{Ge}_4$, $\text{TiP}$). Scanning the **full stratified tie-line** catches metallic mixed ionic-electronic conductors (MIECs) that cause runaway degradation.
- **Real cell engineering needs five more checks:** ion-blocking vs. ion-conducting SEIs, high-voltage cathode oxidation sweeps (`2.5–4.6 V`), dry-room / moisture $\text{H}_2\text{S}$ gas hazards, co-sintering temperature $\Delta G(T)$, and dual-stable protective coating search.

`interphase` unifies all of these into a zero-infrastructure (**DuckDB + Parquet**, no MongoDB/SLURM) Python library, CLI, and interactive web app.

---

## Experimental Validation Benchmark (24 Literature Pairs)

Validated on **both** the built-in offline dataset and the **full 190,247-phase Materials Project 2026-09-28 DFT convex hull** (streamed directly from AWS Open Data with **zero API key** via `interphase download-db` and evaluated in **1.5 seconds** on a laptop):

| Phase Database | Method | 3-Class Accuracy (`stable` / `passivating` / `unstable`) | Macro-F1 | Binary Viable-vs-Unstable Accuracy |
| :--- | :--- | :---: | :---: | :---: |
| **Full MP 2026-09-28 DFT Hull (190,247 phases)** | Naive $\lvert\Delta E_{\text{rxn}}\rvert$ only | 58.3% | 0.444 | 58.3% |
| **Full MP 2026-09-28 DFT Hull (190,247 phases)** | **Coupled `interphase` engine** | **91.7%** | **0.911** | **95.8%** |
| Built-in Curated Reference (offline) | Naive $\lvert\Delta E_{\text{rxn}}\rvert$ only | 66.7% | 0.524 | 66.7% |
| Built-in Curated Reference (offline) | **Coupled `interphase` engine** | **91.7%** | **0.922** | **91.7%** |

---

## Live Apple Silicon (M3) CHGNet + OBELiX Benchmark

Measured locally on a 16 GB Apple Silicon MacBook Air (`macOS-15.3-arm64`, PyTorch 2.16, CHGNet v0.3.0 CPU) over 8 ordered experimental CIF structures ingested from **OBELiX** (`NRC-Mila/OBELiX`, 526 experimental electrolytes / 257 CIFs cached in DuckDB):

- **CHGNet load time:** `0.04 s` · **Single-point:** `14.3–47.1 ms` (`1.12 ms/atom` for 42-atom $\text{Li}_7\text{P}_3\text{S}_{11}$)
- **Live Ridge CHGNet → MP $\Delta H_f$ calibration RMSE:** **`15.6 meV/atom`** (12 reference phases)
- **End-to-end runtime (relaxation + bulk modulus + calibration + Li/LCO screening for 8 CIFs):** **`11 s` total**

| OBELiX ID | Formula | Atoms | SP (ms) | 35-Step BFGS (s) | CHGNet $B$ (GPa) | Calibrated $\Delta H_f$ (eV/at) | vs. Li Metal | vs. $\text{LiCoO}_2$ |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `obelix-4p7` | $\text{Li}_3\text{ClO}$ | 5 | 32.8 | 0.16 | 44.3 | -2.090 | Stable (100) | Stable (100) |
| `obelix-mdp` | $\text{Li}_7\text{P}_3\text{S}_{11}$ | 42 | 47.1 | 1.92 | 46.0 | -1.141 | Passivating SEI (58) | MIEC Fail (5) |
| `obelix-p81` | $\text{LiAlCl}_4$ | 24 | 31.6 | 1.22 | 36.4 | -2.002 | MIEC Fail (5) | MIEC Fail (21) |
| `obelix-0iv` | $\text{Li}_2\text{PS}_3$ | 12 | 26.9 | 0.29 | 51.1 | -1.147 | Passivating SEI (59) | MIEC Fail (5) |
| `obelix-b4c` | $\text{Li}_4\text{SiS}_4$ | 10 | 14.3 | 0.63 | 44.3 | -1.435 | MIEC Fail (5) | MIEC Fail (5) |
| `obelix-bv2` | $\text{LiYO}_2$ | 16 | 39.0 | 1.54 | 109.4 | -3.263 | Stable (100) | Stable (100) |

Reproduce with `uv run python scripts/benchmark_chgnet_m3.py` (raw JSON in [`benchmarks/m3_chgnet_results.json`](benchmarks/m3_chgnet_results.json)).

---

## Installation

```bash
uv sync --extra dev

# Optional extras:
# uv sync --extra mp          # Live Materials Project API syncing (mp-api)
# uv sync --extra obelix      # OBELiX experimental SSE dataset (obelix-data)
# uv sync --extra mlip        # Universal MLIPs (chgnet)
# uv sync --extra mace        # MACE universal MLIP (mace-torch)
# uv sync --extra transport   # 3D BVSE ion migration landscapes (bvlain)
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
