"""MLIP adapter, Apple Silicon device routing, and MLIP-to-MP energy reference calibration.

Solves a critical pitfall in screening novel CIFs: raw universal MLIP energies (MACE, CHGNet,
ORB, MatterSim) use different pseudopotential/functional baselines than Materials Project
GGA/GGA+U formation energies. `calibrate_mlip_formation_energy` aligns raw MLIP total energies
onto the local PhaseStore reference scale using Ridge-regularized elemental chemical potentials.
"""

from __future__ import annotations

import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from ase.filters import FrechetCellFilter
from ase.optimize import BFGS
from pymatgen.core import Composition, Structure
from pymatgen.io.ase import AseAtomsAdaptor

from interphase.engine.transport import estimate_structure_transport
from interphase.models import MaterialRole, PhaseEntry, TransportResult


def select_device(preferred: str = "auto", *, allow_mps: bool = True) -> str:
    """Select compute device with safe Apple Silicon (MPS/CPU) routing."""
    if preferred != "auto":
        return preferred
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if allow_mps and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            # Apple Silicon MPS works well for CHGNet; equivariant ops may still opt for CPU
            return "mps"
    except ImportError:
        pass
    return "cpu"


def load_mlip_calculator(backend: str = "chgnet", device: str = "auto") -> Any:
    """Load an optional ASE-compatible universal MLIP calculator."""
    name = backend.lower().strip()
    if name == "chgnet":
        try:
            from chgnet.model.dynamics import CHGNetCalculator  # type: ignore

            dev = select_device(device, allow_mps=True)
            return CHGNetCalculator(use_device=dev)
        except ImportError as exc:
            raise RuntimeError(
                "CHGNet is not installed. Install with `pip install 'ssb-interphase[mlip]'`."
            ) from exc

    if name == "mace":
        try:
            from mace.calculators import mace_mp  # type: ignore

            # MACE/e3nn ops on macOS arm64 are most reliable on CPU unless explicitly forced
            dev = select_device(device, allow_mps=(platform.system() != "Darwin"))
            return mace_mp(model="medium", device=dev, default_dtype="float32")
        except ImportError as exc:
            raise RuntimeError(
                "mace-torch is not installed. Install with `pip install 'ssb-interphase[mace]'`."
            ) from exc

    if name == "orb":
        try:
            from orb_models.forcefield import pretrained  # type: ignore
            from orb_models.forcefield.calculator import ORBCalculator  # type: ignore

            dev = select_device(device, allow_mps=True)
            orbff = pretrained.orb_v2(device=dev)
            return ORBCalculator(orbff, device=dev)
        except ImportError as exc:
            raise RuntimeError(
                "orb-models is not installed. Install with `uv pip install orb-models`."
            ) from exc

    raise ValueError(f"Unsupported MLIP backend '{backend}'. Expected: chgnet | mace | orb.")


def fit_elemental_reference_energies(
    calibration_pairs: list[tuple[str, float, float]],
    *,
    ridge_alpha: float = 1e-4,
) -> tuple[dict[str, float], float]:
    """Fit per-element reference energies mu_e (eV/atom) aligning MLIP energies to MP dHf.

    Each item in `calibration_pairs` is `(formula, mlip_energy_per_atom, ref_hf_per_atom)`.
    We solve:
        mlip_e_per_atom - ref_hf_per_atom ≈ sum_e x_e * mu_e
    so that for any new structure with composition fractions x_e:
        calibrated_hf_per_atom = mlip_e_per_atom - sum_e x_e * mu_e

    Returns `(element_refs, rmse_mev_per_atom)`.
    """
    if not calibration_pairs:
        raise ValueError("calibration_pairs must not be empty.")

    comps = [Composition(f).fractional_composition for f, _, _ in calibration_pairs]
    elements = sorted({el.symbol for c in comps for el in c.elements})
    el_idx = {el: i for i, el in enumerate(elements)}

    n = len(calibration_pairs)
    m = len(elements)
    X = np.zeros((n, m), dtype=float)
    y = np.zeros(n, dtype=float)

    for row, (comp, (_, e_mlip, hf_ref)) in enumerate(zip(comps, calibration_pairs, strict=True)):
        for el, frac in comp.items():
            X[row, el_idx[el.symbol]] = float(frac)
        y[row] = float(e_mlip) - float(hf_ref)

    # Ridge-regularized normal equations: (X^T X + alpha I) mu = X^T y
    lhs = X.T @ X + ridge_alpha * np.eye(m)
    rhs = X.T @ y
    mu = np.linalg.solve(lhs, rhs)

    pred = X @ mu
    rmse_mev = float(np.sqrt(np.mean((pred - y) ** 2)) * 1000.0)
    return {el: float(mu[i]) for i, el in enumerate(elements)}, round(rmse_mev, 2)


def calibrate_mlip_formation_energy(
    formula: str,
    mlip_energy_per_atom: float,
    elemental_refs: dict[str, float],
) -> float:
    """Convert raw MLIP total energy/atom into calibrated formation energy (eV/atom)."""
    comp = Composition(formula).fractional_composition
    missing = [el.symbol for el in comp.elements if el.symbol not in elemental_refs]
    if missing:
        raise KeyError(
            f"Missing elemental reference energies for {missing}. "
            "Include reference phases containing these elements in calibration."
        )
    ref_sum = sum(float(frac) * elemental_refs[el.symbol] for el, frac in comp.items())
    return float(mlip_energy_per_atom) - ref_sum


def compute_ensemble_uncertainty_mev(energies_per_atom: list[float]) -> float:
    """Compute standard deviation across an ensemble of MLIP calculators (meV/atom)."""
    if len(energies_per_atom) < 2:
        return 0.0
    return round(float(np.std(energies_per_atom, ddof=1) * 1000.0), 2)


def estimate_bulk_modulus_gpa(
    structure: Structure,
    calculator: Any,
    *,
    strain_amplitude: float = 0.02,
) -> float:
    """Estimate isotropic bulk modulus B (GPa) via 3-point volumetric finite strain."""
    adaptor = AseAtomsAdaptor()
    scales = [1.0 - strain_amplitude, 1.0, 1.0 + strain_amplitude]
    vols: list[float] = []
    energies: list[float] = []

    for s in scales:
        s_struct = structure.copy()
        s_struct.scale_lattice(structure.volume * (s**3))
        atoms = adaptor.get_atoms(s_struct)
        atoms.calc = calculator
        energies.append(float(atoms.get_potential_energy()))
        vols.append(float(s_struct.volume))

    # Quadratic E(V) = a V^2 + b V + c => B = V0 * d^2E/dV^2 = 2 * a * V0 (eV/A^3 -> GPa: * 160.21766)
    coeffs = np.polyfit(vols, energies, deg=2)
    d2e_dv2 = 2.0 * float(coeffs[0])
    v0 = vols[1]
    b_gpa = max(1.0, v0 * d2e_dv2 * 160.2176634)
    return round(float(b_gpa), 1)


@dataclass
class CIFEvaluationResult:
    """Output from evaluating a novel CIF structure via optional MLIP + transport proxy."""

    entry: PhaseEntry
    transport: TransportResult
    relaxed: bool = False
    mlip_backend: str | None = None
    ensemble_uncertainty_mev: float | None = None
    notes: list[str] = field(default_factory=list)


def evaluate_cif_candidate(
    cif_path: str | Path,
    *,
    working_ion: str = "Li",
    assumed_band_gap_ev: float = 3.5,
    formation_energy_override: float | None = None,
    calculator: Any | None = None,
    extra_calculators: list[Any] | None = None,
    elemental_refs: dict[str, float] | None = None,
    relax: bool = True,
    relax_fmax: float = 0.05,
    relax_steps: int = 80,
    estimate_bulk_modulus: bool = False,
    role: MaterialRole = MaterialRole.CANDIDATE,
) -> CIFEvaluationResult:
    """Load a user CIF, optionally relax with an MLIP, calibrate energy, and estimate transport."""
    path = Path(cif_path)
    structure = Structure.from_file(path)
    notes: list[str] = []
    relaxed = False
    uncertainty_mev: float | None = None
    bulk_mod: float | None = None
    backend_name: str | None = None

    if calculator is not None:
        backend_name = type(calculator).__name__
        adaptor = AseAtomsAdaptor()
        atoms = adaptor.get_atoms(structure)
        atoms.calc = calculator
        if relax:
            opt = BFGS(FrechetCellFilter(atoms), logfile=None)
            opt.run(fmax=relax_fmax, steps=relax_steps)
            structure = adaptor.get_structure(atoms)
            relaxed = True
        e_per_atom = float(atoms.get_potential_energy()) / len(atoms)

        if extra_calculators:
            ens_energies = [e_per_atom]
            for extra_calc in extra_calculators:
                a_copy = atoms.copy()
                a_copy.calc = extra_calc
                ens_energies.append(float(a_copy.get_potential_energy()) / len(a_copy))
            uncertainty_mev = compute_ensemble_uncertainty_mev(ens_energies)

        if formation_energy_override is not None:
            hf = formation_energy_override
        elif elemental_refs is not None:
            hf = calibrate_mlip_formation_energy(
                structure.composition.reduced_formula, e_per_atom, elemental_refs
            )
        else:
            hf = e_per_atom
            notes.append(
                "No elemental_refs provided: raw MLIP energy/atom used directly (supply elemental_refs for MP hull alignment)."
            )

        if estimate_bulk_modulus:
            bulk_mod = estimate_bulk_modulus_gpa(structure, calculator)
    else:
        if formation_energy_override is None:
            raise ValueError(
                "Provide either an ASE MLIP `calculator` or `formation_energy_override` (eV/atom)."
            )
        hf = formation_energy_override

    transport = estimate_structure_transport(structure, working_ion=working_ion)
    comp = structure.composition
    chemsys = "-".join(sorted(el.symbol for el in comp.elements))
    entry = PhaseEntry(
        entry_id=f"cif-{path.stem}",
        name=f"{comp.reduced_formula} ({path.name})",
        formula=comp.formula.replace(" ", ""),
        reduced_formula=comp.reduced_formula,
        chemsys=chemsys,
        role=role,
        working_ion=working_ion,
        formation_energy_per_atom=round(float(hf), 4),
        band_gap=assumed_band_gap_ev,
        volume_per_atom=round(float(structure.volume / len(structure)), 3),
        bulk_modulus=bulk_mod,
        shear_modulus=round(bulk_mod * 0.45, 1) if bulk_mod is not None else None,
        migration_barrier_ev=transport.migration_barrier_ev,
        source=f"cif:{backend_name or 'user'}",
        structure_cif=structure.to(fmt="cif"),
    )

    return CIFEvaluationResult(
        entry=entry,
        transport=transport,
        relaxed=relaxed,
        mlip_backend=backend_name,
        ensemble_uncertainty_mev=uncertainty_mev,
        notes=notes,
    )
