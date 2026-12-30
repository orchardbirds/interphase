"""Ion transport estimation: Arrhenius conductivity, optional BVSE (bvlain), and CIF percolation."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from interphase.data.elements import IONIC_RADIUS_A
from interphase.models import PhaseEntry, TransportResult

if TYPE_CHECKING:
    from pymatgen.core import Structure

KB_EV_PER_K = 8.617333262e-5
# Typical solid-state ionic conductivity pre-exponential factor sigma_0 * T (S K / cm)
DEFAULT_PREFACTOR_S_K_CM = 1.0e5


def arrhenius_conductivity_s_cm(
    migration_barrier_ev: float,
    temperature_k: float = 300.0,
    prefactor_s_k_cm: float = DEFAULT_PREFACTOR_S_K_CM,
) -> float:
    """Estimate room-temperature ionic conductivity via sigma = (sigma_0 / T) * exp(-E_a / kT)."""
    exponent = -migration_barrier_ev / (KB_EV_PER_K * temperature_k)
    return float((prefactor_s_k_cm / temperature_k) * math.exp(max(exponent, -100.0)))


def estimate_transport_from_entry(entry: PhaseEntry, working_ion: str) -> TransportResult:
    """Return transport metrics from cached/curated migration barrier if available."""
    if entry.migration_barrier_ev is not None:
        sigma = arrhenius_conductivity_s_cm(entry.migration_barrier_ev)
        return TransportResult(
            working_ion=working_ion,
            migration_barrier_ev=round(entry.migration_barrier_ev, 3),
            estimated_conductivity_s_cm=sigma,
            method="curated_or_cached",
        )
    return TransportResult(working_ion=working_ion, method="unavailable")


def estimate_structure_transport(
    structure: Structure,
    working_ion: str = "Li",
    *,
    grid_resolution_a: float = 0.25,
) -> TransportResult:
    """Estimate ion migration barrier and percolation dimensionality from a crystal Structure.

    Uses `bvlain` (Bond Valence Sum Energy) if installed; otherwise falls back to a fast
    pure-Python geometric ion-hopping network heuristic using mobile-ion connectivity and
    bottleneck clearance radii.
    """
    mobile_indices = [
        i for i, site in enumerate(structure) if site.specie.symbol == working_ion
    ]
    if not mobile_indices:
        return TransportResult(
            working_ion=working_ion,
            migration_barrier_ev=None,
            estimated_conductivity_s_cm=None,
            method="no_mobile_ion",
            percolation_dimension=0,
        )

    # 1. Try optional bvlain backend for full 3D BVSE landscape
    try:
        from bvlain import Lain  # type: ignore

        calc = Lain(verbose=False)
        calc.read_structure(structure)
        calc.bvse_distribution(mobile_ion=f"{working_ion}+", r_cut=8.0, resolution=grid_resolution_a)
        barriers = calc.percolation_barriers(encut=5.0)
        e_1d = float(barriers.get("E_1D", 5.0))
        e_2d = float(barriers.get("E_2D", 5.0))
        e_3d = float(barriers.get("E_3D", 5.0))
        ea = min(e_1d, e_2d, e_3d)
        dim = 3 if e_3d <= ea + 0.15 else (2 if e_2d <= ea + 0.15 else 1)
        return TransportResult(
            working_ion=working_ion,
            migration_barrier_ev=round(ea, 3),
            estimated_conductivity_s_cm=arrhenius_conductivity_s_cm(ea),
            method="bvlain_bvse",
            percolation_dimension=dim,
        )
    except Exception:
        pass

    # 2. Fast built-in geometric hopping-network + bottleneck clearance heuristic
    # Finds nearest mobile-ion hop distances and checks midpoint clearance to framework atoms
    cutoff = 5.5
    hop_distances: list[float] = []
    hop_clearances: list[float] = []
    periodic_axes_connected = np.zeros(3, dtype=bool)

    r_mobile = IONIC_RADIUS_A.get(working_ion, 0.85)
    framework_indices = [i for i in range(len(structure)) if i not in set(mobile_indices)]

    for idx in mobile_indices:
        site = structure[idx]
        neighbors = structure.get_neighbors(site, r=cutoff)
        for nb in neighbors:
            if nb.specie.symbol != working_ion or nb.nn_distance < 0.5:
                continue
            hop_distances.append(float(nb.nn_distance))
            # Check if hop crosses a periodic boundary along each lattice axis
            img = np.asarray(nb.image, dtype=int)
            periodic_axes_connected |= img != 0

            # Midpoint clearance to nearest framework atom
            mid_cart = 0.5 * (site.coords + nb.coords)
            if framework_indices:
                mid_frac = structure.lattice.get_fractional_coords(mid_cart)
                fw_fracs = np.array([structure[fi].frac_coords for fi in framework_indices])
                dists = structure.lattice.get_all_distances(mid_frac[None, :], fw_fracs)[0]
                min_fw_idx = int(np.argmin(dists))
                fw_sym = structure[framework_indices[min_fw_idx]].specie.symbol
                r_fw = IONIC_RADIUS_A.get(fw_sym, 1.40)
                clearance = float(dists[min_fw_idx]) - (r_mobile + r_fw)
                hop_clearances.append(clearance)

    if not hop_distances:
        return TransportResult(
            working_ion=working_ion,
            migration_barrier_ev=1.5,
            estimated_conductivity_s_cm=arrhenius_conductivity_s_cm(1.5),
            method="geometric_heuristic",
            percolation_dimension=0,
        )

    min_hop = float(np.percentile(hop_distances, 25))
    median_clearance = float(np.median(hop_clearances)) if hop_clearances else 0.0

    # Empirical geometric proxy (eV): short hops + open anion bottlenecks -> lower E_a
    # Anchored so ~3.0 A hop with open bottleneck yields ~0.30 eV, cramped/long yields >0.7 eV
    ea_est = 0.28 + 0.14 * max(0.0, min_hop - 2.6) + 0.45 * max(0.0, -median_clearance)
    ea_est = float(np.clip(ea_est, 0.18, 1.60))
    dim = int(np.sum(periodic_axes_connected))

    return TransportResult(
        working_ion=working_ion,
        migration_barrier_ev=round(ea_est, 3),
        estimated_conductivity_s_cm=arrhenius_conductivity_s_cm(ea_est),
        method="geometric_heuristic",
        percolation_dimension=dim,
    )
