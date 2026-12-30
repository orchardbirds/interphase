# `interphase`

**Coupled chemo-mechanical, electronic passivation, and dual-stable coating screening for solid-state battery interfaces — local-first, fast on Apple Silicon & consumer laptops.**

[![CI](https://github.com/orchardbirds/interphase/actions/workflows/ci.yml/badge.svg)](https://github.com/orchardbirds/interphase/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Why `interphase`?

Standard computational interface screening (`pymatgen` `InterfacialReactivity`) evaluates a single number—peak bulk reaction energy $\Delta E_{\text{rxn}}$—for pairs already stored in Materials Project. In real all-solid-state batteries (ASSBs), **$\Delta E_{\text{rxn}}$ alone frequently misclassifies working vs. failing cells**:

- **Self-passivating SEIs look "unstable" thermodynamically:** $\text{Li} \mid \text{Li}_6\text{PS}_5\text{Cl}$ ($\Delta E_{\text{rxn}} \approx -520\text{ meV/atom}$) and $\text{Li} \mid \text{LiPON}$ ($\approx -324\text{ meV/atom}$) decompose into **electronically insulating** products ($\text{Li}_2\text{S} + \text{Li}_3\text{P} + \text{LiCl}$, 0% metal) that self-passivate.
- **Peak-kink screening misses metallic MIEC failure:** At $\text{Li} \mid \text{LGPS}$ and $\text{Li} \mid \text{LATP}$, per-atom normalization shifts the single deepest kink slightly away from Li-rich metallic reduction phases ($\text{Li}_{15}\text{Ge}_4$, $\text{TiP}$). Scanning the **full stratified tie-line** catches metallic mixed ionic-electronic conductors (MIECs) that cause runaway degradation.
- **Coatings must pass four coupled tests simultaneously:** dual chemical stability against *both* Electrode and SSE, electronic blocking ($E_g$), fast $\text{Li}^+/\text{Na}^+$ migration ($E_a$), and non-prohibitive raw elemental cost.

`interphase` unifies all of these into a zero-infrastructure (**DuckDB + Parquet**, no MongoDB/SLURM) Python library and CLI.

---

## Experimental Validation Benchmark (24 Literature Pairs)

Run `uv run interphase benchmark` to reproduce the built-in 24-pair peer-reviewed experimental benchmark (Li-ion & Na-ion oxides, sulfides, halides, nitrides, and anti-perovskites):

| Metric | Naive Thermodynamics ($\lvert\Delta E_{\text{rxn}}\rvert$ only) | Coupled `interphase` Engine |
| :--- | :---: | :---: |
| **3-Class Accuracy** (`stable` / `passivating` / `unstable`) | 66.7% | **91.7%** |
| **Macro-F1** | 0.524 | **0.922** |
| **Binary Viable-vs-Unstable Accuracy** | 66.7% | **91.7%** |

---

## Live Apple Silicon (M3) CHGNet + OBELiX Benchmark

Measured locally on a 16 GB Apple Silicon MacBook Air (`macOS-15.3-arm64`, PyTorch 2.16, CHGNet v0.3.0 CPU) over 8 ordered experimental CIF structures ingested directly from **OBELiX** (`NRC-Mila/OBELiX`, 526 experimental electrolytes / 257 CIFs cached in DuckDB):

- **CHGNet load time:** `0.04 s`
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

Reproduce with `uv run python scripts/benchmark_chgnet_m3.py` (full JSON results in [`benchmarks/m3_chgnet_results.json`](benchmarks/m3_chgnet_results.json)).

---

## Installation

```bash
uv sync --extra dev

# Optional extras:
# uv sync --extra mp          # Live Materials Project syncing (mp-api)
# uv sync --extra obelix      # OBELiX experimental SSE dataset (obelix-data)
# uv sync --extra mlip        # Universal MLIPs (chgnet)
# uv sync --extra mace        # MACE universal MLIP (mace-torch)
# uv sync --extra transport   # 3D BVSE ion migration landscapes (bvlain)
```

---

## Quick Start (CLI)

```bash
# 1. Screen a single solid-state interface pair
uv run interphase screen Li Li6PS5Cl
uv run interphase screen Li LGPS
uv run interphase screen LiCoO2 Li6PS5Cl

# 2. Recommend dual-stable, ion-conducting coatings for a reactive pair
uv run interphase coat LiCoO2 Li6PS5Cl --top 8
uv run interphase coat Li LGPS --max-cost 50 --exclude Ta,Ge

# 3. Run the 24-pair experimental validation benchmark
uv run interphase benchmark

# 4. Screen full Electrode x SSE matrix (Li or Na)
uv run interphase matrix --ion Li
uv run interphase matrix --ion Na

# 5. Generate a self-contained interactive HTML dashboard
uv run interphase report --out reports/interphase_report.html

# 6. Import OBELiX experimental electrolytes + CIFs into DuckDB
uv run interphase import-obelix --db .interphase_cache/battery_phases.duckdb

# 7. Screen a novel CIF candidate (with optional MLIP backend)
uv run interphase check-cif candidate.cif --ion Li --hf -1.95
# uv run interphase check-cif candidate.cif --ion Li --mlip chgnet

# 8. Sync live Materials Project chemical systems (and all sub-systems) into DuckDB
MP_API_KEY=... uv run interphase sync --chemsys Li-P-S-Cl --db .interphase_cache/phases.duckdb
```

---

## Python API

```python
from interphase import CoatingRecommender, InterphaseScreener, run_experimental_benchmark

screener = InterphaseScreener()

# Coupled screening separates passivating SEI from MIEC failure
lpscl = screener.screen_pair("Li", "Li6PS5Cl")
print(lpscl.regime, lpscl.compatibility_score, lpscl.passivation.metallic_volume_fraction)

lgps = screener.screen_pair("Li", "LGPS")
print(lgps.regime, lgps.passivation.metallic_phases)  # MIEC_DEGRADATION ['Li15Ge4']

# Dual-stable coating search
coatings = CoatingRecommender().recommend("LiCoO2", "Li6PS5Cl", top_k=5)
for c in coatings:
    print(c.coating_name, c.viability_score, c.pareto_optimal, c.rationale)

# Experimental validation benchmark
bench = run_experimental_benchmark()
print(f"Naive accuracy: {bench.naive_accuracy:.1%} -> Coupled: {bench.coupled_accuracy:.1%}")
```

---

## Citation & JOSS Paper

A JOSS-formatted software manuscript is included in [`paper/paper.md`](paper/paper.md) and [`paper/paper.bib`](paper/paper.bib).

## Development

```bash
uv run pytest -v
uv run ruff check src tests scripts
uv run python -m build
```
