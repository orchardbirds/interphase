"""Dual-stable, ion-conducting protective coating recommender with Pareto-front ranking."""

from __future__ import annotations

from interphase.cache import PhaseStore
from interphase.data.elements import compute_supply_chain_metrics
from interphase.engine.screener import InterphaseScreener
from interphase.models import CoatingRecommendation, MaterialRole, PhaseEntry


def _mark_pareto_optimal(recs: list[CoatingRecommendation]) -> None:
    """Flag Pareto-optimal coatings across 4 objectives:
    1. Maximize bottleneck interface compatibility score: min(score_el, score_sse)
    2. Minimize ion migration barrier E_a (eV)
    3. Minimize raw elemental cost (USD/kg)
    4. Maximize electronic band gap (eV)
    """
    vectors = [
        (
            min(r.electrode_interface.compatibility_score, r.sse_interface.compatibility_score),
            -(r.coating_migration_barrier_ev if r.coating_migration_barrier_ev is not None else 1.0),
            -r.supply_chain.estimated_cost_usd_per_kg,
            r.coating_band_gap_ev,
        )
        for r in recs
    ]
    for i, vi in enumerate(vectors):
        dominated = False
        for j, vj in enumerate(vectors):
            if i == j:
                continue
            if all(b >= a for a, b in zip(vi, vj, strict=True)) and any(
                b > a for a, b in zip(vi, vj, strict=True)
            ):
                dominated = True
                break
        recs[i].pareto_optimal = not dominated


class CoatingRecommender:
    """Screen buffer/coating materials simultaneously against both Electrode and SSE."""

    def __init__(self, store: PhaseStore | None = None, screener: InterphaseScreener | None = None):
        self.store = store or (screener.store if screener else PhaseStore())
        self.screener = screener or InterphaseScreener(self.store)

    def recommend(
        self,
        electrode: str | PhaseEntry,
        sse: str | PhaseEntry,
        *,
        working_ion: str | None = None,
        min_band_gap_ev: float = 1.5,
        max_barrier_ev: float | None = None,
        max_cost_usd_per_kg: float | None = None,
        exclude_elements: set[str] | None = None,
        include_sses_as_candidates: bool = False,
        top_k: int = 10,
    ) -> list[CoatingRecommendation]:
        """Find and rank coatings that stabilize BOTH (electrode | coating) and (coating | sse)."""
        el_entry = self.screener._resolve_or_raise(electrode)
        sse_entry = self.screener._resolve_or_raise(sse)
        ion = working_ion or sse_entry.working_ion or el_entry.working_ion or "Li"

        candidates = list(self.store.list_by_role(MaterialRole.COATING, working_ion=ion))
        if include_sses_as_candidates:
            candidates.extend(self.store.list_by_role(MaterialRole.SSE, working_ion=ion))

        excluded = exclude_elements or set()
        recs: list[CoatingRecommendation] = []

        for cand in candidates:
            if cand.reduced_formula in {el_entry.reduced_formula, sse_entry.reduced_formula}:
                continue
            if cand.band_gap < min_band_gap_ev:
                continue
            if excluded and (set(cand.chemsys.split("-")) & excluded):
                continue
            if (
                max_barrier_ev is not None
                and cand.migration_barrier_ev is not None
                and cand.migration_barrier_ev > max_barrier_ev
            ):
                continue

            supply = compute_supply_chain_metrics(cand.formula)
            if max_cost_usd_per_kg is not None and supply.estimated_cost_usd_per_kg > max_cost_usd_per_kg:
                continue

            el_rep = self.screener.screen_pair(
                el_entry, cand, working_ion=ion, include_window=False
            )
            sse_rep = self.screener.screen_pair(
                cand, sse_entry, working_ion=ion, include_window=False
            )

            worst_de = min(
                el_rep.thermodynamics.reaction_energy_mev_per_atom,
                sse_rep.thermodynamics.reaction_energy_mev_per_atom,
            )
            max_met = max(
                el_rep.passivation.metallic_volume_fraction if abs(el_rep.thermodynamics.reaction_energy_mev_per_atom) > 25.0 else 0.0,
                sse_rep.passivation.metallic_volume_fraction if abs(sse_rep.thermodynamics.reaction_energy_mev_per_atom) > 25.0 else 0.0,
            )
            max_dv = max(
                abs(el_rep.mechanics.reaction_volume_change_pct),
                abs(sse_rep.mechanics.reaction_volume_change_pct),
            )

            # Viability score (0-100): dominated by the weaker of the two interfaces,
            # leaving headroom (15 pts) so ion transport, band gap, and cost differentiate top hits
            min_iface = min(el_rep.compatibility_score, sse_rep.compatibility_score)
            avg_iface = 0.5 * (el_rep.compatibility_score + sse_rep.compatibility_score)
            iface_term = 0.85 * (0.72 * min_iface + 0.28 * avg_iface)

            # Ion-transport score (0 to 10 pts): E_a <= 0.35 eV -> 10, E_a = 0.50 -> 6, E_a = 0.85 -> 0
            ea = cand.migration_barrier_ev if cand.migration_barrier_ev is not None else 0.55
            transport_term = max(-6.0, min(10.0, 10.0 - 20.0 * max(0.0, ea - 0.35)))

            # Electronic blocking score (0 to 5 pts): wide band gap prevents electron tunneling
            gap_term = min(5.0, max(0.0, (cand.band_gap - 2.0) * 1.1))

            # Mild cost/supply penalty for ultra-expensive elements (Ta, Sc, Ge, In)
            cost_penalty = min(8.0, supply.estimated_cost_usd_per_kg / 40.0)
            miec_penalty = 20.0 if (el_rep.passivation.miec_risk or sse_rep.passivation.miec_risk) else 0.0

            viability = max(
                0.0,
                min(100.0, iface_term + transport_term + gap_term - cost_penalty - miec_penalty),
            )

            rationale = (
                f"vs {el_entry.reduced_formula}: {el_rep.regime.value} ({el_rep.thermodynamics.reaction_energy_mev_per_atom:.0f} meV); "
                f"vs {sse_entry.reduced_formula}: {sse_rep.regime.value} ({sse_rep.thermodynamics.reaction_energy_mev_per_atom:.0f} meV); "
                f"E_g={cand.band_gap:.1f} eV, E_a={ea:.2f} eV, ~${supply.estimated_cost_usd_per_kg:.0f}/kg."
            )

            recs.append(
                CoatingRecommendation(
                    coating_name=cand.name,
                    coating_formula=cand.reduced_formula,
                    electrode_interface=el_rep,
                    sse_interface=sse_rep,
                    coating_band_gap_ev=cand.band_gap,
                    coating_migration_barrier_ev=cand.migration_barrier_ev,
                    supply_chain=supply,
                    worst_reaction_energy_mev=round(worst_de, 1),
                    max_metallic_vol_frac=round(max_met, 4),
                    max_abs_volume_change_pct=round(max_dv, 2),
                    viability_score=round(viability, 1),
                    rationale=rationale,
                )
            )

        _mark_pareto_optimal(recs)
        recs.sort(key=lambda r: (r.viability_score, r.pareto_optimal), reverse=True)
        return recs[:top_k]
