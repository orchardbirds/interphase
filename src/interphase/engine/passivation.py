"""Electronic passivation, 3D percolation, and interphase ionic-blocking classifier.

Evaluates BOTH halves of a viable solid-state battery interphase:
1. Electronic blocking: avoids metallic mixed ionic-electronic conductors (MIECs)
   that cause continuous runaway decomposition (e.g., Li15Ge4, TiP, Li13In3, Co9S8).
2. Ionic conduction vs. blocking: distinguishes ion-conducting SEIs (Li3P, Li3N, Li2S,
   LiCl, Li3PO4, Na3P, Na2S) from high-impedance ion-blocking interphases dominated by
   non-alkali oxides (Al2O3, La2O3, ZrO2, Y2O3, SiO2) or high-barrier LiF.
"""

from __future__ import annotations

from pymatgen.core import Composition

from interphase.models import DecompositionProduct, PassivationResult

# Electronic thresholds grounded in solid-state battery interphase theory
METAL_GAP_THRESHOLD_EV = 0.10
INSULATOR_GAP_THRESHOLD_EV = 1.50
# 3D continuum percolation threshold (Scher-Zallen / Bruggeman ~16 vol%)
PERCOLATION_VOL_THRESHOLD = 0.16
# Partial MIEC risk threshold (local electronic leakage / non-uniform interphase growth)
MIEC_VOL_THRESHOLD = 0.05

# Literature / DFT-NEB reference ion-migration barriers E_a (eV) for common SEI products
KNOWN_PRODUCT_BARRIERS_EV: dict[str, float] = {
    "Li3N": 0.25,
    "Li3P": 0.30,
    "LiP": 0.42,
    "Li2S": 0.45,
    "Li3PS4": 0.36,
    "Li4P2S6": 0.48,
    "LiCl": 0.50,
    "LiBr": 0.48,
    "Li3PO4": 0.42,
    "Li3BO3": 0.45,
    "Li2SO4": 0.55,
    "Li2O": 0.62,
    "Li2CO3": 0.65,
    "LiF": 0.72,
    "Na3P": 0.32,
    "Na2S": 0.46,
    "NaCl": 0.54,
    "Na3PO4": 0.44,
    "Na2O": 0.62,
}

# Above this E_a (eV), a phase contributes substantial interfacial ionic impedance
ION_BLOCKING_EA_THRESHOLD_EV = 0.68


def classify_electronic_character(band_gap_ev: float) -> str:
    if band_gap_ev < METAL_GAP_THRESHOLD_EV:
        return "metal"
    if band_gap_ev < INSULATOR_GAP_THRESHOLD_EV:
        return "narrow_semiconductor"
    return "insulator"


def _estimate_product_ion_barrier_ev(
    reduced_formula: str,
    working_ion: str,
) -> tuple[float, bool]:
    """Return (estimated_Ea_eV, is_ion_blocking) for an interphase decomposition product."""
    if reduced_formula in KNOWN_PRODUCT_BARRIERS_EV:
        ea = KNOWN_PRODUCT_BARRIERS_EV[reduced_formula]
        return ea, ea >= ION_BLOCKING_EA_THRESHOLD_EV

    try:
        comp = Composition(reduced_formula)
        has_ion = any(el.symbol == working_ion for el in comp.elements)
    except Exception:
        has_ion = False

    if not has_ion:
        # Non-alkali ceramics/oxides (Al2O3, La2O3, ZrO2, Y2O3, SiO2, In2O3, etc.) block ion transport
        return 1.25, True

    # Alkali-containing ternary/binary phase not in lookup: moderate default barrier
    return 0.52, False


def evaluate_passivation(
    products: list[DecompositionProduct],
    *,
    reaction_energy_mev: float,
    working_ion: str = "Li",
    metal_gap_threshold: float = METAL_GAP_THRESHOLD_EV,
    percolation_threshold: float = PERCOLATION_VOL_THRESHOLD,
    miec_threshold: float = MIEC_VOL_THRESHOLD,
) -> PassivationResult:
    """Evaluate electronic passivation vs. MIEC risk AND ionic conduction vs. blocking SEI."""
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
            alkali_conducting_volume_fraction=1.0,
            ion_blocking_volume_fraction=0.0,
            estimated_interphase_ea_ev=0.35,
            ionic_resistance_class="low",
            blocking_phases=[],
        )

    metal_vf = 0.0
    narrow_vf = 0.0
    insul_vf = 0.0
    metallic_phases: list[str] = []

    cond_vf = 0.0
    blocking_vf = 0.0
    blocking_phases: list[str] = []
    ea_weighted = 0.0

    for p in products:
        if p.band_gap < metal_gap_threshold:
            metal_vf += p.volume_fraction
            metallic_phases.append(p.reduced_formula)
        elif p.band_gap < INSULATOR_GAP_THRESHOLD_EV:
            narrow_vf += p.volume_fraction
        else:
            insul_vf += p.volume_fraction

        p_ea, is_blocking = _estimate_product_ion_barrier_ev(p.reduced_formula, working_ion)
        ea_weighted += p.volume_fraction * p_ea
        if is_blocking:
            blocking_vf += p.volume_fraction
            blocking_phases.append(p.reduced_formula)
        else:
            cond_vf += p.volume_fraction

    total_vf = metal_vf + narrow_vf + insul_vf
    if total_vf > 0:
        metal_vf /= total_vf
        narrow_vf /= total_vf
        insul_vf /= total_vf
        cond_vf /= total_vf
        blocking_vf /= total_vf

    eff_gap = sum(p.volume_fraction * p.band_gap for p in products)
    min_gap = min(p.band_gap for p in products)

    percolates = metal_vf >= percolation_threshold
    actually_reacts = abs(reaction_energy_mev) > 25.0
    # Below ~75 meV/atom, solid-solid interfaces are typically kinetically metastable
    # (Richards et al. Chem. Mater. 2016) and PBE DFT often labels slightly delithiated
    # cathodes (e.g. Li0.5CoO2) as 0 eV metals; require > 75 meV/atom driving force for
    # true runaway MIEC decomposition.
    strong_driving_force = abs(reaction_energy_mev) > 75.0
    miec_risk = strong_driving_force and (percolates or metal_vf >= miec_threshold)
    self_passivating = (not miec_risk) and (eff_gap >= INSULATOR_GAP_THRESHOLD_EV or not actually_reacts)

    if not actually_reacts:
        ionic_class = "low"
        eff_ea = None
    else:
        eff_ea = round(ea_weighted, 3)
        if blocking_vf >= 0.45 or eff_ea >= 0.72:
            ionic_class = "blocking"
        elif blocking_vf >= 0.20 or eff_ea >= 0.56:
            ionic_class = "moderate"
        else:
            ionic_class = "low"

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
        alkali_conducting_volume_fraction=round(cond_vf, 4),
        ion_blocking_volume_fraction=round(blocking_vf, 4),
        estimated_interphase_ea_ev=eff_ea,
        ionic_resistance_class=ionic_class,
        blocking_phases=sorted(set(blocking_phases)) if actually_reacts else [],
    )
