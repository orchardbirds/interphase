"""Rich Typer CLI for coupled solid-state battery interface and coating screening."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from interphase.benchmark import run_experimental_benchmark
from interphase.cache import PhaseStore
from interphase.data.mp_opendata import download_mp_opendata_hull
from interphase.engine.coating import CoatingRecommender
from interphase.engine.environment import evaluate_air_stability
from interphase.engine.mlip import evaluate_cif_candidate, load_mlip_calculator
from interphase.engine.screener import InterphaseScreener
from interphase.models import InterphaseRegime, MaterialRole
from interphase.report import generate_html_report
from interphase.webapp import generate_webapp_html, serve_local_app

app = typer.Typer(
    name="interphase",
    help="Coupled chemo-mechanical, electronic passivation, and coating screening for solid-state batteries.",
    no_args_is_help=True,
)
console = Console()

REGIME_STYLE = {
    InterphaseRegime.THERMODYNAMICALLY_STABLE: "bold green",
    InterphaseRegime.KINETICALLY_METASTABLE: "bold cyan",
    InterphaseRegime.PASSIVATING_SEI: "bold yellow",
    InterphaseRegime.MIEC_DEGRADATION: "bold red",
    InterphaseRegime.SEVERE_REACTION: "bold red",
}


def _get_store(db: Path | None) -> PhaseStore:
    if db is None:
        return PhaseStore(":memory:")
    return PhaseStore(db)


@app.command()
def screen(
    electrode: str = typer.Argument(..., help="Electrode formula or name (e.g., Li, LiCoO2, Na)"),
    sse: str = typer.Argument(..., help="Solid electrolyte formula or name (e.g., LLZO, Li6PS5Cl, LGPS)"),
    ion: str | None = typer.Option(None, "--ion", help="Working ion override (Li, Na)"),
    voltage: float | None = typer.Option(None, "--voltage", help="Optional applied voltage (V vs M/M+)"),
    temp: float = typer.Option(300.0, "--temp", "-T", help="Temperature (K) for co-sintering dG(T) (e.g. 1000)"),
    json_out: bool = typer.Option(False, "--json", help="Emit full machine-readable JSON"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Screen a single Electrode | SSE interface for thermodynamics, passivation, ionic blocking, and mechanics."""
    store = _get_store(db)
    screener = InterphaseScreener(store)
    rep = screener.screen_pair(
        electrode,
        sse,
        working_ion=ion,
        open_element=(ion or "Li") if voltage is not None else None,
        voltage_vs_ion=voltage,
        temperature_k=temp,
    )
    if json_out:
        console.print_json(rep.model_dump_json(indent=2))
        return

    style = REGIME_STYLE[rep.regime]
    console.print(
        Panel(
            f"[{style}]{rep.regime.value}[/{style}]   ·   "
            f"Compatibility Score: [bold]{rep.compatibility_score:.1f}/100[/bold]   ·   "
            f"Coating Needed: [bold]{'YES' if rep.needs_coating else 'NO'}[/bold]\n\n"
            f"{rep.summary}",
            title=f"[bold]{rep.electrode_name}  |  {rep.sse_name}[/bold]",
            expand=False,
        )
    )

    metrics = Table(title="Coupled Interphase Diagnostics", show_header=True)
    metrics.add_column("Metric", style="cyan")
    metrics.add_column("Value", style="bold")
    metrics.add_row("Peak Reaction Energy (dE_rxn)", f"{rep.thermodynamics.reaction_energy_mev_per_atom:.1f} meV/atom")
    metrics.add_row("Critical Mixing Ratio (x_SSE)", f"{rep.thermodynamics.critical_mixing_ratio:.3f}")
    metrics.add_row("Reaction Equation", rep.thermodynamics.reaction_equation)
    metrics.add_row("Metallic Volume Fraction", f"{rep.passivation.metallic_volume_fraction * 100:.1f}%")
    metrics.add_row("Effective Interphase Band Gap", f"{rep.passivation.effective_band_gap_ev:.2f} eV")
    metrics.add_row("Self-Passivating SEI?", "Yes" if rep.passivation.self_passivating else "No")
    metrics.add_row(
        "Interphase Ionic Resistance",
        f"{rep.passivation.ionic_resistance_class.upper()} "
        f"(blocking vol: {rep.passivation.ion_blocking_volume_fraction * 100:.0f}%"
        + (
            f", est. E_a={rep.passivation.estimated_interphase_ea_ev:.2f} eV"
            if rep.passivation.estimated_interphase_ea_ev is not None
            else ""
        )
        + ")",
    )
    if rep.temperature_k != 300.0:
        metrics.add_row("Temperature (Co-Sintering)", f"{rep.temperature_k:.0f} K ({rep.temperature_k - 273.15:.0f} C)")
    metrics.add_row(
        "Interphase Volume Change (dV/V)",
        f"{rep.mechanics.reaction_volume_change_pct:+.1f}% ({rep.mechanics.fracture_risk} strain)",
    )
    if rep.mechanics.pugh_ratio is not None:
        duct = "ductile" if rep.mechanics.ductile else "brittle"
        metrics.add_row(
            "SSE Mechanics (B / G / Pugh)",
            f"B={rep.mechanics.sse_bulk_modulus_gpa} GPa, G={rep.mechanics.sse_shear_modulus_gpa} GPa, B/G={rep.mechanics.pugh_ratio} ({duct})",
        )
    if rep.mechanics.dendrite_suppression_ok is not None:
        metrics.add_row(
            "Monroe-Newman Dendrite Criterion",
            "PASS" if rep.mechanics.dendrite_suppression_ok else "FAIL",
        )
    if rep.sse_window is not None:
        metrics.add_row(
            f"SSE Window (V vs {rep.working_ion}/{rep.working_ion}+)",
            f"{rep.sse_window.reduction_potential_v:.2f} - {rep.sse_window.oxidation_potential_v:.2f} V "
            f"(width {rep.sse_window.window_width_v:.2f} V)",
        )
    if rep.sse_transport and rep.sse_transport.migration_barrier_ev is not None:
        metrics.add_row(
            "SSE Ion Migration Barrier (E_a)",
            f"{rep.sse_transport.migration_barrier_ev:.2f} eV "
            f"(est. {rep.sse_transport.estimated_conductivity_s_cm:.2e} S/cm)",
        )
    console.print(metrics)

    if rep.thermodynamics.products:
        ptab = Table(title="Predicted Interphase Decomposition Products")
        ptab.add_column("Phase", style="bold")
        ptab.add_column("Vol %", justify="right")
        ptab.add_column("Atom %", justify="right")
        ptab.add_column("E_g (eV)", justify="right")
        ptab.add_column("Electronic Class")
        for p in rep.thermodynamics.products:
            pstyle = "red" if p.electronic_class == "metal" else ("yellow" if p.electronic_class == "narrow_semiconductor" else "green")
            ptab.add_row(
                p.reduced_formula,
                f"{p.volume_fraction * 100:.1f}%",
                f"{p.atom_fraction * 100:.1f}%",
                f"{p.band_gap:.2f}",
                f"[{pstyle}]{p.electronic_class}[/{pstyle}]",
            )
        console.print(ptab)

    for w in rep.warnings:
        console.print(f"[bold yellow]WARNING:[/bold yellow] {w}")


@app.command()
def matrix(
    ion: str = typer.Option("Li", "--ion", help="Working ion: Li or Na"),
    json_out: Path | None = typer.Option(None, "--json-out", help="Write full matrix to JSON file"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Screen all cached electrodes against all solid-state electrolytes for a working ion."""
    store = _get_store(db)
    screener = InterphaseScreener(store)
    reports = screener.screen_matrix(working_ion=ion)

    table = Table(title=f"Solid-State Battery Compatibility Matrix ({ion}-ion)")
    table.add_column("Electrode", style="bold")
    table.add_column("SSE", style="bold")
    table.add_column("dE (meV/at)", justify="right")
    table.add_column("Metal %", justify="right")
    table.add_column("dV/V %", justify="right")
    table.add_column("Score", justify="right")
    table.add_column("Regime")

    for r in reports:
        style = REGIME_STYLE[r.regime]
        table.add_row(
            r.electrode_name,
            r.sse_name,
            f"{r.thermodynamics.reaction_energy_mev_per_atom:.1f}",
            f"{r.passivation.metallic_volume_fraction * 100:.1f}%",
            f"{r.mechanics.reaction_volume_change_pct:+.1f}%",
            f"{r.compatibility_score:.1f}",
            f"[{style}]{r.regime.value}[/{style}]",
        )
    console.print(table)

    if json_out is not None:
        json_out.write_text(
            json.dumps([r.model_dump() for r in reports], indent=2), encoding="utf-8"
        )
        console.print(f"Saved {len(reports)} interface reports to [bold]{json_out}[/bold].")


@app.command()
def coat(
    electrode: str = typer.Argument(..., help="Electrode formula or name (e.g., LiCoO2, Li)"),
    sse: str = typer.Argument(..., help="SSE formula or name (e.g., Li6PS5Cl, LGPS)"),
    top_k: int = typer.Option(8, "--top", "-k", help="Number of top coatings to display"),
    max_cost: float | None = typer.Option(None, "--max-cost", help="Max raw elemental cost (USD/kg)"),
    max_ea: float | None = typer.Option(None, "--max-ea", help="Max ion migration barrier (eV)"),
    exclude: str | None = typer.Option(None, "--exclude", help="Comma-separated elements to exclude (e.g. Ta,Ge,Co)"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Recommend dual-stable, ion-conducting protective coatings for a reactive pair."""
    store = _get_store(db)
    recommender = CoatingRecommender(store)
    excl = {e.strip() for e in exclude.split(",") if e.strip()} if exclude else None
    recs = recommender.recommend(
        electrode,
        sse,
        top_k=top_k,
        max_cost_usd_per_kg=max_cost,
        max_barrier_ev=max_ea,
        exclude_elements=excl,
    )

    table = Table(title=f"Dual-Stable Coating Recommendations: {electrode} | Coating | {sse}")
    table.add_column("Rank", justify="right", no_wrap=True)
    table.add_column("Coating", style="bold", no_wrap=True)
    table.add_column("Viability", justify="right", no_wrap=True)
    table.add_column("Pareto", no_wrap=True)
    table.add_column(f"vs {electrode}", justify="right")
    table.add_column(f"vs {sse}", justify="right")
    table.add_column("Worst dE", justify="right")
    table.add_column("Metal %", justify="right")
    table.add_column("E_a", justify="right")
    table.add_column("$/kg", justify="right")

    for i, c in enumerate(recs, start=1):
        ea = f"{c.coating_migration_barrier_ev:.2f}" if c.coating_migration_barrier_ev is not None else "—"
        table.add_row(
            str(i),
            c.coating_name,
            f"{c.viability_score:.1f}",
            "[bold green]YES[/bold green]" if c.pareto_optimal else "no",
            f"{c.electrode_interface.compatibility_score:.0f}",
            f"{c.sse_interface.compatibility_score:.0f}",
            f"{c.worst_reaction_energy_mev:.1f}",
            f"{c.max_metallic_vol_frac * 100:.1f}%",
            ea,
            f"${c.supply_chain.estimated_cost_usd_per_kg:.0f}",
        )
    console.print(table)


@app.command("check-cif")
def check_cif(
    cif_path: Path = typer.Argument(..., exists=True, help="Path to candidate crystal CIF file"),
    ion: str = typer.Option("Li", "--ion", help="Working ion (Li or Na)"),
    hf: float | None = typer.Option(
        None, "--hf", help="Formation energy override (eV/atom) if not using an MLIP backend"
    ),
    mlip: str | None = typer.Option(None, "--mlip", help="Optional MLIP backend: chgnet | mace | orb"),
    band_gap: float = typer.Option(3.5, "--band-gap", help="Estimated electronic band gap (eV)"),
    no_relax: bool = typer.Option(False, "--no-relax", help="Skip MLIP geometry relaxation"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Screen a novel CIF candidate against standard anodes and cathodes."""
    calc = load_mlip_calculator(mlip) if mlip else None
    eval_res = evaluate_cif_candidate(
        cif_path,
        working_ion=ion,
        assumed_band_gap_ev=band_gap,
        formation_energy_override=hf,
        calculator=calc,
        relax=not no_relax,
    )
    store = _get_store(db)
    screener = InterphaseScreener(store)

    console.print(
        Panel(
            f"Formula: [bold]{eval_res.entry.reduced_formula}[/bold]  ·  "
            f"dHf: [bold]{eval_res.entry.formation_energy_per_atom:.3f} eV/atom[/bold]  ·  "
            f"Vol/atom: [bold]{eval_res.entry.volume_per_atom:.2f} A^3[/bold]\n"
            f"Transport ({eval_res.transport.method}): "
            f"E_a = [bold]{eval_res.transport.migration_barrier_ev} eV[/bold], "
            f"Percolation dim = [bold]{eval_res.transport.percolation_dimension}D[/bold]",
            title=f"Novel Candidate: {cif_path.name}",
            expand=False,
        )
    )
    for note in eval_res.notes:
        console.print(f"[yellow]Note:[/yellow] {note}")

    electrodes = [
        *store.list_by_role(MaterialRole.ANODE, working_ion=ion),
        *store.list_by_role(MaterialRole.CATHODE, working_ion=ion),
    ]
    table = Table(title=f"Interface Compatibility of {eval_res.entry.reduced_formula}")
    table.add_column("Electrode", style="bold")
    table.add_column("dE (meV/at)", justify="right")
    table.add_column("Metal %", justify="right")
    table.add_column("dV/V %", justify="right")
    table.add_column("Score", justify="right")
    table.add_column("Regime")

    for el in electrodes:
        rep = screener.screen_pair(
            el, eval_res.entry, working_ion=ion, extra_entries=[eval_res.entry], include_window=False
        )
        style = REGIME_STYLE[rep.regime]
        table.add_row(
            el.name,
            f"{rep.thermodynamics.reaction_energy_mev_per_atom:.1f}",
            f"{rep.passivation.metallic_volume_fraction * 100:.1f}%",
            f"{rep.mechanics.reaction_volume_change_pct:+.1f}%",
            f"{rep.compatibility_score:.1f}",
            f"[{style}]{rep.regime.value}[/{style}]",
        )
    console.print(table)


@app.command()
def benchmark(
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Run the 18-pair experimental solid-state battery benchmark (Naive dE_rxn vs. Coupled)."""
    store = _get_store(db)
    res = run_experimental_benchmark(store)

    console.print(
        Panel(
            f"[bold]3-Class Accuracy (stable / passivating / unstable):[/bold]\n"
            f"  Naive thermodynamics (|dE_rxn| only): [red]{res.naive_accuracy * 100:.1f}%[/red]  (Macro-F1: {res.naive_macro_f1:.3f})\n"
            f"  Coupled interphase engine:            [bold green]{res.coupled_accuracy * 100:.1f}%[/bold green]  (Macro-F1: {res.coupled_macro_f1:.3f})\n\n"
            f"[bold]Binary Viable-vs-Unstable Accuracy (does it work without a coating?):[/bold]\n"
            f"  Naive thermodynamics: [red]{res.naive_binary_working_accuracy * 100:.1f}%[/red]   vs.   "
            f"Coupled interphase: [bold green]{res.coupled_binary_working_accuracy * 100:.1f}%[/bold green]",
            title=f"Experimental Validation Benchmark ({res.total_cases} Literature Pairs)",
            expand=False,
        )
    )

    table = Table()
    table.add_column("Interface Pair", style="bold")
    table.add_column("Experimental")
    table.add_column("dE (meV)", justify="right")
    table.add_column("Metal %", justify="right")
    table.add_column("Naive dE_rxn")
    table.add_column("Coupled Interphase")

    for d in res.details:
        n_txt = f"[green]{d['naive_pred']} ✓[/green]" if d["naive_ok"] else f"[red]{d['naive_pred']} ✗[/red]"
        c_txt = f"[green]{d['coupled_pred']} ✓[/green]" if d["coupled_ok"] else f"[red]{d['coupled_pred']} ✗[/red]"
        table.add_row(
            d["pair"],
            d["expected"],
            f"{d['dE_meV']:.1f}",
            f"{d['metal_vol_pct']:.1f}%",
            n_txt,
            c_txt,
        )
    console.print(table)


@app.command()
def report(
    out: Path = typer.Option(Path("reports/interphase_report.html"), "--out", "-o", help="Output HTML file"),
    ion: str = typer.Option("Li", "--ion", help="Working ion: Li or Na"),
    electrode: str = typer.Option("LiCoO2", "--electrode", help="Coating search target electrode"),
    sse: str = typer.Option("Li6PS5Cl", "--sse", help="Coating search target SSE"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Generate a self-contained interactive HTML screening report."""
    store = _get_store(db)
    path = generate_html_report(out, working_ion=ion, coating_target=(electrode, sse), store=store)
    console.print(f"[bold green]Generated HTML report:[/bold green] {path.resolve()}")


@app.command()
def sync(
    chemsys: str = typer.Option(..., "--chemsys", help="Chemical system to sync from Materials Project (e.g. Li-P-S-Cl)"),
    db: Path = typer.Option(Path(".interphase_cache/phases.duckdb"), "--db", help="Local DuckDB cache file"),
    api_key: str | None = typer.Option(None, "--api-key", envvar="MP_API_KEY", help="Materials Project API key"),
) -> None:
    """Sync a chemical system from Materials Project into the local DuckDB phase cache."""
    store = PhaseStore(db)
    added = store.sync_materials_project(chemsys, api_key=api_key)
    console.print(
        f"[bold green]Synced {added} entries[/bold green] for [bold]{chemsys}[/bold] into {db} "
        f"(total cached phases: {store.count()})."
    )


@app.command("import-obelix")
def import_obelix(
    db: Path = typer.Option(Path(".interphase_cache/battery_phases.duckdb"), "--db", help="Local DuckDB cache file"),
    raw_dir: Path = typer.Option(Path(".interphase_cache/obelix_raw"), "--raw-dir", help="Download cache directory for OBELiX"),
    min_sigma: float = typer.Option(1e-9, "--min-sigma", help="Minimum room-T ionic conductivity (S/cm)"),
) -> None:
    """Import the OBELiX experimental solid-state electrolyte dataset (CSV + CIFs) into DuckDB."""
    from interphase.data.obelix_ingest import import_obelix_to_store, query_obelix_top_conductors

    store = PhaseStore(db)
    stats = import_obelix_to_store(store, data_path=raw_dir, min_conductivity_s_cm=min_sigma)
    console.print(
        f"[bold green]Imported OBELiX into {db}:[/bold green] "
        f"{stats['imported_obelix_rows']} electrolytes "
        f"({stats['entries_with_cifs']} with CIFs, "
        f"{stats['enriched_thermodynamic_phases']} thermodynamic phases enriched)."
    )
    top = query_obelix_top_conductors(store, limit=5)
    if top:
        tab = Table(title="Top Room-Temperature Experimental Conductors in OBELiX (with CIF)")
        tab.add_column("ID", style="cyan", no_wrap=True)
        tab.add_column("Formula", style="bold", no_wrap=True)
        tab.add_column("sigma (S/cm)", justify="right")
        tab.add_column("Est. E_a (eV)", justify="right")
        tab.add_column("Space Group")
        for r in top:
            tab.add_row(
                r["obelix_id"],
                r["reduced_formula"],
                f"{r['conductivity_s_cm']:.2e}",
                f"{r['apparent_ea_ev']:.2f}" if r["apparent_ea_ev"] else "-",
                r["space_group"] or "-",
            )
        console.print(tab)


@app.command("sweep-voltage")
def sweep_voltage(
    electrode: str = typer.Argument(..., help="Cathode/electrode formula or name (e.g., LiCoO2, LiNiO2)"),
    sse: str = typer.Argument(..., help="SSE formula or name (e.g., Li3InCl6, Li6PS5Cl, LLZO)"),
    vmin: float = typer.Option(2.5, "--vmin", help="Lower voltage bound (V vs M/M+)"),
    vmax: float = typer.Option(4.6, "--vmax", help="Upper voltage bound (V vs M/M+)"),
    steps: int = typer.Option(10, "--steps", help="Number of voltage grid points"),
    ion: str | None = typer.Option(None, "--ion", help="Working ion override (Li or Na)"),
    temp: float = typer.Option(300.0, "--temp", "-T", help="Temperature (K)"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Sweep grand-potential voltage across an Electrode | SSE interface to find MIEC and gas onsets."""
    store = _get_store(db)
    screener = InterphaseScreener(store)
    sw = screener.sweep_voltage(
        electrode, sse, vmin_v=vmin, vmax_v=vmax, steps=steps, working_ion=ion, temperature_k=temp
    )
    console.print(
        Panel(
            f"Safe Upper Voltage: [bold green]{sw.safe_upper_voltage_v} V[/bold green]   ·   "
            f"MIEC Onset: [bold red]{sw.miec_onset_v} V[/bold red]   ·   "
            f"Gas Evolution Onset: [bold yellow]{sw.gas_evolution_onset_v} V[/bold yellow]",
            title=f"Voltage Sweep: {sw.electrode_name} | {sw.sse_name} ({sw.working_ion}-ion)",
            expand=False,
        )
    )
    tab = Table()
    tab.add_column("Voltage (V)", justify="right", style="bold")
    tab.add_column("dPhi (meV/at)", justify="right")
    tab.add_column("Metal %", justify="right")
    tab.add_column("Gas Products")
    tab.add_column("Regime")
    for pt in sw.points:
        style = REGIME_STYLE[pt.regime]
        tab.add_row(
            f"{pt.voltage_v:.2f}",
            f"{pt.reaction_energy_mev_per_atom:.1f}",
            f"{pt.metallic_volume_fraction * 100:.1f}%",
            ", ".join(pt.gas_products) or "-",
            f"[{style}]{pt.regime.value}[/{style}]",
        )
    console.print(tab)


@app.command("air-check")
def air_check(
    material: str = typer.Argument(..., help="Material formula or name (e.g., Li6PS5Cl, LLZO, Li3InCl6)"),
    temp: float = typer.Option(300.0, "--temp", "-T", help="Temperature (K)"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """Screen a solid electrolyte or coating for H2O, CO2 carbonate, O2, and toxic H2S/HCl hazards."""
    store = _get_store(db)
    res = evaluate_air_stability(store, material, temperature_k=temp)
    grade_color = {
        "ambient_stable": "bold green",
        "dry_room_required": "bold yellow",
        "inert_glovebox_only": "bold orange1",
        "toxic_h2s_hazard": "bold red",
    }.get(res.dry_room_grade, "bold")
    console.print(
        Panel(
            f"Handling Grade: [{grade_color}]{res.dry_room_grade.upper()}[/{grade_color}]\n"
            f"H2S Toxic Gas Risk: [bold]{'YES' if res.h2s_gas_risk else 'No'}[/bold]  ·  "
            f"HCl Risk: [bold]{'YES' if res.hcl_gas_risk else 'No'}[/bold]  ·  "
            f"Carbonate Surface Risk: [bold]{'YES' if res.carbonate_passivation_risk else 'No'}[/bold]\n\n"
            f"{res.summary}",
            title=f"Air & Moisture Stability: {res.material_name}",
            expand=False,
        )
    )
    tab = Table()
    tab.add_column("Atmosphere", style="cyan")
    tab.add_column("dE (meV/at)", justify="right", style="bold")
    tab.add_column("Reaction Equation")
    tab.add_row("H2O (moisture)", f"{res.h2o_reaction_energy_mev:.1f}", res.h2o_reaction_equation)
    tab.add_row("CO2 (carbonate)", f"{res.co2_reaction_energy_mev:.1f}", res.co2_reaction_equation)
    tab.add_row("O2 (dry air)", f"{res.o2_reaction_energy_mev:.1f}", res.o2_reaction_equation)
    console.print(tab)


@app.command("download-db")
def download_db(
    db: Path = typer.Option(
        Path(".interphase_cache/mp_full_hull.duckdb"),
        "--db",
        help="Destination DuckDB file for full Materials Project Open Data hull",
    ),
    parquet_out: Path | None = typer.Option(
        None, "--export-parquet", help="Optional Parquet snapshot export path"
    ),
    max_ehull: float = typer.Option(0.10, "--max-ehull", help="Max energy above hull (eV/atom)"),
) -> None:
    """Download the full Materials Project 2026-09-28 DFT convex hull (190k+ phases, zero API key)."""
    store = PhaseStore(db)
    stats = download_mp_opendata_hull(
        store, max_energy_above_hull=max_ehull, export_parquet_path=parquet_out
    )
    console.print(
        f"[bold green]Downloaded full Materials Project DFT hull into {db}:[/bold green] "
        f"{stats['mp_entries_loaded']:,} MP phases + {stats['curated_fallbacks_retained']} curated fallbacks "
        f"(total: {stats['total_phases_in_store']:,} phases)."
    )


@app.command("build-webapp")
def build_webapp(
    out: Path = typer.Option(Path("docs/index.html"), "--out", "-o", help="Output static SPA HTML path"),
    db: Path | None = typer.Option(None, "--db", help="Optional DuckDB cache (use mp_full_hull.duckdb for full 190k MP hull)"),
) -> None:
    """Generate the zero-install interactive GitHub Pages web application."""
    store = _get_store(db)
    path = generate_webapp_html(out, store=store)
    console.print(f"[bold green]Built interactive web app:[/bold green] {path.resolve()}")


@app.command()
def serve(
    port: int = typer.Option(8080, "--port", "-p", help="Local HTTP port"),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind address"),
    db: Path | None = typer.Option(None, "--db", help="Optional DuckDB cache path"),
) -> None:
    """Run the interactive web app + live JSON screening API locally in your browser."""
    store = _get_store(db)
    serve_local_app(host=host, port=port, store=store)


@app.command("list")
def list_materials(
    role: str | None = typer.Option(None, "--role", help="Filter by role: anode | cathode | sse | coating"),
    ion: str | None = typer.Option(None, "--ion", help="Filter by working ion: Li | Na"),
    db: Path | None = typer.Option(None, "--db", help="Optional persistent DuckDB cache path"),
) -> None:
    """List materials available in the local DuckDB phase store."""
    store = _get_store(db)
    roles = [MaterialRole(role)] if role else [MaterialRole.ANODE, MaterialRole.CATHODE, MaterialRole.SSE, MaterialRole.COATING]
    table = Table(title="Available Materials in PhaseStore")
    table.add_column("Role")
    table.add_column("Name", style="bold")
    table.add_column("Formula")
    table.add_column("Ion")
    table.add_column("dHf (eV/at)", justify="right")
    table.add_column("E_g (eV)", justify="right")
    table.add_column("E_a (eV)", justify="right")

    for r in roles:
        for e in store.list_by_role(r, working_ion=ion):
            table.add_row(
                e.role.value,
                e.name,
                e.reduced_formula,
                e.working_ion or "—",
                f"{e.formation_energy_per_atom:.2f}",
                f"{e.band_gap:.1f}",
                f"{e.migration_barrier_ev:.2f}" if e.migration_barrier_ev is not None else "—",
            )
    console.print(table)


if __name__ == "__main__":
    app()
