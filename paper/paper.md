---
title: 'interphase: Coupled chemo-mechanical, electronic passivation, and coating screening for solid-state battery interfaces'
tags:
  - Python
  - materials science
  - solid-state batteries
  - high-throughput screening
  - machine learning interatomic potentials
  - electrochemistry
authors:
  - name: Interphase Contributors
    affiliation: 1
affiliations:
  - name: Independent Computational Materials Research
    index: 1
date: 30 December 2026
bibliography: paper.bib
---

# Summary

`interphase` is an open-source, local-first Python library and command-line tool for high-throughput
compatibility screening of solid-state battery (SSB) electrode–electrolyte interfaces and
protective buffer coatings. Built on `pymatgen` [@ong2013pymatgen], `ASE` [@larsen2017ase], and an
embedded `DuckDB` phase store, `interphase` replaces heavy cluster-only screening stacks with a
reproducible, coupled physics engine that runs in seconds on consumer laptops (including Apple
Silicon) while remaining compatible with universal machine learning interatomic potentials (MLIPs)
such as CHGNet [@deng2023chgnet], MACE [@batatia2022mace], and ORB, as well as live Materials
Project [@jain2013commentary] and OBELiX [@therrien2025obelix] experimental datasets.

# Statement of Need

All-solid-state lithium and sodium batteries frequently fail not because of bulk solid-electrolyte
limitations, but due to chemical, electronic, and mechanical degradation at solid–solid interfaces
[@janek2016solid; @banerjee2020interfaces]. Existing computational screening libraries such as
`pymatgen.analysis.interface_reactions` [@zhu2015origin; @richards2016interface] and research
scripts such as `interface_stability` provide essential thermodynamic tie-line calculations, yet
three practical barriers limit their direct use for materials discovery:

1. **Thermodynamic reaction energy alone misclassifies self-passivating interphases.** Sulfide
   and oxynitride electrolytes such as $\text{Li}_6\text{PS}_5\text{Cl}$, $\beta\text{-Li}_3\text{PS}_4$,
   and $\text{LiPON}$ are strongly exothermic against $\text{Li}$ metal ($\Delta E_{\text{rxn}} < -300\text{ meV/atom}$),
   yet form electronically insulating solid-electrolyte interphases (SEIs) that self-passivate
   [@wenzel2018interphase]. Conversely, electrolytes that reduce into even modest volume fractions
   of metallic phases (e.g., $\text{Li}_{15}\text{Ge}_4$ in $\text{Li}_{10}\text{GeP}_2\text{S}_{12}$,
   $\text{TiP}$ in $\text{LiTi}_2(\text{PO}_4)_3$, or $\text{Li}_{13}\text{In}_3$ in
   $\text{Li}_3\text{InCl}_6$) form mixed ionic-electronic conductors (MIECs) that drive continuous
   cell failure [@wenzel2016direct; @riegger2021lithium].
2. **Single-minimum tie-line inspection misses metallic reduction kinks.** Because per-atom
   normalization dilutes reaction energies at alkali-rich mixing ratios, evaluating only the single
   deepest kink of `InterfacialReactivity` can overlook metallic alloy phases that nucleate
   immediately adjacent to an alkali metal anode.
3. **Novel crystal structures and protective coatings require coupled screening.** Screening
   candidate CIFs from generative models or experimental libraries such as OBELiX requires
   calibrating MLIP energies onto density functional theory (DFT) convex hulls, evaluating
   reaction volume strain ($\Delta V / V$) and elastic moduli, and checking dual stability plus
   ion transport and elemental cost simultaneously when searching for buffer coatings [@xiao2019understanding].

`interphase` addresses all three gaps in a single lightweight, tested package.

# Architecture and Methodology

`interphase` integrates five modular components backed by a zero-server `DuckDB` + `Parquet` cache:

- **Stratified Tie-Line Thermodynamics (`interphase.engine.thermo`):** Evaluates all strongly
  exothermic interior kinks along the pseudo-binary electrode–electrolyte tie-line (in both closed
  and grand-potential open-ion ensembles) to capture stratified interphase products across the full
  composition gradient, alongside electrochemical stability windows.
- **Electronic Passivation & Percolation Classifier (`interphase.engine.passivation`):** Converts
  decomposition stoichiometry into interphase **volume fractions** using phase molar volumes,
  evaluates metallic volume fraction against partial MIEC ($5\text{ vol\%}$) and 3D continuum
  percolation ($16\text{ vol\%}$) thresholds, computes the volume-weighted effective interphase
  band gap, and classifies each interface into five regimes: `THERMODYNAMICALLY_STABLE`,
  `KINETICALLY_METASTABLE`, `PASSIVATING_SEI`, `MIEC_DEGRADATION`, or `SEVERE_REACTION`.
- **Chemo-Mechanics & Ion Transport (`interphase.engine.mechanics`, `transport`):** Computes
  interphase reaction volume strain ($\Delta V / V$), Pugh's ductility ratio ($B/G$), the
  Monroe–Newman dendrite criterion ($G_{\text{SSE}} \ge 2 G_{\text{anode}}$), and room-temperature
  Arrhenius conductivity proxies (with optional `bvlain` bond-valence energy landscapes and a
  built-in geometric percolation fallback).
- **Dual-Stable Coating Recommender (`interphase.engine.coating`):** Screens candidate protective
  coatings simultaneously against both electrode and electrolyte, ranking survivors on a
  4-objective Pareto frontier (bottleneck interface score, ion migration barrier $E_a$, raw
  elemental cost, and electronic band gap).
- **MLIP Energy Calibration & OBELiX Integration (`interphase.engine.mlip`, `data.obelix_ingest`):**
  Fits Ridge-regularized elemental chemical potential offsets aligning raw universal MLIP energies
  onto Materials Project DFT formation energies, estimates finite-strain bulk moduli and ensemble
  uncertainty, and ingests experimental room-temperature conductivities and CIFs directly from
  OBELiX.

# Validation and Consumer Hardware Performance

On an integrated benchmark of 24 peer-reviewed experimental solid-state battery interfaces
(`interphase benchmark`) evaluated directly against the **full 190,247-phase Materials Project
2026-09-28 DFT convex hull** (streamed without an API key from AWS Open Data in seconds via
`interphase download-db` and evaluated in 1.54 s), naive thermodynamic thresholding
($|\Delta E_{\text{rxn}}| \le 50\text{ meV/atom}$) achieves 58.3% three-class accuracy
(Macro-F1: 0.444) because it misclassifies every self-passivating SEI as unstable. `interphase`'s
coupled stratified classifier improves three-class accuracy to **91.7%** (Macro-F1: **0.911**) and
binary viable-versus-unstable accuracy from 58.3% to **95.8%** (23/24 pairs). In addition,
`interphase` provides grand-potential cathode voltage sweeps (`2.5–4.6 V`), interphase ionic
resistance classification (separating $\text{Li}^+$-conducting SEIs from ion-blocking oxides),
moisture/$\text{CO}_2$/$\text{H}_2\text{S}$ hazard screening, and Bartel-SISSO finite-temperature
co-sintering Gibbs energy shifts $\Delta G(T)$.

To verify local consumer-hardware throughput, we evaluated eight ordered experimental CIFs from
OBELiX (4–42 atoms, including $\text{Li}_3\text{ClO}$, $\text{Li}_7\text{P}_3\text{S}_{11}$,
$\text{LiAlCl}_4$, and $\text{Li}_4\text{SiS}_4$) using `CHGNet` v0.3.0 on an Apple Silicon
(arm64, 16 GB RAM) laptop CPU. Single-point inference averaged 14–47 ms per structure (1.1–6.6 ms/atom),
35-step full-cell BFGS relaxations completed in 0.08–1.92 s, and Ridge elemental reference
calibration aligned CHGNet energies to DFT formation energies with an RMSE of **15.6 meV/atom**
across 12 phases—completing full relaxation, bulk modulus estimation, calibration, and coupled
interface screening for all eight crystals in 11 seconds total.

# References
