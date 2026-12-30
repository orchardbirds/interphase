"""High-throughput solid-state battery candidate discovery across the full 190k MP hull + OBELiX.

Runs three complementary discovery campaigns locally on Apple Silicon:
  - Campaign A: Earth-abundant, Nb/Ta/Co/Ge/In/Sc-free dual-stable cathode coatings for
                LiCoO2 & LiNiO2 | Li6PS5Cl sulfide solid-state batteries (full 190k MP hull).
  - Campaign B: Full-stack interface, passivation, and air/H2S audit of all OBELiX
                experimental solid electrolytes (sigma >= 1e-5 S/cm) matched to the 190k MP hull.
  - Campaign C: Earth-abundant Na-ion solid electrolyte & cathode-coating discovery across
                the full 190k MP hull (Na metal, NaCoO2, Na3PS4).

Outputs JSON + CSV shortlists under `discovery/`.
"""

from __future__ import annotations

import csv
import json
import re
import time
from pathlib import Path
from typing import Any

import duckdb

from interphase.cache import PhaseStore
from interphase.data.elements import compute_supply_chain_metrics
from interphase.engine.environment import evaluate_air_stability
from interphase.engine.screener import InterphaseScreener
from interphase.engine.thermo import compute_electrochemical_window
from interphase.models import InterphaseRegime, PhaseEntry

EARTH_ABUNDANT_LI = [
    "Li", "O", "B", "C", "N", "F", "Mg", "Al", "Si", "P", "S", "Cl",
    "K", "Ca", "Ti", "Zn", "Sr", "Zr", "Ba", "Y", "La",
]
EARTH_ABUNDANT_NA = [
    "Na", "O", "B", "C", "N", "F", "Mg", "Al", "Si", "P", "S", "Cl",
    "K", "Ca", "Ti", "Zn", "Sr", "Zr", "Ba", "Y", "La",
]

KNOWN_LI_COATINGS = {
    "Li3PO4", "Li3BO3", "Li2SiO3", "LiAlO2", "Li2ZrO3", "Li2TiO3",
    "LiNbO3", "LiTaO3", "LiF", "Al2O3", "Li2O", "Li3N", "LiPO3", "Li4SiO4",
    "LiBO2", "Li2B4O7", "LiAlSiO4",
}

_EHULL_RE = re.compile(r"e_hull=([0-9.]+)")


def _parse_ehull(notes: str) -> float:
    m = _EHULL_RE.search(notes or "")
    return float(m.group(1)) if m else 0.0


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            flat = {k: (", ".join(map(str, v)) if isinstance(v, list) else v) for k, v in r.items()}
            w.writerow(flat)


def run_campaign_a_li_coatings(store: PhaseStore) -> dict[str, Any]:
    """Campaign A: Earth-abundant dual-stable cathode coatings for LCO/LNO | Li6PS5Cl."""
    t0 = time.perf_counter()
    screener = InterphaseScreener(store)

    rows = store.con.execute(
        """
        SELECT * FROM phases
        WHERE source = 'mp-opendata'
          AND band_gap >= 3.0
          AND list_contains(string_split(chemsys, '-'), 'Li')
          AND list_has_all(?, string_split(chemsys, '-'))
          AND len(string_split(chemsys, '-')) BETWEEN 3 AND 4
        ORDER BY band_gap DESC
        """,
        [EARTH_ABUNDANT_LI],
    ).fetchall()

    candidates: list[PhaseEntry] = []
    for r in rows:
        entry = store._row_to_entry(r)
        if _parse_ehull(entry.notes) <= 0.030:
            # Skip simple carbonates/hydroxides/hydrates/nitrates that decompose thermally
            if any(el in {"H"} for el in entry.chemsys.split("-")):
                continue
            candidates.append(entry)

    lco = store.resolve("LiCoO2")
    lno = store.resolve("LiNiO2")
    lpscl = store.resolve("Li6PS5Cl")
    assert lco and lno and lpscl

    evaluated: list[dict[str, Any]] = []
    survivors: list[dict[str, Any]] = []

    for cand in candidates:
        if cand.reduced_formula in {"LiCoO2", "LiNiO2", "Li6PS5Cl", "Li2CO3"}:
            continue
        supply = compute_supply_chain_metrics(cand.formula)
        if supply.estimated_cost_usd_per_kg > 60.0:
            continue

        try:
            rep_lco = screener.screen_pair(lco, cand, working_ion="Li", include_window=False)
            rep_lpscl = screener.screen_pair(cand, lpscl, working_ion="Li", include_window=False)
        except Exception:
            continue

        worst_2 = min(
            rep_lco.thermodynamics.reaction_energy_mev_per_atom,
            rep_lpscl.thermodynamics.reaction_energy_mev_per_atom,
        )
        miec_any = rep_lco.passivation.miec_risk or rep_lpscl.passivation.miec_risk

        # Fast-reject strong reactors before computing LNO, window, and air stability
        if worst_2 < -60.0 or miec_any:
            evaluated.append({"mp_id": cand.entry_id, "formula": cand.reduced_formula, "passed": False})
            continue

        try:
            rep_lno = screener.screen_pair(lno, cand, working_ion="Li", include_window=False)
            win = compute_electrochemical_window(store, cand, working_ion="Li")
            air = evaluate_air_stability(store, cand)
        except Exception:
            continue

        worst_3 = min(worst_2, rep_lno.thermodynamics.reaction_energy_mev_per_atom)
        min_score = min(
            rep_lco.compatibility_score,
            rep_lno.compatibility_score,
            rep_lpscl.compatibility_score,
        )
        max_dv = max(
            abs(rep_lco.mechanics.reaction_volume_change_pct),
            abs(rep_lno.mechanics.reaction_volume_change_pct),
            abs(rep_lpscl.mechanics.reaction_volume_change_pct),
        )
        ox_v = win.oxidation_potential_v if win else 0.0
        red_v = win.reduction_potential_v if win else 0.0
        win_w = win.window_width_v if win else 0.0

        # Composite discovery score (0-100): rewards simultaneous LCO/LNO/LPSCl stability,
        # high oxidation limit (>=4.3V), wide band gap, ambient air stability, and low cost
        ox_bonus = min(10.0, max(0.0, (ox_v - 3.8) * 10.0))
        gap_bonus = min(6.0, max(0.0, (cand.band_gap - 3.0) * 1.5))
        air_adj = 4.0 if air.dry_room_grade == "ambient_stable" else (-6.0 if air.h2s_gas_risk else 0.0)
        cost_pen = min(8.0, supply.estimated_cost_usd_per_kg / 8.0)
        disc_score = round(
            max(0.0, min(100.0, 0.80 * min_score + ox_bonus + gap_bonus + air_adj - cost_pen)),
            1,
        )

        record = {
            "mp_id": cand.entry_id,
            "formula": cand.reduced_formula,
            "chemsys": cand.chemsys,
            "novel_candidate": cand.reduced_formula not in KNOWN_LI_COATINGS,
            "e_hull_ev_at": _parse_ehull(cand.notes),
            "band_gap_ev": round(cand.band_gap, 2),
            "bulk_modulus_gpa": round(cand.bulk_modulus, 1) if cand.bulk_modulus else None,
            "shear_modulus_gpa": round(cand.shear_modulus, 1) if cand.shear_modulus else None,
            "cost_usd_per_kg": supply.estimated_cost_usd_per_kg,
            "dE_vs_LCO_meV": rep_lco.thermodynamics.reaction_energy_mev_per_atom,
            "dE_vs_LNO_meV": rep_lno.thermodynamics.reaction_energy_mev_per_atom,
            "dE_vs_LPSCl_meV": rep_lpscl.thermodynamics.reaction_energy_mev_per_atom,
            "worst_dE_meV": round(worst_3, 1),
            "max_abs_dV_pct": round(max_dv, 1),
            "red_potential_v": red_v,
            "ox_potential_v": ox_v,
            "window_width_v": win_w,
            "air_grade": air.dry_room_grade,
            "h2o_dE_meV": air.h2o_reaction_energy_mev,
            "co2_dE_meV": air.co2_reaction_energy_mev,
            "h2s_risk": air.h2s_gas_risk,
            "min_iface_score": round(min_score, 1),
            "discovery_score": disc_score,
        }
        evaluated.append({"mp_id": cand.entry_id, "formula": cand.reduced_formula, "passed": True})

        if (
            worst_3 >= -50.0
            and not rep_lno.passivation.miec_risk
            and not air.h2s_gas_risk
            and ox_v >= 4.0
        ):
            survivors.append(record)

    survivors.sort(
        key=lambda r: (r["discovery_score"], r["ox_potential_v"], -r["cost_usd_per_kg"]),
        reverse=True,
    )
    novel_survivors = [s for s in survivors if s["novel_candidate"]]

    return {
        "campaign": "Campaign A: Earth-Abundant Dual-Stable Cathode Coatings (LCO/LNO | Li6PS5Cl)",
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "screened_mp_candidates": len(candidates),
        "total_survivors": len(survivors),
        "novel_underexplored_survivors": len(novel_survivors),
        "top_all_survivors": survivors[:30],
        "top_novel_survivors": novel_survivors[:25],
    }


def run_campaign_b_obelix_sses(mp_store: PhaseStore, obelix_db: Path) -> dict[str, Any]:
    """Campaign B: Full-stack interface, passivation, and air/H2S audit of OBELiX SSEs."""
    t0 = time.perf_counter()
    screener = InterphaseScreener(mp_store)

    ob_con = duckdb.connect(str(obelix_db), read_only=True)
    ob_rows = ob_con.execute(
        """
        SELECT obelix_id, reduced_formula, chemsys, conductivity_s_cm, apparent_ea_ev,
               space_group, has_cif
        FROM obelix_experimental
        WHERE conductivity_s_cm >= 1e-5
        QUALIFY ROW_NUMBER() OVER (PARTITION BY reduced_formula ORDER BY conductivity_s_cm DESC) = 1
        ORDER BY conductivity_s_cm DESC
        """
    ).fetchall()
    ob_con.close()

    li = mp_store.resolve("Li")
    lco = mp_store.resolve("LiCoO2")
    lno = mp_store.resolve("LiNiO2")
    assert li and lco and lno

    matched: list[dict[str, Any]] = []
    unmatched_count = 0
    regime_counts_li: dict[str, int] = {}
    air_counts: dict[str, int] = {}

    for oid, rf, chemsys, sigma, exp_ea, sg, has_cif in ob_rows:
        mp_entry = mp_store.resolve(rf)
        if mp_entry is None or mp_entry.reduced_formula != rf:
            unmatched_count += 1
            continue

        supply = compute_supply_chain_metrics(mp_entry.formula)
        try:
            rep_li = screener.screen_pair(li, mp_entry, working_ion="Li", include_window=False)
            rep_lco = screener.screen_pair(lco, mp_entry, working_ion="Li", include_window=False)
            rep_lno = screener.screen_pair(lno, mp_entry, working_ion="Li", include_window=False)
            air = evaluate_air_stability(mp_store, mp_entry)
        except Exception:
            continue

        r_li_val = rep_li.regime.value
        regime_counts_li[r_li_val] = regime_counts_li.get(r_li_val, 0) + 1
        air_counts[air.dry_room_grade] = air_counts.get(air.dry_room_grade, 0) + 1

        li_viable = rep_li.regime in (
            InterphaseRegime.THERMODYNAMICALLY_STABLE,
            InterphaseRegime.KINETICALLY_METASTABLE,
            InterphaseRegime.PASSIVATING_SEI,
        )
        lco_viable = rep_lco.regime in (
            InterphaseRegime.THERMODYNAMICALLY_STABLE,
            InterphaseRegime.KINETICALLY_METASTABLE,
            InterphaseRegime.PASSIVATING_SEI,
        )
        earth_abundant = not bool(set(supply.critical_elements) & {"Ge", "In", "Sc", "Ta", "Ga", "Hf"})

        # Practical full-cell score combining experimental sigma + Li/LCO compatibility + air + cost
        import math

        sigma_score = max(0.0, min(35.0, (math.log10(max(sigma, 1e-8)) + 6.0) * 8.5))
        iface_score = 0.35 * rep_li.compatibility_score + 0.25 * rep_lco.compatibility_score
        air_bonus = 5.0 if air.dry_room_grade == "ambient_stable" else (-6.0 if air.h2s_gas_risk else 0.0)
        cost_pen = min(10.0, supply.estimated_cost_usd_per_kg / 50.0)
        practical_score = round(max(0.0, min(100.0, sigma_score + iface_score + air_bonus - cost_pen)), 1)

        matched.append(
            {
                "obelix_id": oid,
                "mp_id": mp_entry.entry_id,
                "formula": rf,
                "chemsys": chemsys,
                "exp_sigma_s_cm": sigma,
                "exp_ea_ev": exp_ea,
                "space_group": sg,
                "has_cif": bool(has_cif),
                "band_gap_ev": round(mp_entry.band_gap, 2),
                "cost_usd_per_kg": supply.estimated_cost_usd_per_kg,
                "critical_elements": supply.critical_elements,
                "earth_abundant": earth_abundant,
                "vs_Li_regime": r_li_val,
                "vs_Li_dE_meV": rep_li.thermodynamics.reaction_energy_mev_per_atom,
                "vs_Li_metal_pct": round(rep_li.passivation.metallic_volume_fraction * 100.0, 1),
                "vs_Li_ionic_res": rep_li.passivation.ionic_resistance_class,
                "vs_Li_score": rep_li.compatibility_score,
                "vs_LCO_regime": rep_lco.regime.value,
                "vs_LCO_dE_meV": rep_lco.thermodynamics.reaction_energy_mev_per_atom,
                "vs_LCO_score": rep_lco.compatibility_score,
                "vs_LNO_regime": rep_lno.regime.value,
                "air_grade": air.dry_room_grade,
                "h2s_risk": air.h2s_gas_risk,
                "li_viable": li_viable,
                "lco_viable": lco_viable,
                "both_viable": li_viable and lco_viable,
                "practical_score": practical_score,
            }
        )

    matched.sort(key=lambda r: r["practical_score"], reverse=True)
    li_viable_fast = [r for r in matched if r["li_viable"] and r["earth_abundant"]]
    dual_viable = [r for r in matched if r["both_viable"]]

    return {
        "campaign": "Campaign B: Full-Stack Interface & Air Audit of OBELiX Experimental SSEs",
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "obelix_unique_fast_formulas": len(ob_rows),
        "matched_to_mp_hull": len(matched),
        "unmatched_disordered_or_doped": unmatched_count,
        "vs_Li_regime_distribution": regime_counts_li,
        "air_stability_distribution": air_counts,
        "li_viable_earth_abundant_count": len(li_viable_fast),
        "both_Li_and_LCO_viable_count": len(dual_viable),
        "top_practical_sses": matched[:30],
        "top_dual_viable_sses": dual_viable[:20],
        "top_earth_abundant_li_viable": li_viable_fast[:20],
    }


def run_campaign_c_na_discovery(store: PhaseStore) -> dict[str, Any]:
    """Campaign C: Earth-abundant Na-ion SSE & cathode-coating discovery across 190k MP hull."""
    t0 = time.perf_counter()
    screener = InterphaseScreener(store)

    rows = store.con.execute(
        """
        SELECT * FROM phases
        WHERE source = 'mp-opendata'
          AND band_gap >= 2.8
          AND list_contains(string_split(chemsys, '-'), 'Na')
          AND list_has_all(?, string_split(chemsys, '-'))
          AND len(string_split(chemsys, '-')) BETWEEN 3 AND 4
        ORDER BY band_gap DESC
        """,
        [EARTH_ABUNDANT_NA],
    ).fetchall()

    candidates: list[PhaseEntry] = []
    for r in rows:
        entry = store._row_to_entry(r)
        if _parse_ehull(entry.notes) <= 0.020:
            if any(el in {"H"} for el in entry.chemsys.split("-")):
                continue
            candidates.append(entry)

    na = store.resolve("Na")
    nco = store.resolve("NaCoO2")
    nps = store.resolve("Na3PS4")
    assert na and nco and nps

    na_sse_hits: list[dict[str, Any]] = []
    na_coating_hits: list[dict[str, Any]] = []

    for cand in candidates:
        if cand.reduced_formula in {"NaCoO2", "Na3PS4", "Na2CO3"}:
            continue
        supply = compute_supply_chain_metrics(cand.formula)
        if supply.estimated_cost_usd_per_kg > 30.0:
            continue

        try:
            rep_na = screener.screen_pair(na, cand, working_ion="Na", include_window=False)
            rep_nco = screener.screen_pair(nco, cand, working_ion="Na", include_window=False)
            rep_nps = screener.screen_pair(cand, nps, working_ion="Na", include_window=False)
        except Exception:
            continue

        na_ok = rep_na.regime in (
            InterphaseRegime.THERMODYNAMICALLY_STABLE,
            InterphaseRegime.KINETICALLY_METASTABLE,
            InterphaseRegime.PASSIVATING_SEI,
        )
        nco_ok = rep_nco.regime in (
            InterphaseRegime.THERMODYNAMICALLY_STABLE,
            InterphaseRegime.KINETICALLY_METASTABLE,
        )
        nps_ok = rep_nps.regime in (
            InterphaseRegime.THERMODYNAMICALLY_STABLE,
            InterphaseRegime.KINETICALLY_METASTABLE,
        )

        if not ((na_ok and nco_ok) or (nco_ok and nps_ok)):
            continue

        try:
            win = compute_electrochemical_window(store, cand, working_ion="Na")
            air = evaluate_air_stability(store, cand)
        except Exception:
            continue

        rec = {
            "mp_id": cand.entry_id,
            "formula": cand.reduced_formula,
            "chemsys": cand.chemsys,
            "e_hull_ev_at": _parse_ehull(cand.notes),
            "band_gap_ev": round(cand.band_gap, 2),
            "bulk_modulus_gpa": round(cand.bulk_modulus, 1) if cand.bulk_modulus else None,
            "shear_modulus_gpa": round(cand.shear_modulus, 1) if cand.shear_modulus else None,
            "cost_usd_per_kg": supply.estimated_cost_usd_per_kg,
            "vs_Na_regime": rep_na.regime.value,
            "vs_Na_dE_meV": rep_na.thermodynamics.reaction_energy_mev_per_atom,
            "vs_Na_score": rep_na.compatibility_score,
            "vs_Na_ionic_res": rep_na.passivation.ionic_resistance_class,
            "vs_NCO_regime": rep_nco.regime.value,
            "vs_NCO_dE_meV": rep_nco.thermodynamics.reaction_energy_mev_per_atom,
            "vs_NCO_score": rep_nco.compatibility_score,
            "vs_Na3PS4_regime": rep_nps.regime.value,
            "vs_Na3PS4_dE_meV": rep_nps.thermodynamics.reaction_energy_mev_per_atom,
            "vs_Na3PS4_score": rep_nps.compatibility_score,
            "red_potential_v": win.reduction_potential_v if win else None,
            "ox_potential_v": win.oxidation_potential_v if win else None,
            "window_width_v": win.window_width_v if win else None,
            "air_grade": air.dry_room_grade,
            "h2s_risk": air.h2s_gas_risk,
        }

        if na_ok and nco_ok and not air.h2s_gas_risk:
            rec_sse = dict(rec)
            rec_sse["sse_score"] = round(
                0.50 * min(rep_na.compatibility_score, rep_nco.compatibility_score)
                + 0.35 * (0.5 * (rep_na.compatibility_score + rep_nco.compatibility_score))
                + min(10.0, (win.window_width_v if win else 0.0) * 2.2)
                + (5.0 if air.dry_room_grade == "ambient_stable" else 0.0)
                - min(5.0, supply.estimated_cost_usd_per_kg / 6.0),
                1,
            )
            na_sse_hits.append(rec_sse)

        if nco_ok and nps_ok and not air.h2s_gas_risk and (win is None or win.oxidation_potential_v >= 3.8):
            rec_coat = dict(rec)
            rec_coat["coating_score"] = round(
                0.55 * min(rep_nco.compatibility_score, rep_nps.compatibility_score)
                + 0.30 * (0.5 * (rep_nco.compatibility_score + rep_nps.compatibility_score))
                + min(8.0, (cand.band_gap - 2.5) * 2.0)
                + (5.0 if air.dry_room_grade == "ambient_stable" else 0.0)
                - min(5.0, supply.estimated_cost_usd_per_kg / 6.0),
                1,
            )
            na_coating_hits.append(rec_coat)

    na_sse_hits.sort(key=lambda r: (r["sse_score"], r["window_width_v"] or 0.0), reverse=True)
    na_coating_hits.sort(key=lambda r: (r["coating_score"], r["band_gap_ev"]), reverse=True)

    return {
        "campaign": "Campaign C: Earth-Abundant Na-Ion SSE & Cathode Coating Discovery",
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "screened_mp_candidates": len(candidates),
        "na_sse_survivors": len(na_sse_hits),
        "na_coating_survivors": len(na_coating_hits),
        "top_na_sse_candidates": na_sse_hits[:25],
        "top_na_coating_candidates": na_coating_hits[:25],
    }


def main() -> None:
    mp_db = Path(".interphase_cache/mp_full_hull.duckdb")
    ob_db = Path(".interphase_cache/battery_phases.duckdb")
    out_dir = Path("discovery")
    out_dir.mkdir(parents=True, exist_ok=True)

    store = PhaseStore(mp_db)
    print(f"Loaded full MP DFT hull: {store.count():,} phases")

    t_all = time.perf_counter()
    res_a = run_campaign_a_li_coatings(store)
    print(
        f"\n[Campaign A] Screened {res_a['screened_mp_candidates']} MP Li insulators in {res_a['runtime_sec']}s -> "
        f"{res_a['total_survivors']} survivors ({res_a['novel_underexplored_survivors']} under-explored/novel)"
    )
    for r in res_a["top_novel_survivors"][:10]:
        print(
            f"  {r['mp_id']:12s} | {r['formula']:14s} | score={r['discovery_score']:5.1f} | "
            f"LCO={r['dE_vs_LCO_meV']:5.1f} LNO={r['dE_vs_LNO_meV']:5.1f} LPSCl={r['dE_vs_LPSCl_meV']:5.1f} meV | "
            f"ox={r['ox_potential_v']:.2f}V | Eg={r['band_gap_ev']:.1f} | ${r['cost_usd_per_kg']:.0f}/kg | {r['air_grade']}"
        )

    res_b = run_campaign_b_obelix_sses(store, ob_db)
    print(
        f"\n[Campaign B] Audited {res_b['matched_to_mp_hull']} OBELiX SSEs (of {res_b['obelix_unique_fast_formulas']} fast formulas) "
        f"in {res_b['runtime_sec']}s"
    )
    print(f"  vs Li regimes: {res_b['vs_Li_regime_distribution']}")
    print(f"  Air grades:    {res_b['air_stability_distribution']}")
    for r in res_b["top_practical_sses"][:10]:
        print(
            f"  {r['obelix_id']:10s} ({r['mp_id']:10s}) | {r['formula']:14s} | sig={r['exp_sigma_s_cm']:.1e} | "
            f"Li={r['vs_Li_regime']:24s} | LCO={r['vs_LCO_regime']:24s} | {r['air_grade']:17s} | ${r['cost_usd_per_kg']:.0f}/kg"
        )

    res_c = run_campaign_c_na_discovery(store)
    print(
        f"\n[Campaign C] Screened {res_c['screened_mp_candidates']} MP Na insulators in {res_c['runtime_sec']}s -> "
        f"{res_c['na_sse_survivors']} Na SSE candidates, {res_c['na_coating_survivors']} Na coating candidates"
    )
    print("  Top Na-metal + NaCoO2 compatible candidates:")
    for r in res_c["top_na_sse_candidates"][:8]:
        print(
            f"  {r['mp_id']:12s} | {r['formula']:14s} | score={r['sse_score']:5.1f} | "
            f"Na={r['vs_Na_regime']:24s} ({r['vs_Na_dE_meV']:5.1f}) | NCO={r['vs_NCO_dE_meV']:5.1f} | "
            f"win={r['red_potential_v']}-{r['ox_potential_v']}V | ${r['cost_usd_per_kg']:.0f}/kg | {r['air_grade']}"
        )

    summary = {
        "total_runtime_sec": round(time.perf_counter() - t_all, 2),
        "hull_phases": store.count(),
        "campaign_a": res_a,
        "campaign_b": res_b,
        "campaign_c": res_c,
    }
    (out_dir / "discovery_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    _write_csv(out_dir / "campaign_a_li_coatings.csv", res_a["top_all_survivors"])
    _write_csv(out_dir / "campaign_b_obelix_sses.csv", res_b["top_practical_sses"])
    _write_csv(out_dir / "campaign_c_na_sse_candidates.csv", res_c["top_na_sse_candidates"])
    _write_csv(out_dir / "campaign_c_na_coatings.csv", res_c["top_na_coating_candidates"])
    print(f"\nAll 3 discovery campaigns completed in {summary['total_runtime_sec']}s -> saved to discovery/")


if __name__ == "__main__":
    main()
