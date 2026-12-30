"""Importer for the OBELiX experimental solid-state electrolyte dataset (NRC-Mila/OBELiX).

OBELiX provides ~600 experimentally synthesized lithium solid-state electrolytes with
measured room-temperature ionic conductivities (S/cm) and ~320 crystallographic CIFs.
This module ingests OBELiX into the local DuckDB `PhaseStore` and cross-references
experimental conductivities with thermodynamic phase entries.
"""

from __future__ import annotations

import math
import warnings
from pathlib import Path
from typing import Any

from pymatgen.core import Composition

from interphase.cache import PhaseStore
from interphase.engine.transport import DEFAULT_PREFACTOR_S_K_CM, KB_EV_PER_K
from interphase.models import MaterialRole, PhaseEntry


def conductivity_to_apparent_barrier_ev(
    sigma_s_cm: float,
    temperature_k: float = 300.0,
    prefactor_s_k_cm: float = DEFAULT_PREFACTOR_S_K_CM,
) -> float | None:
    """Invert Arrhenius relation to estimate apparent E_a (eV) from room-T conductivity."""
    if sigma_s_cm is None or sigma_s_cm <= 0.0 or math.isnan(sigma_s_cm):
        return None
    ratio = (sigma_s_cm * temperature_k) / prefactor_s_k_cm
    if ratio <= 0.0:
        return None
    ea = -KB_EV_PER_K * temperature_k * math.log(ratio)
    return round(max(0.10, min(1.50, ea)), 3)


def import_obelix_to_store(
    store: PhaseStore,
    *,
    data_path: str | Path = ".interphase_cache/obelix_raw",
    only_with_cifs: bool = False,
    min_conductivity_s_cm: float = 1e-9,
    max_entries: int | None = None,
) -> dict[str, Any]:
    """Load OBELiX via `obelix-data` and store experimental SSE metadata + CIFs in DuckDB.

    For entries whose reduced composition already exists in the `phases` table (e.g., from
    Materials Project or curated DFT data), updates their `migration_barrier_ev` and
    `structure_cif` with real experimental values. Also stores the full OBELiX table in
    `obelix_experimental` inside the same DuckDB database for direct SQL / screening queries.
    """
    try:
        from obelix import OBELiX  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "obelix-data is not installed. Install with `pip install 'ssb-interphase[obelix]'`."
        ) from exc

    raw_dir = Path(data_path)
    raw_dir.parent.mkdir(parents=True, exist_ok=True)
    # OBELiX only auto-downloads if data_path does not exist yet
    if raw_dir.exists() and not (raw_dir / "all.csv").exists() and not (raw_dir / "raw.xlsx").exists():
        import shutil

        shutil.rmtree(raw_dir)
    dataset = OBELiX(data_path=str(raw_dir), no_cifs=False)

    # Create dedicated experimental table in DuckDB
    store.con.execute(
        """
        CREATE TABLE IF NOT EXISTS obelix_experimental (
            obelix_id VARCHAR PRIMARY KEY,
            raw_composition VARCHAR,
            reduced_formula VARCHAR NOT NULL,
            chemsys VARCHAR NOT NULL,
            conductivity_s_cm DOUBLE,
            apparent_ea_ev DOUBLE,
            space_group VARCHAR,
            has_cif BOOLEAN NOT NULL,
            volume_per_atom DOUBLE,
            structure_cif VARCHAR
        );
        CREATE INDEX IF NOT EXISTS idx_obelix_reduced ON obelix_experimental(reduced_formula);
        """
    )

    df = dataset.dataframe
    rows_to_insert: list[tuple] = []
    matched_phases = 0
    with_cifs_count = 0

    for idx in range(len(dataset)):
        if max_entries is not None and len(rows_to_insert) >= max_entries:
            break
        rec = dataset[idx]
        raw_comp = str(
            rec.get("Reduced Composition")
            or rec.get("Composition")
            or df.iloc[idx].get("Reduced Composition", "")
        ).strip()
        if not raw_comp or raw_comp == "nan":
            continue

        try:
            comp = Composition(raw_comp)
            reduced = comp.reduced_formula
            chemsys = "-".join(sorted(el.symbol for el in comp.elements))
        except Exception:
            continue

        sigma_val = rec.get("Ionic conductivity (S cm-1)")
        try:
            sigma = float(sigma_val) if sigma_val is not None else float("nan")
        except (TypeError, ValueError):
            sigma = float("nan")
        if math.isnan(sigma) or sigma < min_conductivity_s_cm:
            continue

        structure = rec.get("structure")
        has_cif = structure is not None
        if only_with_cifs and not has_cif:
            continue

        cif_str: str | None = None
        vol_per_atom: float | None = None
        if has_cif:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    cif_str = structure.to(fmt="cif")
                vol_per_atom = round(float(structure.volume) / float(len(structure)), 3)
                with_cifs_count += 1
            except Exception:
                has_cif = False

        ea = conductivity_to_apparent_barrier_ev(sigma)
        sg = str(rec.get("Space group", "") or "")
        oid = f"obelix-{rec.get('ID', idx)}"

        rows_to_insert.append(
            (oid, raw_comp, reduced, chemsys, sigma, ea, sg, has_cif, vol_per_atom, cif_str)
        )

        # Cross-enrich existing PhaseStore entry if reduced_formula matches
        existing = store.resolve(reduced)
        if existing is not None:
            updated = existing.model_copy(
                update={
                    "migration_barrier_ev": ea if ea is not None else existing.migration_barrier_ev,
                    "structure_cif": cif_str or existing.structure_cif,
                    "notes": (
                        f"{existing.notes}; OBELiX exp sigma={sigma:.2e} S/cm"
                        if existing.notes
                        else f"OBELiX exp sigma={sigma:.2e} S/cm"
                    ),
                }
            )
            store.upsert_entries([updated])
            matched_phases += 1

    if rows_to_insert:
        store.con.executemany(
            """
            INSERT OR REPLACE INTO obelix_experimental VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            rows_to_insert,
        )

    return {
        "imported_obelix_rows": len(rows_to_insert),
        "entries_with_cifs": with_cifs_count,
        "enriched_thermodynamic_phases": matched_phases,
    }


def query_obelix_top_conductors(
    store: PhaseStore,
    *,
    min_conductivity_s_cm: float = 1e-4,
    only_with_cif: bool = True,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Query top room-temperature experimental superionic conductors from DuckDB."""
    cif_clause = "AND has_cif = TRUE" if only_with_cif else ""
    rows = store.con.execute(
        f"""
        SELECT obelix_id, reduced_formula, chemsys, conductivity_s_cm, apparent_ea_ev,
               space_group, volume_per_atom, has_cif, structure_cif
        FROM obelix_experimental
        WHERE conductivity_s_cm >= ? {cif_clause}
        ORDER BY conductivity_s_cm DESC
        LIMIT ?
        """,
        [min_conductivity_s_cm, limit],
    ).fetchall()
    return [
        {
            "obelix_id": r[0],
            "reduced_formula": r[1],
            "chemsys": r[2],
            "conductivity_s_cm": r[3],
            "apparent_ea_ev": r[4],
            "space_group": r[5],
            "volume_per_atom": r[6],
            "has_cif": r[7],
            "structure_cif": r[8],
        }
        for r in rows
    ]


def register_obelix_candidate(
    store: PhaseStore,
    *,
    obelix_id: str,
    formation_energy_per_atom: float,
    band_gap: float = 3.2,
    bulk_modulus: float | None = None,
    shear_modulus: float | None = None,
    working_ion: str = "Li",
) -> PhaseEntry:
    """Promote an OBELiX experimental electrolyte (with calibrated dHf) into `phases`."""
    row = store.con.execute(
        """
        SELECT obelix_id, raw_composition, reduced_formula, chemsys, conductivity_s_cm,
               apparent_ea_ev, volume_per_atom, structure_cif
        FROM obelix_experimental WHERE obelix_id = ?
        """,
        [obelix_id],
    ).fetchone()
    if row is None:
        raise ValueError(f"OBELiX entry '{obelix_id}' not found in store.")
    entry = PhaseEntry(
        entry_id=row[0],
        name=f"{row[2]} ({row[0]})",
        formula=row[2],
        reduced_formula=row[2],
        chemsys=row[3],
        role=MaterialRole.SSE,
        working_ion=working_ion,
        formation_energy_per_atom=formation_energy_per_atom,
        band_gap=band_gap,
        volume_per_atom=float(row[6] or 18.0),
        bulk_modulus=bulk_modulus,
        shear_modulus=shear_modulus,
        migration_barrier_ev=row[5],
        source="obelix+mlip",
        notes=f"OBELiX exp sigma={row[4]:.2e} S/cm",
        structure_cif=row[7],
    )
    store.upsert_entries([entry])
    return entry
