"""Air, moisture (H2O), CO2 carbonate, and toxic gas (H2S / HCl) chemical stability screening.

Evaluates thermodynamic reactivity against H2O, CO2, and O2 on the PhaseStore's own
consistent DFT reference scale, scanning all exothermic hydrolysis kinks to flag
toxic H2S / hydrosulfide (LiHS/NaHS) evolution, HCl release, and carbonate passivation.
"""

from __future__ import annotations

from pymatgen.analysis.interface_reactions import InterfacialReactivity
from pymatgen.core import Composition

from interphase.cache import PhaseStore
from interphase.engine.thermo import build_phase_diagram, compute_interface_thermodynamics
from interphase.models import AirStabilityResult, MaterialRole, PhaseEntry

_FALLBACK_ENV_REFS: dict[str, tuple[float, float, float]] = {
    "H2O": (-0.99, 10.0, 7.0),
    "CO2": (-1.36, 16.0, 7.5),
    "O2": (0.00, 14.0, 6.0),
}


def _resolve_env_phase(store: PhaseStore, formula: str) -> PhaseEntry:
    found = store.resolve(formula)
    if found is not None:
        return found
    hf, vol, gap = _FALLBACK_ENV_REFS[formula]
    comp = Composition(formula)
    return PhaseEntry(
        entry_id=f"env-{formula}",
        name=formula,
        formula=formula,
        reduced_formula=comp.reduced_formula,
        chemsys="-".join(sorted(el.symbol for el in comp.elements)),
        role=MaterialRole.DECOMPOSITION,
        formation_energy_per_atom=hf,
        band_gap=gap,
        volume_per_atom=vol,
        source="env_ref",
    )


def _scan_exothermic_kink_products(
    store: PhaseStore,
    mat: PhaseEntry,
    env: PhaseEntry,
    *,
    temperature_k: float = 300.0,
) -> set[str]:
    """Collect all product reduced formulas appearing at any exothermic kink (dE < -20 meV/at)."""
    comp_a = Composition(mat.formula)
    comp_b = Composition(env.formula)
    elements = {el.symbol for el in comp_a.elements} | {el.symbol for el in comp_b.elements}
    pd, _ = build_phase_diagram(
        store, elements, extra_entries=[mat, env], temperature_k=temperature_k
    )
    ir = InterfacialReactivity(comp_a, comp_b, pd, norm=True, use_hull_energy=False)
    found: set[str] = set()
    for _, x, energy_ev, rxn, _ in ir.get_kinks():
        if 1e-6 < x < 1.0 - 1e-6 and float(energy_ev) < -0.020:
            for c in rxn.products:
                found.add(c.reduced_formula)
    return found


def evaluate_air_stability(
    store: PhaseStore,
    material: str | PhaseEntry,
    *,
    temperature_k: float = 300.0,
) -> AirStabilityResult:
    """Evaluate chemical stability of an SSE/electrode/coating against H2O, CO2, and O2.

    Detects:
    - Toxic H2S gas generation (sulfide SSE hydrolysis in humid air, including LiHS/NaHS)
    - Corrosive HCl gas generation (halide SSE hydrolysis)
    - Surface Li2CO3 / Na2CO3 passivation (garnet/oxide SSE exposure to ambient CO2)
    """
    if isinstance(material, PhaseEntry):
        mat = material
    else:
        found = store.resolve(material)
        if found is None:
            raise ValueError(f"Material '{material}' not found in PhaseStore.")
        mat = found

    h2o = _resolve_env_phase(store, "H2O")
    co2 = _resolve_env_phase(store, "CO2")
    o2 = _resolve_env_phase(store, "O2")

    r_h2o = compute_interface_thermodynamics(store, mat, h2o, temperature_k=temperature_k)
    r_co2 = compute_interface_thermodynamics(store, mat, co2, temperature_k=temperature_k)
    r_o2 = compute_interface_thermodynamics(store, mat, o2, temperature_k=temperature_k)

    h2o_prods = [p.reduced_formula for p in r_h2o.products]
    co2_prods = [p.reduced_formula for p in r_co2.products]
    all_h2o_kink_prods = set(h2o_prods) | _scan_exothermic_kink_products(
        store, mat, h2o, temperature_k=temperature_k
    )
    all_co2_kink_prods = set(co2_prods) | _scan_exothermic_kink_products(
        store, mat, co2, temperature_k=temperature_k
    )

    # Sulfide hydrolysis releases H2S directly or via hydrosulfide intermediates (LiHS / NaHS)
    h2s_markers = {"H2S", "H2S2", "LiHS", "LiSH", "NaHS", "NaSH"}
    h2s_risk = (
        abs(r_h2o.reaction_energy_mev_per_atom) > 20.0
        and bool(all_h2o_kink_prods & h2s_markers)
    )
    hcl_risk = (
        abs(r_h2o.reaction_energy_mev_per_atom) > 20.0
        and ("HCl" in all_h2o_kink_prods)
    )
    carbonate_risk = (
        abs(r_co2.reaction_energy_mev_per_atom) > 25.0
        and bool(all_co2_kink_prods & {"Li2CO3", "Na2CO3", "K2CO3"})
    )

    worst_env_mev = min(
        r_h2o.reaction_energy_mev_per_atom,
        r_co2.reaction_energy_mev_per_atom,
        r_o2.reaction_energy_mev_per_atom,
    )

    if h2s_risk:
        grade = "toxic_h2s_hazard"
        summary = (
            f"{mat.name} hydrolyzes with H2O ({r_h2o.reaction_energy_mev_per_atom:.0f} meV/at) "
            "yielding H2S/hydrosulfide species; requires inert glovebox or strict ultra-dry room."
        )
    elif hcl_risk or r_h2o.reaction_energy_mev_per_atom < -120.0:
        grade = "inert_glovebox_only"
        summary = (
            f"{mat.name} is highly moisture-sensitive ({r_h2o.reaction_energy_mev_per_atom:.0f} meV/at vs H2O"
            f"{', HCl gas risk' if hcl_risk else ''}); inert atmosphere handling required."
        )
    elif carbonate_risk or worst_env_mev < -30.0:
        grade = "dry_room_required"
        summary = (
            f"{mat.name} reacts moderately with air/CO2 "
            f"(H2O: {r_h2o.reaction_energy_mev_per_atom:.0f}, CO2: {r_co2.reaction_energy_mev_per_atom:.0f} meV/at); "
            f"{'forms insulating carbonate surface layer; ' if carbonate_risk else ''}"
            "dry-room processing recommended."
        )
    else:
        grade = "ambient_stable"
        summary = (
            f"{mat.name} shows strong thermodynamic resistance to H2O ({r_h2o.reaction_energy_mev_per_atom:.0f} meV/at), "
            f"CO2 ({r_co2.reaction_energy_mev_per_atom:.0f} meV/at), and O2 ({r_o2.reaction_energy_mev_per_atom:.0f} meV/at)."
        )

    return AirStabilityResult(
        material_name=mat.name,
        material_formula=mat.reduced_formula,
        h2o_reaction_energy_mev=r_h2o.reaction_energy_mev_per_atom,
        h2o_reaction_equation=r_h2o.reaction_equation,
        h2o_products=h2o_prods,
        co2_reaction_energy_mev=r_co2.reaction_energy_mev_per_atom,
        co2_reaction_equation=r_co2.reaction_equation,
        co2_products=co2_prods,
        o2_reaction_energy_mev=r_o2.reaction_energy_mev_per_atom,
        o2_reaction_equation=r_o2.reaction_equation,
        h2s_gas_risk=h2s_risk,
        hcl_gas_risk=hcl_risk,
        carbonate_passivation_risk=carbonate_risk,
        dry_room_grade=grade,
        summary=summary,
    )
