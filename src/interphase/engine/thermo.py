"""Thermodynamic phase diagram, interfacial reactivity, and electrochemical window engine."""

from __future__ import annotations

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


def _to_pd_entry(entry: PhaseEntry) -> PDEntry:
    """Convert PhaseEntry to a pymatgen PDEntry.

    Note: pymatgen's InterfacialReactivity parses `entry.name` as a Composition,
    so we intentionally keep `name=comp.reduced_formula` and store metadata via attribute.
    """
    comp = Composition(entry.formula)
    total_energy = entry.formation_energy_per_atom * comp.num_atoms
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

    pd_entries = [_to_pd_entry(e) for e in all_entries]
    return PhaseDiagram(pd_entries), lookup


def compute_interface_thermodynamics(
    store: PhaseStore,
    reactant_a: PhaseEntry,
    reactant_b: PhaseEntry,
    *,
    extra_entries: list[PhaseEntry] | None = None,
    open_element: str | None = None,
    voltage_vs_ion: float | None = None,
) -> ThermodynamicResult:
    """Evaluate thermodynamic interfacial reactivity between two solid phases.

    Uses `InterfacialReactivity` (closed system) or `GrandPotentialInterfacialReactivity`
    (open to working ion at an applied voltage vs. M/M+).
    """
    comp_a = Composition(reactant_a.formula)
    comp_b = Composition(reactant_b.formula)
    elements = {el.symbol for el in comp_a.elements} | {el.symbol for el in comp_b.elements}
    if open_element:
        elements.add(open_element)

    extras = [reactant_a, reactant_b]
    if extra_entries:
        extras.extend(extra_entries)

    pd, lookup = build_phase_diagram(store, elements, extra_entries=extras)

    # InterfacialReactivity(c1, c2, pd, norm=True) defines x = fraction of c1 or c2?
    # In pymatgen: x=0 is c2, x=1 is c1 (or vice-versa depending on version; we check both endpoints)
    if open_element is not None and voltage_vs_ion is not None:
        # Chemical potential mu(M) = mu_0(M) - e * V; since reference element dHf = 0, mu = -V
        el_obj = Element(open_element)
        chempots = {el_obj: -abs(voltage_vs_ion)}
        gpd = GrandPotentialPhaseDiagram(pd.all_entries, chempots)
        ir = GrandPotentialInterfacialReactivity(
            c1=comp_a,
            c2=comp_b,
            grand_pd=gpd,
            pd_non_grand=pd,
            norm=True,
            include_no_mixing_energy=False,
        )
    else:
        ir = InterfacialReactivity(
            c1=comp_a,
            c2=comp_b,
            pd=pd,
            norm=True,
            use_hull_energy=False,
        )

    kinks = list(ir.get_kinks())
    # Each kink tuple: (index, x, energy_ev_per_atom, reaction_obj, energy_kj_per_mol)
    # In real solid-solid interfaces, local composition spans the full tie-line (0 < x < 1),
    # forming a stratified interphase. Using only `min(energy_ev_per_atom)` can miss metallic
    # reduction products (e.g. Li15Ge4 in Li|LGPS, TiP in Li|LATP) at slightly higher Li ratio
    # because extra Li dilutes the per-atom energy denominator.
    # Therefore we inspect all strongly exothermic interior kinks and track the worst-case
    # metallic-forming kink (if its driving force is significant, > 50 meV/atom) alongside
    # the peak driving force kink.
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
                pd, lookup, comp_a, comp_b, elements, x_b_k
            )
            return sum(p.volume_fraction for p in prods_k if p.band_gap < 0.10)

        # Among all exothermic kinks with substantial driving force (<= -50 meV/atom and
        # at least 40% of peak driving force), prefer the highest metallic-forming kink if
        # metallic phases nucleate along the stratified tie-line.
        significant_kinks = [
            k
            for k in interior
            if float(k[2]) <= -0.050 and float(k[2]) <= 0.40 * peak_energy_ev
        ]
        if significant_kinks:
            scored = [(k, _kink_metallic_vol_frac(k)) for k in significant_kinks]
            max_met = max(m for _, m in scored)
            if max_met >= 0.05:
                # Pick the deepest-energy kink among those with near-maximal metallic fraction
                chosen = min(
                    (k for k, m in scored if m >= max_met - 0.02),
                    key=lambda k: k[2],
                )
            else:
                chosen = peak_kink
        else:
            chosen = peak_kink

    _, x_crit, _, reaction, _ = chosen
    # Pymatgen convention: c_mix = x * c1_norm + (1 - x) * c2_norm
    # Convert to fraction of reactant_b (SSE): x_b = 1 - x_crit
    x_b = float(1.0 - x_crit)
    products = _extract_products(pd, lookup, comp_a, comp_b, elements, x_b)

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
    )


def _extract_products(
    pd: PhaseDiagram,
    lookup: dict[str, PhaseEntry],
    comp_a: Composition,
    comp_b: Composition,
    elements: set[str],
    x_b: float,
) -> list[DecompositionProduct]:
    """Extract normalized decomposition products with molar, atomic, and volume fractions."""
    c_a_norm = comp_a.fractional_composition
    c_b_norm = comp_b.fractional_composition
    mix_dict: dict[Element, float] = {}
    for el in elements:
        el_obj = Element(el)
        amt = (1.0 - x_b) * c_a_norm.get(el_obj, 0.0) + x_b * c_b_norm.get(el_obj, 0.0)
        if amt > 1e-9:
            mix_dict[el_obj] = amt
    mix_comp = Composition(mix_dict)
    decomp = pd.get_decomposition(mix_comp)

    raw_products: list[tuple[PhaseEntry, float, float]] = []
    total_moles = 0.0
    total_vol = 0.0

    for pd_entry, atom_frac in decomp.items():
        if atom_frac <= 1e-6:
            continue
        meta: PhaseEntry | None = getattr(pd_entry, "attribute", None)
        if meta is None:
            meta = lookup.get(pd_entry.composition.reduced_formula)
        if meta is None:
            meta = PhaseEntry(
                entry_id=f"unknown-{pd_entry.composition.reduced_formula}",
                name=pd_entry.composition.reduced_formula,
                formula=pd_entry.composition.reduced_formula,
                reduced_formula=pd_entry.composition.reduced_formula,
                chemsys="-".join(sorted(el.symbol for el in pd_entry.composition.elements)),
                formation_energy_per_atom=pd_entry.energy_per_atom,
                band_gap=0.0,
                volume_per_atom=15.0,
                source="inferred",
            )
        n_atoms_fu = Composition(meta.reduced_formula).num_atoms
        moles = float(atom_frac) / n_atoms_fu
        vol = float(atom_frac) * meta.volume_per_atom
        total_moles += moles
        total_vol += vol
        raw_products.append((meta, float(atom_frac), vol))

    products: list[DecompositionProduct] = []
    for meta, atom_frac, vol in sorted(raw_products, key=lambda t: t[2], reverse=True):
        n_atoms_fu = Composition(meta.reduced_formula).num_atoms
        molar_frac = (atom_frac / n_atoms_fu) / total_moles if total_moles > 0 else 0.0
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
