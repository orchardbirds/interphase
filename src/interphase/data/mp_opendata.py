"""Zero-API-key Materials Project AWS Open Data downloader via DuckDB columnar Parquet streaming.

Streams scalar DFT thermodynamic, electronic, and elastic columns directly from the public
Materials Project AWS Open Data bucket (`materialsproject-build`) using HTTP range requests
(skipping heavy crystal-structure/bandstructure blobs) and caches the full DFT convex hull
locally in DuckDB/Parquet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

from interphase.cache import PhaseStore
from interphase.data.curated import get_curated_entries
from interphase.models import MaterialRole, PhaseEntry

# Public Materials Project AWS Open Data summary snapshot (CC-BY 4.0, no API key required)
DEFAULT_MP_PARQUET_URL = (
    "https://materialsproject-build.s3.amazonaws.com/"
    "collections/summary/version=2026-09-28/"
    "part-00000-2cc5f2cc-2a79-4051-b013-2f9dec6a302e-c000.zstd.parquet"
)


def download_mp_opendata_hull(
    store: PhaseStore,
    *,
    parquet_url: str = DEFAULT_MP_PARQUET_URL,
    max_energy_above_hull: float = 0.10,
    only_lowest_per_formula: bool = True,
    export_parquet_path: str | Path | None = None,
) -> dict[str, Any]:
    """Stream the full Materials Project DFT hull into `store` without an API key.

    By default, keeps the lowest-energy polymorph per `reduced_formula` with
    `energy_above_hull <= max_energy_above_hull` (non-deprecated) and overlays curated
    battery material roles/aliases (LLZO, LGPS, LCO, coatings, etc.) onto the real
    Materials Project DFT entries.
    """
    con = duckdb.connect(":memory:")
    con.execute("INSTALL httpfs; LOAD httpfs;")

    dedup_sql = (
        "QUALIFY ROW_NUMBER() OVER (PARTITION BY formula_pretty ORDER BY formation_energy_per_atom ASC) = 1"
        if only_lowest_per_formula
        else ""
    )

    query = f"""
        SELECT
            material_id,
            formula_pretty,
            chemsys,
            formation_energy_per_atom,
            energy_above_hull,
            COALESCE(band_gap, 0.0) AS band_gap,
            volume / CAST(nsites AS DOUBLE) AS volume_per_atom,
            bulk_modulus['vrh'] AS bulk_mod,
            shear_modulus['vrh'] AS shear_mod
        FROM read_parquet('{parquet_url}')
        WHERE COALESCE(deprecated, FALSE) = FALSE
          AND formation_energy_per_atom IS NOT NULL
          AND energy_above_hull IS NOT NULL
          AND energy_above_hull <= {float(max_energy_above_hull)}
          AND volume IS NOT NULL AND volume > 0
          AND nsites IS NOT NULL AND nsites > 0
          AND chemsys IS NOT NULL
        {dedup_sql}
    """

    rows = con.execute(query).fetchall()
    con.close()

    # Build lookup of curated battery aliases/roles/barriers so canonical names stay resolvable
    curated_by_formula: dict[str, PhaseEntry] = {}
    for ce in get_curated_entries():
        curated_by_formula[ce.reduced_formula] = ce

    # Start clean on MP entries (preserve any non-MP user/obelix entries, replace curated with real MP DFT)
    mp_rows: list[tuple] = []
    seen_formulas: set[str] = set()

    for (
        mp_id,
        formula_pretty,
        chemsys,
        hf,
        e_hull,
        gap,
        vol_atom,
        b_mod,
        g_mod,
    ) in rows:
        # MP's `formula_pretty` is already canonical reduced formula; avoid 190k Composition() calls
        reduced = str(formula_pretty)
        seen_formulas.add(reduced)
        cur = curated_by_formula.get(reduced)

        role = cur.role.value if cur else MaterialRole.DECOMPOSITION.value
        name = cur.name if cur else f"{formula_pretty} ({mp_id})"
        working_ion = cur.working_ion if cur else None
        ea = cur.migration_barrier_ev if cur else None
        # Keep curated elastic moduli only as fallback when MP VRH tensor isn't calculated
        bm = float(b_mod) if b_mod is not None else (cur.bulk_modulus if cur else None)
        sm = float(g_mod) if g_mod is not None else (cur.shear_modulus if cur else None)
        notes = f"MP-2026-09-28 e_hull={float(e_hull):.4f} eV/atom"
        if cur and cur.notes:
            notes = f"{cur.notes} | {notes}"

        mp_rows.append(
            (
                str(mp_id),
                name,
                str(formula_pretty),
                reduced,
                str(chemsys),
                role,
                working_ion,
                float(hf),
                max(0.0, float(gap)),
                float(vol_atom),
                bm,
                sm,
                ea,
                "mp-opendata",
                notes,
                None,
            )
        )

    # Remove old curated entries that are now superseded by real MP DFT entries
    store.con.execute("DELETE FROM phases WHERE source IN ('curated', 'mp-opendata')")
    store.con.executemany(
        """
        INSERT OR REPLACE INTO phases VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        mp_rows,
    )

    # Re-insert any curated aliases whose exact reduced_formula was absent from MP
    # (e.g. off-stoichiometric or amorphous proxies like LiPON / Li10SnP2S12 / Li10GeP2S12 if disordered)
    missing_curated = [
        ce for rf, ce in curated_by_formula.items() if rf not in seen_formulas
    ]
    if missing_curated:
        store.upsert_entries(missing_curated)

    exported_path: str | None = None
    if export_parquet_path is not None:
        out = store.export_parquet(export_parquet_path)
        exported_path = str(out)

    return {
        "mp_entries_loaded": len(mp_rows),
        "curated_fallbacks_retained": len(missing_curated),
        "total_phases_in_store": store.count(),
        "source_url": parquet_url,
        "exported_parquet": exported_path,
    }
