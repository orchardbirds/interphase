"""Comprehensive unit and integration test suite for `interphase`."""

from __future__ import annotations

from pathlib import Path

import pytest
from ase.calculators.lj import LennardJones
from pymatgen.core import Lattice, Structure
from typer.testing import CliRunner

from interphase import (
    CoatingRecommender,
    InterphaseRegime,
    InterphaseScreener,
    PhaseStore,
    calibrate_mlip_formation_energy,
    evaluate_cif_candidate,
    fit_elemental_reference_energies,
    generate_html_report,
    run_experimental_benchmark,
)
from interphase.cli import app
from interphase.engine.mlip import compute_ensemble_uncertainty_mev, estimate_bulk_modulus_gpa
from interphase.engine.transport import arrhenius_conductivity_s_cm, estimate_structure_transport


def test_phase_store_seeding_and_parquet_roundtrip(tmp_path: Path) -> None:
    store = PhaseStore(":memory:")
    assert store.count() >= 100
    assert store.resolve("LLZO") is not None
    assert store.resolve("Li6PS5Cl") is not None
    assert store.resolve("cur-LGPS") is not None

    pq_path = store.export_parquet(tmp_path / "phases.parquet")
    assert pq_path.exists()

    store2 = PhaseStore(":memory:", seed_curated=False)
    assert store2.count() == 0
    store2.import_parquet(pq_path)
    assert store2.count() == store.count()


def test_stratified_tie_line_separates_passivating_sei_from_miec() -> None:
    screener = InterphaseScreener()

    # Self-passivating argyrodite vs Li metal: deeply exothermic, 0% metallic -> PASSIVATING_SEI
    lpscl = screener.screen_pair("Li", "Li6PS5Cl")
    assert lpscl.thermodynamics.reaction_energy_mev_per_atom < -300.0
    assert lpscl.passivation.metallic_volume_fraction == 0.0
    assert lpscl.passivation.self_passivating is True
    assert lpscl.regime == InterphaseRegime.PASSIVATING_SEI
    assert lpscl.needs_coating is False

    # LGPS vs Li metal: stratified tie-line catches metallic Li15Ge4 -> MIEC_DEGRADATION
    lgps = screener.screen_pair("Li", "LGPS")
    assert lgps.passivation.miec_risk is True
    assert "Li15Ge4" in lgps.passivation.metallic_phases
    assert lgps.regime == InterphaseRegime.MIEC_DEGRADATION
    assert lgps.needs_coating is True

    # LATP vs Li metal: catches metallic TiP -> MIEC_DEGRADATION
    latp = screener.screen_pair("Li", "LATP")
    assert latp.passivation.miec_risk is True
    assert latp.regime == InterphaseRegime.MIEC_DEGRADATION

    # LLZO vs Li metal: near-zero driving force -> THERMODYNAMICALLY_STABLE + dendrite check passes
    llzo = screener.screen_pair("Li", "LLZO")
    assert llzo.regime == InterphaseRegime.THERMODYNAMICALLY_STABLE
    assert llzo.mechanics.dendrite_suppression_ok is True


def test_cathode_halide_vs_sulfide_compatibility() -> None:
    screener = InterphaseScreener()

    # Bare LCO | Li3InCl6 is stable
    lic = screener.screen_pair("LiCoO2", "Li3InCl6")
    assert lic.regime == InterphaseRegime.THERMODYNAMICALLY_STABLE
    assert lic.compatibility_score >= 90.0

    # Bare LCO | Li6PS5Cl forms metallic cobalt sulfides -> MIEC_DEGRADATION
    lpscl = screener.screen_pair("LiCoO2", "Li6PS5Cl")
    assert lpscl.regime == InterphaseRegime.MIEC_DEGRADATION
    assert lpscl.needs_coating is True


def test_coating_recommender_and_pareto_frontier() -> None:
    rec = CoatingRecommender()

    # Coatings for reactive LCO | Li6PS5Cl
    cathode_coatings = rec.recommend("LiCoO2", "Li6PS5Cl", top_k=8)
    assert len(cathode_coatings) >= 5
    assert any(c.pareto_optimal for c in cathode_coatings)
    assert cathode_coatings[0].viability_score > 80.0
    assert cathode_coatings[0].max_metallic_vol_frac == 0.0

    # Coatings for Li | LGPS should surface classic anode buffers (Li3BO3, LiF, Li3PO4)
    anode_coatings = rec.recommend("Li", "LGPS", top_k=6)
    top_names = {c.coating_name for c in anode_coatings[:5]}
    assert {"Li3BO3", "LiF", "Li3PO4"}.issubset(top_names)

    # Cost and element exclusion filters work
    cheap_only = rec.recommend("LiCoO2", "Li6PS5Cl", max_cost_usd_per_kg=50.0, exclude_elements={"Ta", "Nb"})
    assert all(c.supply_chain.estimated_cost_usd_per_kg <= 50.0 for c in cheap_only)
    assert all("Ta" not in c.coating_formula and "Nb" not in c.coating_formula for c in cheap_only)


def test_mlip_energy_calibration_and_cif_pipeline(tmp_path: Path) -> None:
    # Synthetic MLIP total energies shifted by known elemental offsets:
    # mu_Li = -1.90, mu_S = -4.10, mu_P = -5.40 (eV/atom)
    true_mu = {"Li": -1.90, "S": -4.10, "P": -5.40}
    refs = [
        ("Li", 0.0),
        ("S", 0.0),
        ("P", 0.0),
        ("Li2S", -1.49),
        ("Li3P", -0.79),
        ("Li3PS4", -1.25),
    ]
    pairs = []
    from pymatgen.core import Composition

    for formula, hf in refs:
        c = Composition(formula).fractional_composition
        e_mlip = hf + sum(float(frac) * true_mu[el.symbol] for el, frac in c.items())
        pairs.append((formula, e_mlip, hf))

    fitted_mu, rmse_mev = fit_elemental_reference_energies(pairs)
    assert rmse_mev < 1.0
    for el, val in true_mu.items():
        assert fitted_mu[el] == pytest.approx(val, abs=1e-2)

    # Predict calibrated dHf of a novel composition Li7P3S11
    novel_true_hf = -1.16
    c_novel = Composition("Li7P3S11").fractional_composition
    novel_mlip = novel_true_hf + sum(float(frac) * true_mu[el.symbol] for el, frac in c_novel.items())
    cal_hf = calibrate_mlip_formation_energy("Li7P3S11", novel_mlip, fitted_mu)
    assert cal_hf == pytest.approx(novel_true_hf, abs=1e-2)

    # Ensemble uncertainty
    assert compute_ensemble_uncertainty_mev([-4.00, -4.02, -3.98]) == pytest.approx(20.0, abs=0.1)

    # End-to-end CIF evaluation with a fast local ASE LennardJones calculator
    # Build simple rock-salt LiCl-like cubic cell
    struct = Structure(
        Lattice.cubic(5.14),
        ["Li", "Li", "Li", "Li", "Cl", "Cl", "Cl", "Cl"],
        [
            [0, 0, 0],
            [0.5, 0.5, 0],
            [0.5, 0, 0.5],
            [0, 0.5, 0.5],
            [0.5, 0.5, 0.5],
            [0, 0, 0.5],
            [0, 0.5, 0],
            [0.5, 0, 0],
        ],
    )
    cif_file = tmp_path / "test_licl.cif"
    struct.to(filename=str(cif_file))

    calc = LennardJones(sigma=2.5, epsilon=0.1, rc=6.0)
    b_mod = estimate_bulk_modulus_gpa(struct, calc)
    assert b_mod > 0.0

    eval_res = evaluate_cif_candidate(
        cif_file,
        working_ion="Li",
        calculator=calc,
        extra_calculators=[LennardJones(sigma=2.52, epsilon=0.105, rc=6.0)],
        formation_energy_override=-2.05,
        relax=False,
        estimate_bulk_modulus=True,
    )
    assert eval_res.entry.reduced_formula == "LiCl"
    assert eval_res.entry.bulk_modulus is not None
    assert eval_res.ensemble_uncertainty_mev is not None and eval_res.ensemble_uncertainty_mev > 0.0
    assert eval_res.transport.percolation_dimension == 3
    assert eval_res.transport.migration_barrier_ev is not None

    # Transport helper sanity check
    t = estimate_structure_transport(struct, working_ion="Li")
    assert t.percolation_dimension == 3
    assert arrhenius_conductivity_s_cm(0.25) > arrhenius_conductivity_s_cm(0.65)


def test_experimental_benchmark_beats_naive_thermo() -> None:
    summary = run_experimental_benchmark()
    assert summary.total_cases == 24
    assert summary.coupled_accuracy >= 0.90
    assert summary.coupled_accuracy > summary.naive_accuracy + 0.20
    assert summary.coupled_macro_f1 > summary.naive_macro_f1 + 0.25
    assert summary.coupled_binary_working_accuracy > summary.naive_binary_working_accuracy + 0.20


def test_obelix_conductivity_barrier_inversion() -> None:
    from interphase.data.obelix_ingest import conductivity_to_apparent_barrier_ev

    ea_fast = conductivity_to_apparent_barrier_ev(1e-2)
    ea_slow = conductivity_to_apparent_barrier_ev(1e-7)
    assert ea_fast is not None and ea_slow is not None
    assert 0.20 <= ea_fast <= 0.35
    assert ea_slow > ea_fast + 0.25
    assert conductivity_to_apparent_barrier_ev(0.0) is None


def test_ionic_blocking_sei_and_cosintering_temperature() -> None:
    from interphase.engine.passivation import evaluate_passivation
    from interphase.models import DecompositionProduct

    # Ion-conducting SEI (Li2S + Li3P + LiCl) -> low ionic resistance
    good_sei = evaluate_passivation(
        [
            DecompositionProduct(
                formula="Li2S", reduced_formula="Li2S", molar_fraction=0.6, atom_fraction=0.6,
                volume_fraction=0.65, band_gap=3.5, volume_per_atom=15.6, electronic_class="insulator"
            ),
            DecompositionProduct(
                formula="Li3P", reduced_formula="Li3P", molar_fraction=0.4, atom_fraction=0.4,
                volume_fraction=0.35, band_gap=0.72, volume_per_atom=14.3, electronic_class="narrow_semiconductor"
            ),
        ],
        reaction_energy_mev=-500.0,
        working_ion="Li",
    )
    assert good_sei.self_passivating is True
    assert good_sei.ionic_resistance_class == "low"

    # Ion-blocking SEI dominated by non-Li oxides (Al2O3 + La2O3) -> blocking!
    blocking_sei = evaluate_passivation(
        [
            DecompositionProduct(
                formula="Al2O3", reduced_formula="Al2O3", molar_fraction=0.6, atom_fraction=0.6,
                volume_fraction=0.65, band_gap=6.4, volume_per_atom=8.5, electronic_class="insulator"
            ),
            DecompositionProduct(
                formula="Li2O", reduced_formula="Li2O", molar_fraction=0.4, atom_fraction=0.4,
                volume_fraction=0.35, band_gap=5.3, volume_per_atom=8.3, electronic_class="insulator"
            ),
        ],
        reaction_energy_mev=-300.0,
        working_ion="Li",
    )
    assert blocking_sei.self_passivating is True
    assert blocking_sei.ionic_resistance_class == "blocking"
    assert "Al2O3" in blocking_sei.blocking_phases

    # Co-sintering temperature parameter runs cleanly
    screener = InterphaseScreener()
    rep_rt = screener.screen_pair("LiCoO2", "Li6PS5Cl", temperature_k=300.0, include_window=False)
    rep_ht = screener.screen_pair("LiCoO2", "Li6PS5Cl", temperature_k=1000.0, include_window=False)
    assert rep_ht.temperature_k == 1000.0
    assert rep_ht.thermodynamics.reaction_energy_mev_per_atom != rep_rt.thermodynamics.reaction_energy_mev_per_atom


def test_voltage_sweep_air_stability_and_webapp(tmp_path: Path) -> None:
    from interphase import evaluate_air_stability, generate_webapp_html

    screener = InterphaseScreener()
    sw = screener.sweep_voltage("LiCoO2", "Li3InCl6", vmin_v=2.5, vmax_v=4.6, steps=6)
    assert len(sw.points) == 6
    assert sw.points[0].voltage_v == pytest.approx(2.5)
    assert sw.points[-1].voltage_v == pytest.approx(4.6)

    store = PhaseStore(":memory:")
    air_sulfide = evaluate_air_stability(store, "Li6PS5Cl")
    air_lpo = evaluate_air_stability(store, "Li3PO4")
    assert air_sulfide.h2s_gas_risk is True
    assert air_sulfide.dry_room_grade == "toxic_h2s_hazard"
    assert air_lpo.dry_room_grade == "ambient_stable"

    # Interactive GitHub Pages web app build
    spa = generate_webapp_html(tmp_path / "index.html", store=store, chgnet_benchmark_path=None)
    assert spa.exists()
    html_txt = spa.read_text(encoding="utf-8")
    assert "Solid-State Battery Interface Explorer" in html_txt
    assert "Voltage Sweeps" in html_txt

    # CLI checks for new commands
    runner = CliRunner()
    r_sw = runner.invoke(app, ["sweep-voltage", "LiCoO2", "Li3InCl6", "--steps", "5"])
    assert r_sw.exit_code == 0
    assert "Voltage Sweep" in r_sw.stdout

    r_air = runner.invoke(app, ["air-check", "Li6PS5Cl"])
    assert r_air.exit_code == 0
    assert "TOXIC_H2S_HAZARD" in r_air.stdout


def test_cli_and_html_report(tmp_path: Path) -> None:
    runner = CliRunner()

    r1 = runner.invoke(app, ["screen", "Li", "Li6PS5Cl"])
    assert r1.exit_code == 0
    assert "PASSIVATING_SEI" in r1.stdout

    r2 = runner.invoke(app, ["coat", "LiCoO2", "Li6PS5Cl", "--top", "5"])
    assert r2.exit_code == 0
    assert "Li3PO4" in r2.stdout

    r3 = runner.invoke(app, ["benchmark"])
    assert r3.exit_code == 0
    assert "Coupled interphase engine" in r3.stdout

    html_out = tmp_path / "dashboard.html"
    r4 = runner.invoke(app, ["report", "--out", str(html_out)])
    assert r4.exit_code == 0
    assert html_out.exists()
    content = html_out.read_text(encoding="utf-8")
    assert "Solid-State Battery Interface Dashboard" in content
    assert "Li6PS5Cl" in content

    # Direct helper check
    p2 = generate_html_report(tmp_path / "na_dashboard.html", working_ion="Na", coating_target=("NaCoO2", "Na3PS4"))
    assert p2.exists()
