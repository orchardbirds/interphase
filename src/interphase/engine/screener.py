"""Unified coupled solid-state battery interface screener."""

from __future__ import annotations

from interphase.cache import PhaseStore
from interphase.engine.mechanics import evaluate_mechanics
from interphase.engine.passivation import evaluate_passivation
from interphase.engine.thermo import (
    compute_electrochemical_window,
    compute_interface_thermodynamics,
)
from interphase.engine.transport import estimate_transport_from_entry
from interphase.models import (
    InterfaceReport,
    InterphaseRegime,
    MaterialRole,
    MechanicalResult,
    PassivationResult,
    PhaseEntry,
    ThermodynamicResult,
    VoltageSweepPoint,
    VoltageSweepResult,
)


def classify_interphase_regime(
    thermo: ThermodynamicResult,
    passivation: PassivationResult,
    mechanics: MechanicalResult,
) -> tuple[InterphaseRegime, float, bool]:
    """Assign physics-based InterphaseRegime, compatibility score (0-100), and coating flag.

    Key physics rules:
    - |dE_rxn| <= 25 meV/atom -> THERMODYNAMICALLY_STABLE (score 88-100)
    - Reactive + metallic interphase (miec_risk=True) -> MIEC_DEGRADATION (score 5-40)
    - Mild driving force (<= 100 meV/atom) + non-metallic -> KINETICALLY_METASTABLE (score 70-88)
    - Stronger driving force + purely insulating/non-metallic SEI (self_passivating=True)
      and non-catastrophic volume change -> PASSIVATING_SEI (score 55-82)
    - Otherwise -> SEVERE_REACTION (score 10-45)
    """
    abs_de = abs(thermo.reaction_energy_mev_per_atom)
    abs_dv = abs(mechanics.reaction_volume_change_pct)

    # 1. Thermodynamically stable
    if abs_de <= 25.0:
        score = 100.0 - 0.4 * abs_de
        if mechanics.dendrite_suppression_ok is False:
            score -= 8.0
        return InterphaseRegime.THERMODYNAMICALLY_STABLE, round(max(0.0, min(100.0, score)), 1), False

    # 2. Mixed ionic-electronic conductor (MIEC) runaway degradation
    if passivation.miec_risk:
        # Penalize strongly for percolating metallic phases and large driving force
        metal_penalty = 55.0 * passivation.metallic_volume_fraction
        de_penalty = min(35.0, abs_de / 15.0)
        dv_penalty = min(15.0, abs_dv * 0.5)
        score = max(5.0, 48.0 - metal_penalty - de_penalty - dv_penalty)
        return InterphaseRegime.MIEC_DEGRADATION, round(score, 1), True

    # 3. Kinetically metastable (small driving force, no metallic phase)
    if abs_de <= 100.0:
        score = 88.0 - 0.18 * (abs_de - 25.0) - min(12.0, abs_dv * 0.6)
        if mechanics.dendrite_suppression_ok is False:
            score -= 6.0
        return InterphaseRegime.KINETICALLY_METASTABLE, round(max(45.0, min(88.0, score)), 1), False

    # 4. Self-passivating insulating SEI (reactive thermodynamically, but blocks electrons)
    # Note: soft alkali metal anodes accommodate contraction via creep under stack pressure,
    # whereas rigid ceramic-ceramic interfaces suffer fracture above ~25% volume change.
    is_metal_anode = mechanics.dendrite_suppression_ok is not None
    max_tolerable_dv = 45.0 if is_metal_anode else 25.0
    if passivation.self_passivating and abs_dv < max_tolerable_dv:
        gap_bonus = min(14.0, max(0.0, (passivation.effective_band_gap_ev - 1.5) * 3.5))
        de_penalty = min(16.0, (abs_de - 100.0) / 55.0)
        dv_weight = 0.25 if is_metal_anode else 0.70
        dv_penalty = min(14.0, abs_dv * dv_weight)
        score = 72.0 + gap_bonus - de_penalty - dv_penalty
        if passivation.ionic_resistance_class == "blocking":
            score -= 10.0
        elif passivation.ionic_resistance_class == "moderate":
            score -= 3.0
        if mechanics.dendrite_suppression_ok is False:
            score -= 6.0
        needs_coating = score < 50.0
        return InterphaseRegime.PASSIVATING_SEI, round(max(40.0, min(84.0, score)), 1), needs_coating

    # 5. Severe reaction (large volume collapse/expansion or non-passivating narrow-gap interphase)
    score = max(10.0, 45.0 - min(25.0, abs_de / 25.0) - min(20.0, abs_dv * 0.4))
    return InterphaseRegime.SEVERE_REACTION, round(score, 1), True


class InterphaseScreener:
    """High-level interface compatibility screener backed by a local DuckDB PhaseStore."""

    def __init__(self, store: PhaseStore | None = None):
        self.store = store or PhaseStore()

    def _resolve_or_raise(self, item: str | PhaseEntry) -> PhaseEntry:
        if isinstance(item, PhaseEntry):
            return item
        found = self.store.resolve(item)
        if found is None:
            raise ValueError(
                f"Material '{item}' not found in local PhaseStore. "
                "Check formula/name or sync from Materials Project with `interphase sync`."
            )
        return found

    def screen_pair(
        self,
        electrode: str | PhaseEntry,
        sse: str | PhaseEntry,
        *,
        working_ion: str | None = None,
        extra_entries: list[PhaseEntry] | None = None,
        include_window: bool = True,
        open_element: str | None = None,
        voltage_vs_ion: float | None = None,
        temperature_k: float = 300.0,
    ) -> InterfaceReport:
        """Run full coupled thermodynamic + passivation + chemo-mechanical screening on a pair."""
        el_entry = self._resolve_or_raise(electrode)
        sse_entry = self._resolve_or_raise(sse)
        ion = working_ion or sse_entry.working_ion or el_entry.working_ion or "Li"

        thermo = compute_interface_thermodynamics(
            self.store,
            el_entry,
            sse_entry,
            extra_entries=extra_entries,
            open_element=open_element,
            voltage_vs_ion=voltage_vs_ion,
            temperature_k=temperature_k,
        )
        passivation = evaluate_passivation(
            thermo.products,
            reaction_energy_mev=thermo.reaction_energy_mev_per_atom,
            working_ion=ion,
        )
        mechanics = evaluate_mechanics(
            el_entry,
            sse_entry,
            critical_mixing_ratio=thermo.critical_mixing_ratio,
            reaction_energy_mev=thermo.reaction_energy_mev_per_atom,
            products=thermo.products,
            working_ion=ion,
        )
        window = (
            compute_electrochemical_window(self.store, sse_entry, working_ion=ion, extra_entries=extra_entries)
            if include_window
            else None
        )
        transport = estimate_transport_from_entry(sse_entry, working_ion=ion)

        regime, score, needs_coating = classify_interphase_regime(thermo, passivation, mechanics)

        warnings: list[str] = []
        if passivation.percolates_electronically:
            warnings.append(
                f"Metallic interphase percolates ({passivation.metallic_volume_fraction * 100:.1f} vol% > 16%): "
                f"{', '.join(passivation.metallic_phases)}"
            )
        elif passivation.miec_risk:
            warnings.append(
                f"Partial MIEC electronic leakage risk ({passivation.metallic_volume_fraction * 100:.1f} vol% metallic): "
                f"{', '.join(passivation.metallic_phases)}"
            )
        if passivation.ionic_resistance_class == "blocking" and abs(thermo.reaction_energy_mev_per_atom) > 25.0:
            warnings.append(
                f"Ion-blocking SEI risk ({passivation.ion_blocking_volume_fraction * 100:.1f} vol% blocking, "
                f"est. E_a={passivation.estimated_interphase_ea_ev:.2f} eV): {', '.join(passivation.blocking_phases)}"
            )
        if thermo.gas_products:
            warnings.append(
                f"Gas evolution predicted at {temperature_k:.0f} K: {', '.join(thermo.gas_products)}"
            )
        if mechanics.fracture_risk == "high":
            warnings.append(
                f"High chemo-mechanical interphase strain (dV/V = {mechanics.reaction_volume_change_pct:+.1f}%)"
            )
        if mechanics.dendrite_suppression_ok is False:
            warnings.append(
                f"SSE shear modulus ({mechanics.sse_shear_modulus_gpa} GPa) below Monroe-Newman 2*G_anode threshold"
            )

        summary = self._build_summary(el_entry, sse_entry, regime, thermo, passivation, mechanics)

        return InterfaceReport(
            electrode_name=el_entry.name,
            electrode_formula=el_entry.reduced_formula,
            sse_name=sse_entry.name,
            sse_formula=sse_entry.reduced_formula,
            working_ion=ion,
            thermodynamics=thermo,
            passivation=passivation,
            mechanics=mechanics,
            sse_window=window,
            sse_transport=transport,
            regime=regime,
            compatibility_score=score,
            needs_coating=needs_coating,
            summary=summary,
            warnings=warnings,
            temperature_k=temperature_k,
        )

    def sweep_voltage(
        self,
        electrode: str | PhaseEntry,
        sse: str | PhaseEntry,
        *,
        vmin_v: float = 2.5,
        vmax_v: float = 4.6,
        steps: int = 15,
        working_ion: str | None = None,
        temperature_k: float = 300.0,
    ) -> VoltageSweepResult:
        """Sweep grand-potential voltage (open to working ion) to detect MIEC and gas evolution onsets."""
        el_entry = self._resolve_or_raise(electrode)
        sse_entry = self._resolve_or_raise(sse)
        ion = working_ion or sse_entry.working_ion or el_entry.working_ion or "Li"

        if steps < 2:
            voltages = [vmin_v]
        else:
            dv = (vmax_v - vmin_v) / (steps - 1)
            voltages = [round(vmin_v + i * dv, 3) for i in range(steps)]

        points: list[VoltageSweepPoint] = []
        miec_onset: float | None = None
        gas_onset: float | None = None
        safe_upper: float | None = None

        for v in voltages:
            rep = self.screen_pair(
                el_entry,
                sse_entry,
                working_ion=ion,
                include_window=False,
                open_element=ion,
                voltage_vs_ion=v,
                temperature_k=temperature_k,
            )
            pt = VoltageSweepPoint(
                voltage_v=v,
                reaction_energy_mev_per_atom=rep.thermodynamics.reaction_energy_mev_per_atom,
                metallic_volume_fraction=rep.passivation.metallic_volume_fraction,
                regime=rep.regime,
                compatibility_score=rep.compatibility_score,
                gas_products=rep.thermodynamics.gas_products,
                reaction_equation=rep.thermodynamics.reaction_equation,
            )
            points.append(pt)
            if miec_onset is None and rep.regime == InterphaseRegime.MIEC_DEGRADATION:
                miec_onset = v
            if gas_onset is None and rep.thermodynamics.gas_products:
                gas_onset = v
            if rep.regime in (
                InterphaseRegime.THERMODYNAMICALLY_STABLE,
                InterphaseRegime.KINETICALLY_METASTABLE,
                InterphaseRegime.PASSIVATING_SEI,
            ) and not rep.thermodynamics.gas_products:
                safe_upper = v

        return VoltageSweepResult(
            electrode_name=el_entry.name,
            electrode_formula=el_entry.reduced_formula,
            sse_name=sse_entry.name,
            sse_formula=sse_entry.reduced_formula,
            working_ion=ion,
            vmin_v=vmin_v,
            vmax_v=vmax_v,
            miec_onset_v=miec_onset,
            gas_evolution_onset_v=gas_onset,
            safe_upper_voltage_v=safe_upper,
            points=points,
        )

    def screen_matrix(
        self,
        *,
        working_ion: str = "Li",
        electrodes: list[str | PhaseEntry] | None = None,
        sses: list[str | PhaseEntry] | None = None,
    ) -> list[InterfaceReport]:
        """Screen all electrode x SSE combinations for a given working ion."""
        if electrodes is None:
            anodes = self.store.list_by_role(MaterialRole.ANODE, working_ion=working_ion)
            cathodes = self.store.list_by_role(MaterialRole.CATHODE, working_ion=working_ion)
            el_list: list[str | PhaseEntry] = [*anodes, *cathodes]
        else:
            el_list = electrodes

        if sses is None:
            sse_list: list[str | PhaseEntry] = list(
                self.store.list_by_role(MaterialRole.SSE, working_ion=working_ion)
            )
        else:
            sse_list = sses

        reports: list[InterfaceReport] = []
        for el in el_list:
            for sse in sse_list:
                reports.append(
                    self.screen_pair(el, sse, working_ion=working_ion, include_window=False)
                )
        return reports

    @staticmethod
    def _build_summary(
        electrode: PhaseEntry,
        sse: PhaseEntry,
        regime: InterphaseRegime,
        thermo: ThermodynamicResult,
        passivation: PassivationResult,
        mechanics: MechanicalResult,
    ) -> str:
        de = thermo.reaction_energy_mev_per_atom
        dv = mechanics.reaction_volume_change_pct
        if regime == InterphaseRegime.THERMODYNAMICALLY_STABLE:
            return f"{electrode.name} | {sse.name} is thermodynamically stable (dE = {de:.1f} meV/atom)."
        if regime == InterphaseRegime.PASSIVATING_SEI:
            return (
                f"{electrode.name} | {sse.name} reacts (dE = {de:.1f} meV/atom, dV/V = {dv:+.1f}%) "
                f"but forms an electronically insulating SEI (E_g,eff = {passivation.effective_band_gap_ev:.2f} eV, 0% metal)."
            )
        if regime == InterphaseRegime.KINETICALLY_METASTABLE:
            return (
                f"{electrode.name} | {sse.name} has a small driving force (dE = {de:.1f} meV/atom) "
                f"with non-metallic products; likely kinetically stable."
            )
        if regime == InterphaseRegime.MIEC_DEGRADATION:
            metals = ", ".join(passivation.metallic_phases) or "metallic phase"
            return (
                f"{electrode.name} | {sse.name} decomposes (dE = {de:.1f} meV/atom) into electronically "
                f"conducting {metals} ({passivation.metallic_volume_fraction * 100:.1f} vol%) -> MIEC degradation; coating required."
            )
        return (
            f"{electrode.name} | {sse.name} undergoes severe reaction (dE = {de:.1f} meV/atom, "
            f"dV/V = {dv:+.1f}%); protective buffer layer recommended."
        )
