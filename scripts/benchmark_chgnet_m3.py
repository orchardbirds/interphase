"""Live Apple Silicon (M3) CHGNet benchmark on real OBELiX experimental CIF structures.

Measures:
  1. Single-point inference latency (ms/structure and ms/atom)
  2. Full cell + atomic position BFGS relaxation time (s)
  3. 3-point finite-strain bulk modulus B (GPa)
  4. Live Ridge elemental reference calibration aligning CHGNet energies to MP dHf (meV/atom RMSE)
  5. End-to-end coupled interface screening of CHGNet-evaluated OBELiX SSEs vs. Li and LiCoO2

Run:
    uv run python scripts/benchmark_chgnet_m3.py
"""

from __future__ import annotations

import json
import platform
import time
import warnings
from pathlib import Path

import torch
from ase.build import bulk
from ase.filters import FrechetCellFilter
from ase.optimize import BFGS
from chgnet.model.dynamics import CHGNetCalculator
from pymatgen.core import Lattice, Structure
from pymatgen.io.ase import AseAtomsAdaptor

from interphase.cache import PhaseStore
from interphase.engine.mlip import (
    calibrate_mlip_formation_energy,
    estimate_bulk_modulus_gpa,
    fit_elemental_reference_energies,
)
from interphase.engine.screener import InterphaseScreener
from interphase.engine.transport import estimate_structure_transport
from interphase.models import MaterialRole, PhaseEntry

warnings.filterwarnings("ignore")

TARGET_OBELIX_IDS = [
    ("obelix-4p7", "Li3ClO", 4.5),       # Anti-perovskite superionic conductor
    ("obelix-mdp", "Li7P3S11", 2.9),     # Glass-ceramic sulfide superionic conductor
    ("obelix-11b", "Li3P", 0.72),        # Fast Li+ conductor / SEI phase
    ("obelix-gvd", "Li3N", 1.3),         # Anode-stable nitride conductor
    ("obelix-p81", "LiAlCl4", 5.6),      # Halide SSE
    ("obelix-0iv", "Li2PS3", 2.5),       # Li4P2S6 thiophosphate
    ("obelix-b4c", "Li4SiS4", 3.1),      # Thiosilicate SSE
    ("obelix-bv2", "LiYO2", 5.2),        # Oxide phase
]


def _make_simple_reference_structures() -> list[tuple[str, Structure, float]]:
    """Construct simple ordered reference crystal structures for CHGNet calibration."""
    adaptor = AseAtomsAdaptor()
    refs: list[tuple[str, Structure, float]] = [
        ("Li", adaptor.get_structure(bulk("Li", "bcc", a=3.49)), 0.0),
        ("Al", adaptor.get_structure(bulk("Al", "fcc", a=4.05)), 0.0),
        ("Si", adaptor.get_structure(bulk("Si", "diamond", a=5.43)), 0.0),
        # Antifluorite Li2O (Fm-3m, a=4.62 A)
        (
            "Li2O",
            Structure.from_spacegroup(
                "Fm-3m",
                Lattice.cubic(4.62),
                ["O", "Li"],
                [[0, 0, 0], [0.25, 0.25, 0.25]],
            ),
            -2.07,
        ),
        # Antifluorite Li2S (Fm-3m, a=5.71 A)
        (
            "Li2S",
            Structure.from_spacegroup(
                "Fm-3m",
                Lattice.cubic(5.71),
                ["S", "Li"],
                [[0, 0, 0], [0.25, 0.25, 0.25]],
            ),
            -1.49,
        ),
        # Rocksalt LiCl (Fm-3m, a=5.14 A)
        (
            "LiCl",
            Structure.from_spacegroup(
                "Fm-3m",
                Lattice.cubic(5.14),
                ["Li", "Cl"],
                [[0, 0, 0], [0.5, 0.5, 0.5]],
            ),
            -2.06,
        ),
    ]
    return refs


def run_benchmark(db_path: Path, out_json: Path) -> dict:
    store = PhaseStore(db_path)
    device = "mps" if (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()) else "cpu"
    print(f"Host: {platform.platform()} | Machine: {platform.machine()} | PyTorch {torch.__version__} | Device: {device}")

    t_load0 = time.perf_counter()
    calc = CHGNetCalculator(use_device=device)
    load_sec = round(time.perf_counter() - t_load0, 2)
    print(f"Loaded CHGNetCalculator on {device} in {load_sec:.2f}s")

    adaptor = AseAtomsAdaptor()

    # 1. Evaluate simple reference crystals + OBELiX phases that have curated DFT dHf for calibration
    calibration_pairs: list[tuple[str, float, float]] = []
    for formula, struct, ref_hf in _make_simple_reference_structures():
        atoms = adaptor.get_atoms(struct)
        atoms.calc = calc
        e_at = float(atoms.get_potential_energy()) / len(atoms)
        calibration_pairs.append((formula, e_at, ref_hf))

    # 2. Benchmark real OBELiX CIFs
    results: list[dict] = []
    for oid, label, est_gap in TARGET_OBELIX_IDS:
        row = store.con.execute(
            "SELECT reduced_formula, chemsys, conductivity_s_cm, apparent_ea_ev, space_group, structure_cif "
            "FROM obelix_experimental WHERE obelix_id = ?",
            [oid],
        ).fetchone()
        if row is None or not row[5]:
            continue
        reduced, chemsys, sigma, exp_ea, sg, cif_str = row
        struct = Structure.from_str(cif_str, fmt="cif")
        atoms = adaptor.get_atoms(struct)
        atoms.calc = calc
        n_atoms = len(atoms)

        # Single-point inference timing
        t0 = time.perf_counter()
        e_sp = float(atoms.get_potential_energy()) / n_atoms
        sp_ms = (time.perf_counter() - t0) * 1000.0

        # Geometry relaxation timing (capped at 35 steps for fast screening tier)
        t1 = time.perf_counter()
        opt = BFGS(FrechetCellFilter(atoms), logfile=None)
        opt.run(fmax=0.05, steps=35)
        relax_sec = time.perf_counter() - t1
        e_rel = float(atoms.get_potential_energy()) / n_atoms
        rel_struct = adaptor.get_structure(atoms)

        # Bulk modulus via 3-point volumetric finite strain
        t2 = time.perf_counter()
        b_gpa = estimate_bulk_modulus_gpa(rel_struct, calc)
        bm_sec = time.perf_counter() - t2

        # Geometric ion transport proxy
        transport = estimate_structure_transport(rel_struct, working_ion="Li")

        # Add to calibration pool if DFT reference exists in curated store
        cur_match = store.resolve(reduced)
        if cur_match is not None and cur_match.source == "curated":
            calibration_pairs.append((reduced, e_rel, cur_match.formation_energy_per_atom))

        results.append(
            {
                "obelix_id": oid,
                "label": label,
                "reduced_formula": reduced,
                "chemsys": chemsys,
                "n_atoms": n_atoms,
                "space_group": sg,
                "exp_sigma_s_cm": sigma,
                "exp_ea_ev": exp_ea,
                "geom_ea_ev": transport.migration_barrier_ev,
                "percolation_dim": transport.percolation_dimension,
                "sp_ms": round(sp_ms, 1),
                "sp_ms_per_atom": round(sp_ms / n_atoms, 2),
                "relax_sec": round(relax_sec, 2),
                "relax_steps": int(opt.nsteps),
                "bulk_mod_sec": round(bm_sec, 2),
                "chgnet_e_sp_ev_at": round(e_sp, 4),
                "chgnet_e_rel_ev_at": round(e_rel, 4),
                "chgnet_bulk_modulus_gpa": b_gpa,
                "vol_per_atom": round(float(rel_struct.volume / n_atoms), 3),
                "est_band_gap_ev": est_gap,
                "curated_ref_hf": cur_match.formation_energy_per_atom if (cur_match and cur_match.source == "curated") else None,
            }
        )
        print(
            f"  {oid:10s} | {reduced:10s} ({n_atoms:2d} at) | SP={sp_ms:5.1f} ms | "
            f"Relax={relax_sec:4.2f}s ({opt.nsteps:2d} steps) | B={b_gpa:5.1f} GPa | "
            f"E_rel={e_rel:.3f} eV/at"
        )

    # 3. Fit Ridge elemental reference calibration across evaluated crystals
    elemental_refs, cal_rmse_mev = fit_elemental_reference_energies(calibration_pairs)
    print(f"\nLive CHGNet -> MP dHf Calibration RMSE: {cal_rmse_mev:.1f} meV/atom across {len(calibration_pairs)} phases")
    print(f"Fitted elemental refs: { {k: round(v, 3) for k, v in elemental_refs.items()} }")

    # 4. Screen calibrated OBELiX candidates vs Li metal & LiCoO2
    screener = InterphaseScreener(store)
    for r in results:
        els = set(r["chemsys"].split("-"))
        if els.issubset(elemental_refs.keys()):
            cal_hf = calibrate_mlip_formation_energy(
                r["reduced_formula"], r["chgnet_e_rel_ev_at"], elemental_refs
            )
            r["calibrated_hf_ev_at"] = round(cal_hf, 4)
            entry = PhaseEntry(
                entry_id=f"mlip-{r['obelix_id']}",
                name=f"{r['reduced_formula']} (OBELiX+CHGNet)",
                formula=r["reduced_formula"],
                reduced_formula=r["reduced_formula"],
                chemsys=r["chemsys"],
                role=MaterialRole.SSE,
                working_ion="Li",
                formation_energy_per_atom=cal_hf,
                band_gap=r["est_band_gap_ev"],
                volume_per_atom=r["vol_per_atom"],
                bulk_modulus=r["chgnet_bulk_modulus_gpa"],
                shear_modulus=round(r["chgnet_bulk_modulus_gpa"] * 0.45, 1),
                migration_barrier_ev=r["exp_ea_ev"],
                source="obelix+chgnet",
            )
            li_rep = screener.screen_pair("Li", entry, working_ion="Li", extra_entries=[entry], include_window=False)
            lco_rep = screener.screen_pair("LiCoO2", entry, working_ion="Li", extra_entries=[entry], include_window=False)
            r["vs_Li_regime"] = li_rep.regime.value
            r["vs_Li_score"] = li_rep.compatibility_score
            r["vs_Li_dE_meV"] = li_rep.thermodynamics.reaction_energy_mev_per_atom
            r["vs_LCO_regime"] = lco_rep.regime.value
            r["vs_LCO_score"] = lco_rep.compatibility_score
            r["vs_LCO_dE_meV"] = lco_rep.thermodynamics.reaction_energy_mev_per_atom

    payload = {
        "hardware": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "torch_version": torch.__version__,
            "device": device,
            "chgnet_load_sec": load_sec,
        },
        "calibration": {
            "n_reference_phases": len(calibration_pairs),
            "rmse_mev_per_atom": cal_rmse_mev,
            "elemental_refs_ev_per_atom": {k: round(v, 4) for k, v in elemental_refs.items()},
        },
        "structures": results,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved live M3 CHGNet benchmark to {out_json}")
    return payload


if __name__ == "__main__":
    run_benchmark(
        Path(".interphase_cache/battery_phases.duckdb"),
        Path("benchmarks/m3_chgnet_results.json"),
    )
