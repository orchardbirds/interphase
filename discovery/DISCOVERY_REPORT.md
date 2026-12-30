# High-Throughput Solid-State Battery Screening Case Studies (Literature Recovery & Candidate Shortlist)

**Engine:** `ssb-interphase` v0.2.0 · **Thermodynamic Hull:** Full Materials Project 2026-09-28 DFT Convex Hull (`190,247` phases) · **Experimental SSE Dataset:** OBELiX v1.2.0 (`526` electrolytes, `257` CIFs) · **Hardware:** Local Apple Silicon MacBook Air (`arm64`, 16 GB RAM) · **Total Runtime:** `208.5 s` (~3.5 minutes)

> **Scope note:** Because Campaigns A and C search the Materials Project DFT catalog (primarily known ICSD/computed crystal structures), recovering standout candidates previously highlighted in battery literature—such as **Li<sub>2</sub>Al(BO<sub>2</sub>)<sub>5</sub>** (high-throughput DFT cathode-coating studies) and **Na<sub>3</sub>SO<sub>4</sub>F** (eco-friendly vacancy-doped Na solid electrolytes)—serves as **blind end-to-end validation** of the coupled screening pipeline rather than a claim of newly synthesized crystal structures. True de-novo material discovery requires pointing `ssb-interphase` at non-ICSD / doped / generative CIF libraries.

Reproduce locally:
```bash
uv run python scripts/run_discovery_campaigns.py
```

---

## Executive Summary

We ran three complementary high-throughput discovery campaigns locally using `ssb-interphase`, combining stratified full-tie-line thermodynamics, electronic passivation vs. MIEC percolation, ionic resistance, grand-potential voltage sweeps, moisture/H<sub>2</sub>S hazard screening, supply-chain cost filtering, and live CHGNet + 3D ion-percolation validation on real Materials Project crystal structures:

1. **Campaign A (Earth-Abundant Cathode Coatings for Sulfide ASSBs):** Screened **178** hull-stable, Co/Ge/In/Sc/Ta/Nb-free Li insulators ($E_g \ge 3.0$ eV, $E_{\text{hull}} \le 0.03$ eV/atom, `<$60/kg`) simultaneously against **LiCoO<sub>2</sub>**, **LiNiO<sub>2</sub>** (Ni-rich NMC811 proxy), and **Li<sub>6</sub>PS<sub>5</sub>Cl** (argyrodite). Only **2/178** passed all filters ($\lvert\Delta E_{\text{rxn}}\rvert \le 50$ meV/atom across all three interfaces, $\phi_{\text{ox}} \ge 4.0$ V, zero H<sub>2</sub>S). Live 3D structural + CHGNet validation identified **`Li2Al(BO2)5`** (`mp-aaabfsfx`, `-3.1 meV/at` vs. Li<sub>6</sub>PS<sub>5</sub>Cl, `ambient_stable`, `$9/kg`, **3D Li<sup>+</sup> percolation**) as the top crystalline candidate, while catching that crystalline **`BaLi(B3O5)3`** (`mp-aaaabads`, `4.79 V` oxidation limit, `$6/kg`) has **0D isolated Li sites** and is therefore viable only as an **amorphous nanocoating (2–5 nm)** or Li-enriched borate glass.
2. **Campaign B (Full-Stack Interface & Air Audit of OBELiX Experimental Electrolytes):** Cross-matched **300** unique fast OBELiX conductors ($\sigma_{\text{exp}} \ge 10^{-5}$ S/cm) against the 190k MP hull (`20` exact stoichiometric matches; `280` aliovalently doped/disordered solid solutions). Among the 20 stoichiometric fast conductors, **50% (10/20)** fail against Li metal via **MIEC degradation**, **30% (6/20)** carry **toxic H<sub>2</sub>S hydrolysis risk**, and **0/20** are simultaneously fast ($\ge 10^{-4}$ S/cm), `ambient_stable`, Li-metal viable, and LiCoO<sub>2</sub>-viable—quantifying why protective interlayers remain indispensable.
3. **Campaign C (Earth-Abundant Na-Ion Discovery):** Screened **248** hull-stable Na insulators ($E_g \ge 2.8$ eV, `<$30/kg`), identifying **87** Na-metal + NaCoO<sub>2</sub> compatible candidates and **35** dual-stable NaCoO<sub>2</sub> | Na<sub>3</sub>PS<sub>4</sub> cathode coatings. Top 3D-percolating, CHGNet-validated hits include **`Na3SO4F`** (`mp-aaabfwta`, `$1.74/kg`, `ambient_stable`, `0.0 meV` vs. NaCoO<sub>2</sub>, `-17.1 meV` vs. Na<sub>3</sub>PS<sub>4</sub>, `4.11 V` ox, **3D Na<sup>+</sup>**), **`Na2MgSiO4`** (`mp-aaaaajmk`, `$2/kg`, `0.0 meV` vs. both Na metal & NaCoO<sub>2</sub>, **3D Na<sup>+</sup>**), and **`NaMgF3`** (`mp-aaaaaejr`, `$4.33/kg`, `0.0–5.99 V` window, `ambient_stable`, **3D Na<sup>+</sup>**).

---

## Campaign A: Earth-Abundant Cathode Coatings for LCO / LNO | Li<sub>6</sub>PS<sub>5</sub>Cl

### Head-to-Head Comparison vs. Industry Benchmark Coatings (190,247-Phase MP Hull)

| Material | MP ID | vs. LiCoO<sub>2</sub> (meV/at) | vs. LiNiO<sub>2</sub> (meV/at) | vs. Li<sub>6</sub>PS<sub>5</sub>Cl (meV/at) | Ox Limit (V) | E<sub>g</sub> (eV) | Raw Cost ($/kg) | Air Grade | MIEC Onset vs. LPSCl (3–4.6 V) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| **Li<sub>2</sub>Al(BO<sub>2</sub>)<sub>5</sub>** *(Screen Hit · 3D Li<sup>+</sup>)* | `mp-aaabfsfx` | -30.0 | -47.1 | **-3.1** | 4.01 | 5.6 | **$9** | `ambient_stable` | None |
| **BaLi(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>** *(Screen Hit · 0D crystal)* | `mp-aaaabads` | -30.0 | -44.0 | **-37.5** | **4.79** | **6.2** | **$6** | `ambient_stable` | None |
| LiNbO<sub>3</sub> *(Benchmark)* | MP | 0.0 | -41.6 | -163.6 | 3.86 | 3.3 | $39 | `dry_room_required` | **3.0 V** |
| LiTaO<sub>3</sub> *(Benchmark)* | MP | 0.0 | -39.1 | -90.3 | 3.91 | 3.7 | $248 | `dry_room_required` | — |
| Li<sub>3</sub>PO<sub>4</sub> *(Benchmark)* | MP | 0.0 | -28.3 | -82.9 | 4.19 | 5.8 | $18 | `ambient_stable` | None |
| Li<sub>3</sub>BO<sub>3</sub> *(Benchmark)* | MP | 0.0 | -28.3 | -103.4 | 3.40 | 5.1 | $27 | `dry_room_required` | — |
| Li<sub>2</sub>SiO<sub>3</sub> *(Benchmark)* | MP | 0.0 | -23.2 | -48.0 | 3.72 | 5.1 | $16 | `dry_room_required` | — |
| LiAlO<sub>2</sub> *(Benchmark)* | MP | 0.0 | -28.3 | -30.8 | 3.75 | 6.1 | $11 | `dry_room_required` | — |

---

## Live CHGNet + 3D Structural Percolation Validation (Top 6 Discovered Crystals)

Crystal structures were streamed directly from Materials Project Open Data (`version=2026-09-28`) and evaluated locally on Apple Silicon CPU with `CHGNet v0.3.0` finite-strain bulk modulus and geometric mobile-ion percolation:

| MP ID | Formula | Campaign | Atoms | CHGNet B (GPa) | Ion Percolation | Geom. E<sub>a</sub> (eV) | Practical Recommendation |
| :--- | :--- | :--- | ---: | ---: | :---: | ---: | :--- |
| `mp-aaabfsfx` | **Li<sub>2</sub>Al(BO<sub>2</sub>)<sub>5</sub>** | A (Li Coating) | 72 | 149.7 | **3D** | 0.74 | **Top crystalline Li coating** (ultrathin 2–10 nm ALD/sol-gel buffer vs. sulfide SSEs) |
| `mp-aaaabads` | **BaLi(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>** | A (Li Coating) | 52 | 162.7 | **0D** | 1.50 | Isolated Li sites in crystal → **amorphous borate nanocoating only** (high 4.79 V stability) |
| `mp-aaabfwta` | **Na<sub>3</sub>SO<sub>4</sub>F** | C2 (Na Coating) | 108 | 87.5 | **3D** | 0.72 | **Top Na cathode coating** for NaCoO<sub>2</sub> | Na<sub>3</sub>PS<sub>4</sub> (`$1.74/kg`, `ambient_stable`) |
| `mp-aaaaajmk` | **Na<sub>2</sub>MgSiO<sub>4</sub>** | C1 (Na SSE) | 16 | 120.7 | **3D** | 0.74 | **Top Na-metal + NaCoO<sub>2</sub> host** (`$2/kg`, 0 meV vs. both electrodes; aliovalent doping candidate) |
| `mp-aaaaaejr` | **NaMgF<sub>3</sub>** | C1/C2 (Na) | 20 | 97.0 | **3D** | 1.18 | Ultra-wide `0.0–5.99 V` window, `ambient_stable` → ultrathin Na-anode/cathode passivation layer |
| `mp-aaaabalc` | **BaNa(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>** | C2 (Na Coating) | 52 | 152.6 | **0D** | 1.50 | Na structural analog of BaLi(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>; amorphous nanocoating only |

---

## Scientific Caveats & Next Validation Steps

1. **Ion transport kinetics:** Our geometric percolation check (`geom_Ea`) separates 3D-connected sublattices from 0D isolated-site blockers, but exact room-temperature diffusivity for `Li2Al(BO2)5`, `Na3SO4F`, and doped `Na2MgSiO4` requires DFT-NEB or MLIP molecular dynamics (e.g., MACE/CHGNet NVT MD at 600–1000 K).
2. **PBE DFT functional limits:** Oxidation potentials and band gaps come from Materials Project GGA/GGA+U; hybrid-functional (HSE06) or r<sup>2</sup>SCAN re-verification of the top 4 hits is recommended prior to experimental synthesis.
3. **Disordered OBELiX solid solutions:** 280 of the 300 unique fast OBELiX compositions are aliovalently doped solid solutions absent from exact MP stoichiometries—an ideal follow-up campaign is enumerating ordered supercells of those 280 CIFs and running `interphase`'s Ridge-calibrated CHGNet pipeline across all of them.

Raw machine-readable tables are saved in:
- [`discovery/discovery_results.json`](discovery_results.json)
- [`discovery/campaign_a_li_coatings.csv`](campaign_a_li_coatings.csv)
- [`discovery/campaign_b_obelix_sses.csv`](campaign_b_obelix_sses.csv)
- [`discovery/campaign_c_na_sse_candidates.csv`](campaign_c_na_sse_candidates.csv)
- [`discovery/campaign_c_na_coatings.csv`](campaign_c_na_coatings.csv)
