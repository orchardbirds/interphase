"""Electronic passivation and 3D continuum percolation classifier for battery interphases.

A solid-state battery interface can be thermodynamically unstable (dE_rxn < 0) and still
operate reliably if every decomposition product is electronically insulating (self-passivating
SEI). Conversely, even a modest volume fraction of a metallic decomposition product (e.g.
Li15Ge4 from LGPS, LiIn from Li3InCl6, TiP/LiTiO2 from LATP, Co9S8 at LCO|sulfide) creates
a mixed ionic-electronic conductor (MIEC) that drives continuous runaway degradation.
"""

from __future__ import annotations

from interphase.models import DecompositionProduct, PassivationResult

# Thresholds grounded in solid-state battery interphase theory
METAL_GAP_THRESHOLD_EV = 0.10
INSULATOR_GAP_THRESHOLD_EV = 1.50
# 3D continuum percolation threshold (Scher-Zallen / Bruggeman ~16 vol%)
PERCOLATION_VOL_THRESHOLD = 0.16
# Partial MIEC risk threshold (local electronic leakage / non-uniform interphase growth)
MIEC_VOL_THRESHOLD = 0.05


def classify_electronic_character(band_gap_ev: float) -> str:
    if band_gap_ev < METAL_GAP_THRESHOLD_EV:
        return "metal"
    if band_gap_ev < INSULATOR_GAP_THRESHOLD_EV:
        return "narrow_semiconductor"
    return "insulator"


def evaluate_passivation(
    products: list[DecompositionProduct],
    *,
    reaction_energy_mev: float,
    metal_gap_threshold: float = METAL_GAP_THRESHOLD_EV,
    percolation_threshold: float = PERCOLATION_VOL_THRESHOLD,
    miec_threshold: float = MIEC_VOL_THRESHOLD,
) -> PassivationResult:
    """Evaluate electronic passivation vs. MIEC degradation risk of decomposition products."""
    if not products:
        return PassivationResult(
            metallic_volume_fraction=0.0,
            narrow_gap_volume_fraction=0.0,
            insulator_volume_fraction=1.0,
            effective_band_gap_ev=5.0,
            min_product_band_gap_ev=5.0,
            percolates_electronically=False,
            miec_risk=False,
            self_passivating=True,
            metallic_phases=[],
        )

    metal_vf = 0.0
    narrow_vf = 0.0
    insul_vf = 0.0
    metallic_phases: list[str] = []

    for p in products:
        if p.band_gap < metal_gap_threshold:
            metal_vf += p.volume_fraction
            metallic_phases.append(p.reduced_formula)
        elif p.band_gap < INSULATOR_GAP_THRESHOLD_EV:
            narrow_vf += p.volume_fraction
        else:
            insul_vf += p.volume_fraction

    # Normalize against small floating-point drift
    total_vf = metal_vf + narrow_vf + insul_vf
    if total_vf > 0:
        metal_vf /= total_vf
        narrow_vf /= total_vf
        insul_vf /= total_vf

    eff_gap = sum(p.volume_fraction * p.band_gap for p in products)
    min_gap = min(p.band_gap for p in products)

    percolates = metal_vf >= percolation_threshold
    # Note: if reaction is essentially zero (|dE| <= 25 meV/atom), reactants don't decompose
    actually_reacts = abs(reaction_energy_mev) > 25.0
    miec_risk = actually_reacts and (percolates or metal_vf >= miec_threshold)

    # Self-passivating requires no metallic MIEC risk and predominantly non-metallic interphase
    self_passivating = (not miec_risk) and (eff_gap >= INSULATOR_GAP_THRESHOLD_EV or not actually_reacts)

    return PassivationResult(
        metallic_volume_fraction=round(metal_vf, 4),
        narrow_gap_volume_fraction=round(narrow_vf, 4),
        insulator_volume_fraction=round(insul_vf, 4),
        effective_band_gap_ev=round(eff_gap, 3),
        min_product_band_gap_ev=round(min_gap, 3),
        percolates_electronically=actually_reacts and percolates,
        miec_risk=miec_risk,
        self_passivating=self_passivating,
        metallic_phases=sorted(set(metallic_phases)),
    )
