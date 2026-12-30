"""Thermodynamic phase diagram, interfacial reactivity, and electrochemical window engine."""

from __future__ import annotations

import math

from pymatgen.analysis.interface_reactions import (
    GrandPotentialInterfacialReactivity,
    InterfacialReactivity,
)
from pymatgen.analysis.phase_diagram import GrandPotentialPhaseDiagram, PDEntry, PhaseDiagram
from pymatgen.core import Composition, Element

from interphase.cache import PhaseStore
from interphase.engine.passivation import classify_electronic_character
from interphase.models import (
    DecompositionProduct,
    ElectrochemicalWindowResult,
    PhaseEntry,
    ThermodynamicResult,
)

# NIST/JANAF standard gas entropies normalized per atom: S_atom (eV / (atom * K))
# e.g., O2: 205 J/(mol*K) / 2 atoms / 96485 = 1.06e-3 eV/(atom*K)
GAS_ENTROPY_EV_PER_ATOM_K: dict[str, float] = {
    "O2": 1.06e-3,
    "Cl2": 1.15e-3,
    "F2": 1.05e-3,
    "N2": 0.99e-3,
    "H2": 0.68e-3,
    "SO2": 0.86e-3,
    "H2S": 0.71e-3,
    "HCl": 0.97e-3,
    "H2O": 0.65e-3,
    "CO2": 0.74e-3,
}

EVOLVING_GAS_FORMULAS = {"O2", "SO2", "Cl2", "F2", "N2", "H2S", "HCl", "H2", "Br2"}


def _bartel_solid_gibbs_shift_ev(
    volume_per_atom: float,
    reduced_mass_amu: float,
    temperature_k: float,
    ref_temp_k: float = 300.0,
) -> float:
    """Bartel et al. (Nat. Commun. 2018) SISSO vibrational Gibbs energy shift relative to 300 K."""
    if abs(temperature_k - ref_temp_k) < 1.0:
        return 0.0
    v = max(4.0, float(volume_per_atom))
    m = max(1.0, float(reduced_mass_amu))

    def _g_sisso(t: float) -> float:
        return (-2.48e-4 * math.log(v) - 8.94e-5 * m / v) * t + 0.181 * math.log(t) - 0.882

    return _g_sisso(max(50.0, temperature_k)) - _g_sisso(ref_temp_k)


def _temperature_adjusted_energy_per_atom(entry: PhaseEntry, temperature_k: float) -> float:
    """Adjust formation energy per atom from 300 K to `temperature_k` via gas entropy + Bartel SISSO."""
    base = entry.formation_energy_per_atom
    if abs(temperature_k - 300.0) < 1.0:
        return base
    dt = temperature_k - 300.0
    if entry.reduced_formula in GAS_ENTROPY_EV_PER_ATOM_K:
        return base - GAS_ENTROPY_EV_PER_ATOM_K[entry.reduced_formula] * dt
    # Elemental sulfur volatilizes above ~718 K
    if entry.reduced_formula == "S" and temperature_k > 718.0:
        return base - 0.95e-3 * (temperature_k - 718.0)
    try:
        comp = Composition(entry.formula)
        avg_mass = comp.weight / comp.num_atoms
    except Exception:
        avg_mass = 25.0
    return base + _bartel_solid_gibbs_shift_ev(entry.volume_per_atom, avg_mass, temperature_k)


def _to_pd_entry(entry: PhaseEntry, *, temperature_k: float = 300.0) -> PDEntry:
    """Convert PhaseEntry to a pymatgen PDEntry.

    Note: pymatgen's InterfacialReactivity parses `entry.name` as a Composition,
    so we intentionally keep `name=comp.reduced_formula` and store metadata via attribute.
    """
    comp = Composition(entry.formula)
    e_per_atom = _temperature_adjusted_energy_per_atom(entry, temperature_k)
    total_energy = e_per_atom * comp.num_atoms
    return PDEntry(
        composition=comp,
        energy=total_energy,
        name=comp.reduced_formula,
        attribute=entry,
    )


def build_phase_diagram(
    store: PhaseStore,
    elements: set[str],
    extra_entries: list[PhaseEntry] | None = None,
    *,
    temperature_k: float = 300.0,
) -> tuple[PhaseDiagram, dict[str, PhaseEntry]]:
    """Build a pymatgen PhaseDiagram for `elements` from local DuckDB cache + extra entries."""
    cached = store.get_entries_in_chemsys(elements)
    all_entries = list(cached)
    if extra_entries:
        all_entries.extend(extra_entries)

    # Ensure every elemental reference exists (dHf = 0.0) so convex hull always closes
    present_chemsys = {e.chemsys for e in all_entries}
    for el in elements:
        if el not in present_chemsys:
            all_entries.append(
                PhaseEntry(
                    entry_id=f"auto-el-{el}",
                    name=el,
                    formula=el,
                    reduced_formula=el,
                    chemsys=el,
                    formation_energy_per_atom=0.0,
                    band_gap=0.0,
                    volume_per_atom=15.0,
                    source="auto_element",
                )
            )

    # Keep lookup of lowest-energy entry per reduced_formula for product property lookup
    lookup: dict[str, PhaseEntry] = {}
    for e in all_entries:
        prev = lookup.get(e.reduced_formula)
        if prev is None or e.formation_energy_per_atom < prev.formation_energy_per_atom:
            lookup[e.reduced_formula] = e

    # Explicit 298 K gas-phase reference overrides take precedence over 0 K solid-ice DFT entries
    if extra_entries:
        for ex in extra_entries:
            if ex.source == "nist_gas_298k":
                lookup[ex.reduced_formula] = ex

    # Deduplicate by reduced_formula (keep lowest energy) for fast PhaseDiagram construction on 100k+ DBs
    deduped = list(lookup.values())
    if extra_entries:
        deduped_ids = {e.entry_id for e in deduped}
        for ex in extra_entries:
            if ex.entry_id not in deduped_ids and ex.source != "nist_gas_298k":
                deduped.append(ex)

    pd_entries = [_to_pd_entry(e, temperature_k=temperature_k) for e in deduped]
    return PhaseDiagram(pd_entries), lookup


def compute_interface_thermodynamics(
    store: PhaseStore,
    reactant_a: PhaseEntry,
    reactant_b: PhaseEntry,
    *,
    extra_entries: list[PhaseEntry] | None = None,
    open_element: str | None = None,
    voltage_vs_ion: float | None = None,
    temperature_k: float = 300.0,
) -> ThermodynamicResult:
    """Evaluate thermodynamic interfacial reactivity between two solid phases.

    Uses `InterfacialReactivity` (closed system) or `GrandPotentialInterfacialReactivity`
    (open to working ion at an applied voltage vs. M/M+), with optional finite-temperature
    co-sintering Gibbs free energy adjustment `temperature_k`.
    """
    comp_a = Composition(reactant_a.formula)
    comp_b = Composition(reactant_b.formula)
    elements = {el.symbol for el in comp_a.elements} | {el.symbol for el in comp_b.elements}
    if open_element:
        elements.add(open_element)

    extras = [reactant_a, reactant_b]
    if extra_entries:
        extras.extend(extra_entries)

    pd, lookup = build_phase_diagram(
        store, elements, extra_entries=extras, temperature_k=temperature_k
    )

    # InterfacialReactivity(c1, c2, pd, norm=True) defines x = fraction of c1 or c2
    gpd: GrandPotentialPhaseDiagram | None = None
    if open_element is not None and voltage_vs_ion is not None:
        # Chemical potential mu(M) = mu_0(M) - e * V; reference element dHf = 0 (plus T shift)
        el_obj = Element(open_element)
        el_ref = lookup.get(open_element)
        mu0 = _temperature_adjusted_energy_per_atom(el_ref, temperature_k) if el_ref else 0.0
        chempots = {el_obj: mu0 - abs(voltage_vs_ion)}
        gpd = GrandPotentialPhaseDiagram(pd.all_entries, chempots)
        ir = GrandPotentialInterfacialReactivity(
            c1=comp_a,
            c2=comp_b,
            grand_pd=gpd,
            pd_non_grand=pd,
            norm=True,
            include_no_mixing_energy=True,
        )
    else:
        ir = InterfacialReactivity(
            c1=comp_a,
            c2=comp_b,
            pd=pd,
            norm=True,
            use_hull_energy=False,
        )

    active_pd: PhaseDiagram = gpd if gpd is not None else pd
    kinks = list(ir.get_kinks())
    # In real solid-solid interfaces, local composition spans the full tie-line (0 < x < 1),
    # forming a stratified interphase. Inspect all strongly exothermic interior kinks and
    # track the worst-case metallic-forming kink alongside the peak driving force kink.
    interior = [k for k in kinks if 1e-6 < k[1] < 1.0 - 1e-6]
    if not interior:
        best = min(kinks, key=lambda k: k[2])
        peak_energy_ev = min(0.0, float(best[2]))
        chosen = best
    else:
        peak_kink = min(interior, key=lambda k: k[2])
        peak_energy_ev = min(0.0, float(peak_kink[2]))

        def _kink_metallic_vol_frac(kink: tuple) -> float:
            x_b_k = float(1.0 - kink[1])
            prods_k = _extract_products(
                active_pd, lookup, comp_a, comp_b, elements, x_b_k, open_element=open_element
            )
            return sum(p.volume_fraction for p in prods_k if p.band_gap < 0.10)

        significant_kinks = [
            k
            for k in interior
            if float(k[2]) <= -0.050 and float(k[2]) <= 0.40 * peak_energy_ev
        ]
        if significant_kinks:
            scored = [(k, _kink_metallic_vol_frac(k)) for k in significant_kinks]
            max_met = max(m for _, m in scored)
            if max_met >= 0.05:
                chosen = min(
                    (k for k, m in scored if m >= max_met - 0.02),
                    key=lambda k: k[2],
                )
            else:
                chosen = peak_kink
        else:
            chosen = peak_kink

    _, x_crit, _, reaction, _ = chosen
    x_b = float(1.0 - x_crit)
    products = _extract_products(
        active_pd, lookup, comp_a, comp_b, elements, x_b, open_element=open_element
    )

    gas_products = sorted(
        {
            p.reduced_formula
            for p in products
            if p.reduced_formula in EVOLVING_GAS_FORMULAS
            and p.reduced_formula not in {reactant_a.reduced_formula, reactant_b.reduced_formula}
        }
    )

    return ThermodynamicResult(
        reactant_a=reactant_a.reduced_formula,
        reactant_b=reactant_b.reduced_formula,
        critical_mixing_ratio=round(x_b, 4),
        reaction_energy_ev_per_atom=round(peak_energy_ev, 4),
        reaction_energy_mev_per_atom=round(peak_energy_ev * 1000.0, 1),
        reaction_equation=str(reaction),
        products=products,
        open_element=open_element,
        voltage_vs_ion=voltage_vs_ion,
        temperature_k=temperature_k,
        gas_products=gas_products if abs(peak_energy_ev * 1000.0) > 25.0 else [],
    )


def _extract_products(
    pd: PhaseDiagram,
    lookup: dict[str, PhaseEntry],
    comp_a: Composition,
    comp_b: Composition,
    elements: set[str],
    x_b: float,
    *,
    open_element: str | None = None,
) -> list[DecompositionProduct]:
    """Extract normalized decomposition products with molar, atomic, and volume fractions."""
    c_a_norm = comp_a.fractional_composition
    c_b_norm = comp_b.fractional_composition
    mix_dict: dict[Element, float] = {}
    for el in elements:
        if open_element and el == open_element:
            continue
        el_obj = Element(el)
        amt = (1.0 - x_b) * c_a_norm.get(el_obj, 0.0) + x_b * c_b_norm.get(el_obj, 0.0)
        if amt > 1e-9:
            mix_dict[el_obj] = amt
    if not mix_dict:
        return []
    mix_comp = Composition(mix_dict)
    decomp = pd.get_decomposition(mix_comp)

    raw_products: list[tuple[PhaseEntry, float, float]] = []
    total_moles = 0.0
    total_vol = 0.0
    total_atoms = 0.0

    for pd_entry, frac in decomp.items():
        if frac <= 1e-6:
            continue
        # GrandPotentialPDEntry wraps original_entry
        orig = getattr(pd_entry, "original_entry", pd_entry)
        meta: PhaseEntry | None = getattr(orig, "attribute", None)
        if meta is None:
            meta = lookup.get(orig.composition.reduced_formula)
        if meta is None:
            meta = PhaseEntry(
                entry_id=f"unknown-{orig.composition.reduced_formula}",
                name=orig.composition.reduced_formula,
                formula=orig.composition.reduced_formula,
                reduced_formula=orig.composition.reduced_formula,
                chemsys="-".join(sorted(el.symbol for el in orig.composition.elements)),
                formation_energy_per_atom=orig.energy_per_atom,
                band_gap=0.0,
                volume_per_atom=15.0,
                source="inferred",
            )
        n_atoms_fu = Composition(meta.reduced_formula).num_atoms
        atom_weight = float(frac)
        moles = atom_weight / n_atoms_fu
        vol = atom_weight * meta.volume_per_atom
        total_atoms += atom_weight
        total_moles += moles
        total_vol += vol
        raw_products.append((meta, atom_weight, vol))

    products: list[DecompositionProduct] = []
    for meta, atom_weight, vol in sorted(raw_products, key=lambda t: t[2], reverse=True):
        atom_frac = atom_weight / total_atoms if total_atoms > 0 else 0.0
        n_atoms_fu = Composition(meta.reduced_formula).num_atoms
        molar_frac = (atom_weight / n_atoms_fu) / total_moles if total_moles > 0 else 0.0
        vol_frac = vol / total_vol if total_vol > 0 else 0.0
        products.append(
            DecompositionProduct(
                formula=meta.formula,
                reduced_formula=meta.reduced_formula,
                entry_id=meta.entry_id,
                molar_fraction=round(molar_frac, 4),
                atom_fraction=round(atom_frac, 4),
                volume_fraction=round(vol_frac, 4),
                band_gap=meta.band_gap,
                volume_per_atom=meta.volume_per_atom,
                electronic_class=classify_electronic_character(meta.band_gap),
            )
        )
    return products


def compute_electrochemical_window(
    store: PhaseStore,
    phase: PhaseEntry,
    working_ion: str = "Li",
    *,
    extra_entries: list[PhaseEntry] | None = None,
) -> ElectrochemicalWindowResult | None:
    """Compute thermodynamic electrochemical stability window (V vs. M/M+) via element profile."""
    comp = Composition(phase.formula)
    el_ion = Element(working_ion)
    elements = {el.symbol for el in comp.elements} | {working_ion}

    extras = [phase]
    if extra_entries:
        extras.extend(extra_entries)

    pd, _ = build_phase_diagram(store, elements, extra_entries=extras)
    try:
        profile = pd.get_element_profile(el_ion, comp)
    except Exception:
        return None

    if not profile:
        return None

    # Element profile entries have 'chempot' (<= 0; voltage = -chempot), 'reaction', 'evolution'
    # The phase itself is stable where its evolution == 0 (or reaction has only the phase).
    # Find voltage interval where phase is stable (or closest stable plateau if metastable).
    voltages: list[tuple[float, float, list[str]]] = []
    for step in profile:
        v = round(-float(step["chempot"]), 3)
        rxn = step["reaction"]
        prods = [c.reduced_formula for c in rxn.products]
        evol = float(step["evolution"])
        voltages.append((v, evol, prods))

    # Sort by increasing voltage
    voltages.sort(key=lambda t: t[0])

    # Identify reduction limit (highest V where working ion is inserted, evolution > 0)
    # and oxidation limit (lowest V where working ion is extracted, evolution < 0)
    red_v = 0.0
    red_prods: list[str] = []
    ox_v = 6.0
    ox_prods: list[str] = []

    zero_evol = [t for t in voltages if abs(t[1]) < 1e-4]
    if zero_evol:
        red_v = zero_evol[0][0]
        ox_v = zero_evol[-1][0]
        # Find neighboring decomposition products just below red_v and just above ox_v
        below = [t for t in voltages if t[1] > 1e-4]
        above = [t for t in voltages if t[1] < -1e-4]
        if below:
            red_v = max(t[0] for t in below)
            red_prods = max(below, key=lambda t: t[0])[2]
        if above:
            ox_v = min(t[0] for t in above)
            ox_prods = min(above, key=lambda t: t[0])[2]
    else:
        # Phase is slightly above hull; use crossover from positive to negative ion uptake
        below = [t for t in voltages if t[1] > 0]
        above = [t for t in voltages if t[1] < 0]
        if below:
            red_v = max(t[0] for t in below)
            red_prods = max(below, key=lambda t: t[0])[2]
        if above:
            ox_v = min(t[0] for t in above)
            ox_prods = min(above, key=lambda t: t[0])[2]

    red_v = max(0.0, red_v)
    ox_v = max(red_v, min(ox_v, 7.0))

    return ElectrochemicalWindowResult(
        formula=phase.reduced_formula,
        working_ion=working_ion,
        reduction_potential_v=round(red_v, 2),
        oxidation_potential_v=round(ox_v, 2),
        window_width_v=round(max(0.0, ox_v - red_v), 2),
        reduction_products=red_prods,
        oxidation_products=ox_prods,
    )
