"""Chemo-mechanical compatibility, interphase volume strain, and dendrite suppression."""

from __future__ import annotations

from interphase.data.elements import ANODE_SHEAR_MODULUS_GPA
from interphase.models import DecompositionProduct, MechanicalResult, PhaseEntry

# Pugh's ratio threshold (B/G > 1.75 => ductile; < 1.75 => brittle)
PUGH_DUCTILITY_THRESHOLD = 1.75


def evaluate_mechanics(
    electrode: PhaseEntry,
    sse: PhaseEntry,
    *,
    critical_mixing_ratio: float,
    reaction_energy_mev: float,
    products: list[DecompositionProduct],
    working_ion: str,
) -> MechanicalResult:
    """Compute interphase reaction volume change and SSE mechanical metrics.

    At critical mixing ratio x (atom fraction of SSE in the 1-atom normalized reactant mix):
        V_reactants = (1 - x) * V_atom(electrode) + x * V_atom(sse)
        V_products  = sum_i (atom_fraction_i * V_atom(product_i))
        dV/V (%)    = (V_products - V_reactants) / V_reactants * 100
    """
    if abs(reaction_energy_mev) <= 25.0 or not products:
        vol_change_pct = 0.0
    else:
        x = critical_mixing_ratio
        v_react = (1.0 - x) * electrode.volume_per_atom + x * sse.volume_per_atom
        v_prod = sum(p.atom_fraction * p.volume_per_atom for p in products)
        vol_change_pct = ((v_prod - v_react) / v_react) * 100.0 if v_react > 0 else 0.0

    abs_dv = abs(vol_change_pct)
    if abs_dv < 5.0:
        fracture_risk = "low"
    elif abs_dv < 15.0:
        fracture_risk = "moderate"
    else:
        fracture_risk = "high"

    b_mod = sse.bulk_modulus
    g_mod = sse.shear_modulus
    pugh = round(b_mod / g_mod, 2) if (b_mod is not None and g_mod is not None and g_mod > 0) else None
    ductile = (pugh > PUGH_DUCTILITY_THRESHOLD) if pugh is not None else None

    # Monroe-Newman dendrite criterion applies primarily to alkali metal anodes (G_SSE >= 2 * G_metal)
    g_anode = ANODE_SHEAR_MODULUS_GPA.get(working_ion)
    is_metal_anode = electrode.reduced_formula == working_ion
    if is_metal_anode and g_mod is not None and g_anode is not None:
        dendrite_ok: bool | None = g_mod >= (2.0 * g_anode)
    else:
        dendrite_ok = None

    return MechanicalResult(
        reaction_volume_change_pct=round(vol_change_pct, 2),
        fracture_risk=fracture_risk,
        sse_bulk_modulus_gpa=b_mod,
        sse_shear_modulus_gpa=g_mod,
        pugh_ratio=pugh,
        ductile=ductile,
        dendrite_suppression_ok=dendrite_ok,
    )
