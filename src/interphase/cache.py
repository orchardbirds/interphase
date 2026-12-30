"""Local-first DuckDB phase cache for offline, sub-second phase diagram screening.

Replaces heavy MongoDB/SLURM stacks with an embedded DuckDB database that stores
curated reference phases, synced Materials Project entries, and user MLIP-evaluated CIFs.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import duckdb
from pymatgen.core import Composition

from interphase.data.curated import get_curated_entries
from interphase.models import MaterialRole, PhaseEntry

DEFAULT_DB_PATH = Path.home() / ".interphase" / "phases.duckdb"


class PhaseStore:
    """Embedded DuckDB store for phase thermodynamics, band gaps, volumes, and mechanics."""

    def __init__(self, db_path: str | Path | None = ":memory:", *, seed_curated: bool = True):
        if db_path is None:
            db_path = DEFAULT_DB_PATH
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(self.db_path)
        self._init_schema()
        if seed_curated and self.count() == 0:
            self.upsert_entries(get_curated_entries())

    def _init_schema(self) -> None:
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS phases (
                entry_id VARCHAR PRIMARY KEY,
                name VARCHAR NOT NULL,
                formula VARCHAR NOT NULL,
                reduced_formula VARCHAR NOT NULL,
                chemsys VARCHAR NOT NULL,
                role VARCHAR NOT NULL,
                working_ion VARCHAR,
                formation_energy_per_atom DOUBLE NOT NULL,
                band_gap DOUBLE NOT NULL,
                volume_per_atom DOUBLE NOT NULL,
                bulk_modulus DOUBLE,
                shear_modulus DOUBLE,
                migration_barrier_ev DOUBLE,
                source VARCHAR NOT NULL,
                notes VARCHAR,
                structure_cif VARCHAR
            );
            CREATE INDEX IF NOT EXISTS idx_phases_chemsys ON phases(chemsys);
            CREATE INDEX IF NOT EXISTS idx_phases_reduced ON phases(reduced_formula);
            CREATE INDEX IF NOT EXISTS idx_phases_role ON phases(role);
            """
        )

    def close(self) -> None:
        self.con.close()

    def count(self) -> int:
        row = self.con.execute("SELECT COUNT(*) FROM phases").fetchone()
        return int(row[0]) if row else 0

    def upsert_entries(self, entries: Iterable[PhaseEntry]) -> int:
        rows = [
            (
                e.entry_id,
                e.name,
                e.formula,
                e.reduced_formula,
                e.chemsys,
                e.role.value,
                e.working_ion,
                e.formation_energy_per_atom,
                e.band_gap,
                e.volume_per_atom,
                e.bulk_modulus,
                e.shear_modulus,
                e.migration_barrier_ev,
                e.source,
                e.notes,
                e.structure_cif,
            )
            for e in entries
        ]
        if not rows:
            return 0
        self.con.executemany(
            """
            INSERT OR REPLACE INTO phases VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            rows,
        )
        return len(rows)

    def _row_to_entry(self, row: tuple) -> PhaseEntry:
        return PhaseEntry(
            entry_id=row[0],
            name=row[1],
            formula=row[2],
            reduced_formula=row[3],
            chemsys=row[4],
            role=MaterialRole(row[5]),
            working_ion=row[6],
            formation_energy_per_atom=row[7],
            band_gap=row[8],
            volume_per_atom=row[9],
            bulk_modulus=row[10],
            shear_modulus=row[11],
            migration_barrier_ev=row[12],
            source=row[13],
            notes=row[14] or "",
            structure_cif=row[15],
        )

    def list_by_role(
        self, role: MaterialRole | str, *, working_ion: str | None = None
    ) -> list[PhaseEntry]:
        role_val = role.value if isinstance(role, MaterialRole) else role
        if working_ion is not None:
            rows = self.con.execute(
                "SELECT * FROM phases WHERE role = ? AND working_ion = ? ORDER BY name",
                [role_val, working_ion],
            ).fetchall()
        else:
            rows = self.con.execute(
                "SELECT * FROM phases WHERE role = ? ORDER BY name",
                [role_val],
            ).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def resolve(self, query: str) -> PhaseEntry | None:
        """Resolve a material by entry_id, alias/name substring, or chemical formula."""
        q = query.strip()
        # 1. Exact entry_id or exact name (case-insensitive)
        row = self.con.execute(
            "SELECT * FROM phases WHERE LOWER(entry_id) = LOWER(?) OR LOWER(name) = LOWER(?) LIMIT 1",
            [q, q],
        ).fetchone()
        if row:
            return self._row_to_entry(row)

        # 2. Exact formula or reduced formula via pymatgen Composition
        try:
            reduced = Composition(q).reduced_formula
            row = self.con.execute(
                """
                SELECT * FROM phases
                WHERE reduced_formula = ? OR formula = ?
                ORDER BY formation_energy_per_atom ASC
                LIMIT 1
                """,
                [reduced, q],
            ).fetchone()
            if row:
                return self._row_to_entry(row)
        except Exception:
            pass

        # 3. Prefix/substring match on common name (e.g. 'LLZO', 'LGPS', 'LCO', 'Argyrodite')
        row = self.con.execute(
            """
            SELECT * FROM phases
            WHERE LOWER(name) LIKE LOWER(?)
            ORDER BY LENGTH(name) ASC
            LIMIT 1
            """,
            [f"%{q}%"],
        ).fetchone()
        return self._row_to_entry(row) if row else None

    def get_entries_in_chemsys(self, elements: Iterable[str]) -> list[PhaseEntry]:
        """Return all cached phases whose elements are a subset of `elements`.

        Uses indexed `chemsys IN (...)` lookup for <= 8 elements (sub-millisecond even on
        100,000+ Materials Project phases) and native DuckDB list filtering for larger sets.
        """
        import itertools

        el_list = sorted({str(e) for e in elements if str(e)})
        if not el_list:
            return []

        if len(el_list) <= 8:
            subsystems = [
                "-".join(combo)
                for r in range(1, len(el_list) + 1)
                for combo in itertools.combinations(el_list, r)
            ]
            placeholders = ", ".join("?" for _ in subsystems)
            rows = self.con.execute(
                f"SELECT * FROM phases WHERE chemsys IN ({placeholders})",
                subsystems,
            ).fetchall()
            return [self._row_to_entry(r) for r in rows]

        rows = self.con.execute(
            "SELECT * FROM phases WHERE list_has_all(?, string_split(chemsys, '-'))",
            [el_list],
        ).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def export_parquet(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.con.execute(f"COPY phases TO '{out.as_posix()}' (FORMAT PARQUET)")
        return out

    def import_parquet(self, path: str | Path) -> int:
        src = Path(path)
        before = self.count()
        self.con.execute(
            f"INSERT OR REPLACE INTO phases SELECT * FROM read_parquet('{src.as_posix()}')"
        )
        return self.count() - before

    def sync_materials_project(
        self,
        chemsys: str | list[str],
        *,
        api_key: str | None = None,
        role: MaterialRole = MaterialRole.DECOMPOSITION,
        include_subsystems: bool = True,
        include_structures: bool = False,
        max_energy_above_hull: float = 0.15,
    ) -> int:
        """Fetch entries for a chemical system (and optionally all sub-systems) from Materials Project.

        Fetching all non-empty element subsets ensures the local `PhaseDiagram` convex hull
        for any interface in `chemsys` is thermodynamically complete.
        """
        import itertools

        try:
            from mp_api.client import MPRester
        except ImportError as exc:
            raise RuntimeError(
                "mp-api is not installed. Install with `pip install 'ssb-interphase[mp]'`."
            ) from exc

        if isinstance(chemsys, str):
            elements = sorted({e.strip() for e in chemsys.split("-") if e.strip()})
        else:
            elements = sorted({e.strip() for e in chemsys if e.strip()})

        if include_subsystems:
            chemsys_queries = [
                "-".join(combo)
                for r in range(1, len(elements) + 1)
                for combo in itertools.combinations(elements, r)
            ]
        else:
            chemsys_queries = ["-".join(elements)]

        fields = [
            "material_id",
            "formula_pretty",
            "composition",
            "formation_energy_per_atom",
            "energy_above_hull",
            "band_gap",
            "volume",
            "nsites",
            "bulk_modulus",
            "shear_modulus",
        ]
        if include_structures:
            fields.append("structure")

        entries: list[PhaseEntry] = []
        with MPRester(api_key) as mpr:
            docs = mpr.materials.summary.search(
                chemsys=chemsys_queries,
                energy_above_hull=(0.0, max_energy_above_hull),
                fields=fields,
            )
            for doc in docs:
                if doc.formation_energy_per_atom is None or not doc.nsites or not doc.volume:
                    continue
                comp = doc.composition
                cs = "-".join(sorted(el.symbol for el in comp.elements))
                bm = doc.bulk_modulus.get("vrh") if isinstance(doc.bulk_modulus, dict) else None
                sm = doc.shear_modulus.get("vrh") if isinstance(doc.shear_modulus, dict) else None
                cif_str: str | None = None
                if include_structures and getattr(doc, "structure", None) is not None:
                    try:
                        cif_str = doc.structure.to(fmt="cif")
                    except Exception:
                        cif_str = None
                entries.append(
                    PhaseEntry(
                        entry_id=str(doc.material_id),
                        name=f"{doc.formula_pretty} ({doc.material_id})",
                        formula=doc.formula_pretty,
                        reduced_formula=comp.reduced_formula,
                        chemsys=cs,
                        role=role,
                        formation_energy_per_atom=float(doc.formation_energy_per_atom),
                        band_gap=float(doc.band_gap or 0.0),
                        volume_per_atom=float(doc.volume) / float(doc.nsites),
                        bulk_modulus=float(bm) if bm is not None else None,
                        shear_modulus=float(sm) if sm is not None else None,
                        source="mp",
                        notes=f"MP e_hull={float(doc.energy_above_hull or 0.0):.3f} eV/atom",
                        structure_cif=cif_str,
                    )
                )
        return self.upsert_entries(entries)
