"""Elemental cost (USD/kg), supply-chain risk scores, and basic physical constants.

Values are approximate order-of-magnitude medians derived from USGS Mineral Commodity
Summaries and industrial chemical spot pricing for screening-level prioritization.
"""

from __future__ import annotations

from pymatgen.core import Composition

from interphase.models import SupplyChainMetrics

# Approximate refined elemental / precursor-equivalent cost (USD / kg of element)
ELEMENT_COST_USD_PER_KG: dict[str, float] = {
    "H": 5.0,
    "Li": 95.0,
    "B": 15.0,
    "C": 2.0,
    "N": 0.5,
    "O": 0.2,
    "F": 5.0,
    "Na": 3.0,
    "Mg": 4.0,
    "Al": 2.5,
    "Si": 3.0,
    "P": 4.0,
    "S": 0.2,
    "Cl": 0.5,
    "K": 10.0,
    "Ca": 3.5,
    "Sc": 3500.0,
    "Ti": 12.0,
    "V": 35.0,
    "Cr": 12.0,
    "Mn": 2.5,
    "Fe": 0.5,
    "Co": 35.0,
    "Ni": 18.0,
    "Cu": 9.0,
    "Zn": 3.0,
    "Ga": 350.0,
    "Ge": 1600.0,
    "As": 5.0,
    "Se": 25.0,
    "Br": 5.0,
    "Sr": 8.0,
    "Y": 35.0,
    "Zr": 30.0,
    "Nb": 55.0,
    "Mo": 45.0,
    "In": 320.0,
    "Sn": 28.0,
    "Sb": 15.0,
    "Te": 80.0,
    "I": 60.0,
    "Ba": 6.0,
    "La": 8.0,
    "Ce": 7.0,
    "Hf": 1200.0,
    "Ta": 320.0,
    "W": 45.0,
    "Pb": 2.2,
    "Bi": 14.0,
}

# Normalized supply-chain concentration / criticality risk in [0, 1]
ELEMENT_SUPPLY_RISK: dict[str, float] = {
    "O": 0.01,
    "N": 0.01,
    "S": 0.05,
    "Cl": 0.05,
    "C": 0.15,
    "Na": 0.05,
    "Fe": 0.10,
    "Al": 0.12,
    "Si": 0.18,
    "P": 0.25,
    "Ca": 0.08,
    "Mg": 0.35,
    "Ti": 0.30,
    "Mn": 0.30,
    "Zr": 0.35,
    "B": 0.30,
    "F": 0.35,
    "Sn": 0.40,
    "Ni": 0.45,
    "Li": 0.55,
    "Nb": 0.65,
    "La": 0.70,
    "Y": 0.75,
    "Co": 0.80,
    "Ta": 0.80,
    "In": 0.82,
    "Ga": 0.88,
    "Ge": 0.90,
    "Sc": 0.92,
    "Hf": 0.85,
}

CRITICAL_ELEMENTS = {"Co", "Ge", "In", "Sc", "Ga", "Ta", "Nb", "La", "Y", "Hf"}
TOXIC_OR_RESTRICTED = {"Pb", "Cd", "Hg", "As", "Be", "Tl", "Se"}

# Shear moduli of alkali metal anodes (GPa) for Monroe-Newman dendrite criterion
ANODE_SHEAR_MODULUS_GPA: dict[str, float] = {
    "Li": 3.4,
    "Na": 2.0,
    "K": 1.3,
    "Mg": 17.0,
    "Zn": 43.0,
}

# Approximate Shannon crystal ionic radii (A) for simple BVSE / geometric heuristics
IONIC_RADIUS_A: dict[str, float] = {
    "Li": 0.76,
    "Na": 1.02,
    "K": 1.38,
    "O": 1.40,
    "S": 1.84,
    "Se": 1.98,
    "F": 1.33,
    "Cl": 1.81,
    "Br": 1.96,
    "I": 2.20,
    "N": 1.46,
}


def compute_supply_chain_metrics(formula: str) -> SupplyChainMetrics:
    """Compute mass-weighted elemental raw cost and supply risk for a composition."""
    comp = Composition(formula)
    total_mass = comp.weight
    cost = 0.0
    max_risk = 0.0
    critical: list[str] = []
    toxic: list[str] = []

    for el, amt in comp.items():
        sym = el.symbol
        mass_frac = (el.atomic_mass * amt) / total_mass if total_mass > 0 else 0.0
        cost += mass_frac * ELEMENT_COST_USD_PER_KG.get(sym, 50.0)
        risk = ELEMENT_SUPPLY_RISK.get(sym, 0.40)
        if risk > max_risk:
            max_risk = risk
        if sym in CRITICAL_ELEMENTS:
            critical.append(sym)
        if sym in TOXIC_OR_RESTRICTED:
            toxic.append(sym)

    return SupplyChainMetrics(
        formula=comp.reduced_formula,
        estimated_cost_usd_per_kg=round(cost, 2),
        max_supply_risk_score=round(max_risk, 3),
        critical_elements=sorted(critical),
        toxic_or_restricted_elements=sorted(toxic),
    )
