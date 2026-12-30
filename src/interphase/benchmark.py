"""Experimental solid-state battery interface validation benchmark.

Compares naive bulk thermodynamic screening (|dE_rxn| threshold only, as in standard
InterfacialReactivity workflows) against `interphase`'s coupled screening (stratified
tie-line thermodynamics + interphase metallic percolation + effective band gap + mechanics)
on 18 experimentally characterized solid-state battery interfaces from peer-reviewed literature.
"""

from __future__ import annotations

from interphase.cache import PhaseStore
from interphase.engine.screener import InterphaseScreener
from interphase.models import BenchmarkCase, BenchmarkSummary, InterphaseRegime

EXPERIMENTAL_BENCHMARK_CASES: list[BenchmarkCase] = [
    # --- Thermodynamically / practically stable pairs ---
    BenchmarkCase(
        case_id="exp-01",
        electrode="Li",
        sse="LLZO",
        working_ion="Li",
        expected_outcome="stable",
        citation="Murugan et al., Angew. Chem. 2007; Zhu et al., ACS AMI 2015",
        notes="Garnet LLZO exhibits exceptional stability against Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-02",
        electrode="LiCoO2",
        sse="LLZO",
        working_ion="Li",
        expected_outcome="stable",
        citation="Kim et al., J. Power Sources 2011; Richards et al., Chem. Mater. 2016",
        notes="Thermodynamically stable oxide-oxide interface at room/moderate temp.",
    ),
    BenchmarkCase(
        case_id="exp-03",
        electrode="LiCoO2",
        sse="Li3InCl6",
        working_ion="Li",
        expected_outcome="stable",
        citation="Li et al., Energy Environ. Sci. 2019",
        notes="Halide LIC cycles stably with bare 4V LiCoO2 cathode without coating.",
    ),
    BenchmarkCase(
        case_id="exp-04",
        electrode="LiCoO2",
        sse="Li3YCl6",
        working_ion="Li",
        expected_outcome="stable",
        citation="Asano et al., Adv. Mater. 2018",
        notes="Halide LYC shows direct high-voltage compatibility with bare LiCoO2.",
    ),
    BenchmarkCase(
        case_id="exp-05",
        electrode="LiFePO4",
        sse="LLZO",
        working_ion="Li",
        expected_outcome="stable",
        citation="Richards et al., Chem. Mater. 2016",
        notes="3.45V LFP is chemically stable with garnet LLZO.",
    ),
    BenchmarkCase(
        case_id="exp-06",
        electrode="Na",
        sse="Na3Zr2Si2PO12",
        working_ion="Na",
        expected_outcome="stable",
        citation="Ma et al., Chem. Mater. 2016; Lacivita et al., JACS 2018",
        notes="Na-NASICON is stable against Na metal anode.",
    ),
    # --- Reactive but self-passivating SEI pairs (where naive dE_rxn FAILS!) ---
    BenchmarkCase(
        case_id="exp-07",
        electrode="Li",
        sse="Li6PS5Cl",
        working_ion="Li",
        expected_outcome="passivating",
        citation="Wenzel et al., Solid State Ionics 2018; Schwietert et al., Nat. Mater. 2020",
        notes="Decomposes to insulating Li2S + Li3P + LiCl SEI; self-passivating against Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-08",
        electrode="Li",
        sse="Li6PS5Br",
        working_ion="Li",
        expected_outcome="passivating",
        citation="Wenzel et al., Solid State Ionics 2018",
        notes="Forms self-passivating Li2S + Li3P + LiBr interphase vs Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-09",
        electrode="Li",
        sse="Li3PS4",
        working_ion="Li",
        expected_outcome="passivating",
        citation="Wenzel et al., ACS AMI 2016",
        notes="Forms self-passivating Li2S + Li3P interphase against Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-10",
        electrode="Li",
        sse="LiPON",
        working_ion="Li",
        expected_outcome="passivating",
        citation="Schwobel et al., Solid State Ionics 2015; Hood et al., Nano Lett. 2021",
        notes="Classic thin-film electrolyte; forms ultra-thin passivating Li2O+Li3N+Li3P SEI vs Li.",
    ),
    BenchmarkCase(
        case_id="exp-11",
        electrode="Na",
        sse="Na3PS4",
        working_ion="Na",
        expected_outcome="passivating",
        citation="Wenzel et al., Chem. Mater. 2016",
        notes="Forms passivating Na2S + Na3P interphase against Na metal.",
    ),
    # --- Unstable / MIEC runaway degradation pairs ---
    BenchmarkCase(
        case_id="exp-12",
        electrode="Li",
        sse="LGPS",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Wenzel et al., Chem. Mater. 2016; Janek & Zeier, Nat. Energy 2016",
        notes="Reduces Ge4+ -> metallic Li15Ge4 (MIEC), causing continuous runaway decomposition.",
    ),
    BenchmarkCase(
        case_id="exp-13",
        electrode="Li",
        sse="Li10SnP2S12",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Bron et al., JACS 2013; Zhu et al., J. Mater. Chem. A 2016",
        notes="Reduces Sn4+ -> metallic Li-Sn alloys (MIEC) against Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-14",
        electrode="Li",
        sse="LATP",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Hartmann et al., J. Phys. Chem. C 2013; Chung & Kang, Chem. Mater. 2017",
        notes="Ti4+ reduces to electronically conducting Ti3+/TiP phases vs Li metal (MIEC).",
    ),
    BenchmarkCase(
        case_id="exp-15",
        electrode="Li",
        sse="Li3InCl6",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Riegger et al., Angew. Chem. 2021; Wang et al., Joule 2021",
        notes="In3+ reduces to metallic Li-In alloy vs Li metal -> rapid MIEC degradation.",
    ),
    BenchmarkCase(
        case_id="exp-16",
        electrode="Li",
        sse="Li3YCl6",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Riegger et al., Angew. Chem. 2021",
        notes="Reduces to metallic Y + LiCl against bare Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-17",
        electrode="LiCoO2",
        sse="Li6PS5Cl",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Auvergniot et al., Chem. Mater. 2017; Banerjee et al., Chem. Rev. 2020",
        notes="Severe interfacial reaction forming conducting Co sulfides + phosphates; requires coating.",
    ),
    BenchmarkCase(
        case_id="exp-18",
        electrode="LiCoO2",
        sse="LGPS",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Sakuda et al., Chem. Mater. 2010; Richards et al., Chem. Mater. 2016",
        notes="Strong exothermic sulfide-oxide reaction with bare LCO; requires buffer coating.",
    ),
    BenchmarkCase(
        case_id="exp-19",
        electrode="Li",
        sse="Li3ClO",
        working_ion="Li",
        expected_outcome="stable",
        citation="Zhao & Daemen, JACS 2012; Emly et al., Chem. Mater. 2013",
        notes="Li-rich anti-perovskite Li3OCl is thermodynamically stable against Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-20",
        electrode="Li",
        sse="Li7P3S11",
        working_ion="Li",
        expected_outcome="passivating",
        citation="Wenzel et al., Solid State Ionics 2016",
        notes="Forms self-passivating Li2S + Li3P SEI against Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-21",
        electrode="Li",
        sse="LLTO",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Chen & Amine, Solid State Ionics 2001; Zhu et al., ACS AMI 2015",
        notes="Perovskite LLTO undergoes rapid Ti4+ -> Ti3+/Ti0 electronic reduction vs Li metal.",
    ),
    BenchmarkCase(
        case_id="exp-22",
        electrode="Li",
        sse="Li2ZrCl6",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Wang et al., Nat. Commun. 2021",
        notes="Reduces Zr4+ to metallic Zr against Li metal anode.",
    ),
    BenchmarkCase(
        case_id="exp-23",
        electrode="LiCoO2",
        sse="Li2ZrCl6",
        working_ion="Li",
        expected_outcome="stable",
        citation="Wang et al., Nat. Commun. 2021",
        notes="Cost-effective halide SSE stable against bare 4V layered oxide cathodes.",
    ),
    BenchmarkCase(
        case_id="exp-24",
        electrode="LiNiO2",
        sse="Li6PS5Cl",
        working_ion="Li",
        expected_outcome="unstable",
        citation="Koerver et al., Chem. Mater. 2017; Banerjee et al., Chem. Rev. 2020",
        notes="Ni-rich layered oxide (NMC proxy) reacts exothermically with sulfide SSE forming conducting Ni3S2.",
    ),
]


def _naive_thermo_predict(reaction_energy_mev: float) -> str:
    """Standard thermodynamics-only baseline (cannot distinguish passivating SEI from MIEC)."""
    abs_de = abs(reaction_energy_mev)
    if abs_de <= 50.0:
        return "stable"
    return "unstable"


def _coupled_regime_to_label(regime: InterphaseRegime) -> str:
    if regime in (InterphaseRegime.THERMODYNAMICALLY_STABLE, InterphaseRegime.KINETICALLY_METASTABLE):
        return "stable"
    if regime == InterphaseRegime.PASSIVATING_SEI:
        return "passivating"
    return "unstable"


def _macro_f1(y_true: list[str], y_pred: list[str], labels: tuple[str, ...]) -> float:
    f1s: list[float] = []
    for lbl in labels:
        tp = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == lbl and yp == lbl)
        fp = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt != lbl and yp == lbl)
        fn = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == lbl and yp != lbl)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
    return sum(f1s) / len(f1s) if f1s else 0.0


def run_experimental_benchmark(store: PhaseStore | None = None) -> BenchmarkSummary:
    """Run all experimental validation cases and compare Naive dE_rxn vs. Coupled screening."""
    screener = InterphaseScreener(store or PhaseStore())
    y_true: list[str] = []
    y_naive: list[str] = []
    y_coupled: list[str] = []
    details: list[dict] = []

    for case in EXPERIMENTAL_BENCHMARK_CASES:
        rep = screener.screen_pair(
            case.electrode,
            case.sse,
            working_ion=case.working_ion,
            include_window=False,
        )
        naive_pred = _naive_thermo_predict(rep.thermodynamics.reaction_energy_mev_per_atom)
        coupled_pred = _coupled_regime_to_label(rep.regime)

        y_true.append(case.expected_outcome)
        y_naive.append(naive_pred)
        y_coupled.append(coupled_pred)

        details.append(
            {
                "case_id": case.case_id,
                "pair": f"{case.electrode} | {case.sse}",
                "expected": case.expected_outcome,
                "naive_pred": naive_pred,
                "coupled_pred": coupled_pred,
                "regime": rep.regime.value,
                "dE_meV": rep.thermodynamics.reaction_energy_mev_per_atom,
                "metal_vol_pct": round(rep.passivation.metallic_volume_fraction * 100.0, 1),
                "score": rep.compatibility_score,
                "naive_ok": naive_pred == case.expected_outcome,
                "coupled_ok": coupled_pred == case.expected_outcome,
                "citation": case.citation,
            }
        )

    n = len(y_true)
    labels = ("stable", "passivating", "unstable")
    naive_acc = sum(1 for yt, yp in zip(y_true, y_naive, strict=True) if yt == yp) / n
    coupled_acc = sum(1 for yt, yp in zip(y_true, y_coupled, strict=True) if yt == yp) / n

    # Binary "viable without coating" accuracy: (stable or passivating) vs unstable
    yt_bin = [y in ("stable", "passivating") for y in y_true]
    yn_bin = [y in ("stable", "passivating") for y in y_naive]
    yc_bin = [y in ("stable", "passivating") for y in y_coupled]
    naive_bin_acc = sum(1 for a, b in zip(yt_bin, yn_bin, strict=True) if a == b) / n
    coupled_bin_acc = sum(1 for a, b in zip(yt_bin, yc_bin, strict=True) if a == b) / n

    return BenchmarkSummary(
        total_cases=n,
        naive_accuracy=round(naive_acc, 4),
        coupled_accuracy=round(coupled_acc, 4),
        naive_macro_f1=round(_macro_f1(y_true, y_naive, labels), 4),
        coupled_macro_f1=round(_macro_f1(y_true, y_coupled, labels), 4),
        naive_binary_working_accuracy=round(naive_bin_acc, 4),
        coupled_binary_working_accuracy=round(coupled_bin_acc, 4),
        details=details,
    )
