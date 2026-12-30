"""Self-contained interactive HTML report generator for solid-state interface screening."""

from __future__ import annotations

import html
import json
from pathlib import Path

from interphase.benchmark import run_experimental_benchmark
from interphase.cache import PhaseStore
from interphase.engine.coating import CoatingRecommender
from interphase.engine.screener import InterphaseScreener
from interphase.models import InterphaseRegime

REGIME_COLORS: dict[str, tuple[str, str]] = {
    InterphaseRegime.THERMODYNAMICALLY_STABLE.value: ("#0f5132", "#d1e7dd"),
    InterphaseRegime.KINETICALLY_METASTABLE.value: ("#084298", "#cfe2ff"),
    InterphaseRegime.PASSIVATING_SEI.value: ("#664d03", "#fff3cd"),
    InterphaseRegime.MIEC_DEGRADATION.value: ("#842029", "#f8d7da"),
    InterphaseRegime.SEVERE_REACTION.value: ("#58151c", "#f1aeb5"),
}


def generate_html_report(
    out_path: str | Path,
    *,
    working_ion: str = "Li",
    coating_target: tuple[str, str] = ("LiCoO2", "Li6PS5Cl"),
    store: PhaseStore | None = None,
) -> Path:
    """Generate a self-contained HTML dashboard with compatibility heatmap, coating Pareto table, and benchmark."""
    db = store or PhaseStore()
    screener = InterphaseScreener(db)
    recommender = CoatingRecommender(db, screener)

    matrix_reports = screener.screen_matrix(working_ion=working_ion)
    coatings = recommender.recommend(coating_target[0], coating_target[1], top_k=12)
    bench = run_experimental_benchmark(db)

    # Organize heatmap rows (electrodes) x cols (SSEs)
    electrodes = list(dict.fromkeys(r.electrode_name for r in matrix_reports))
    sses = list(dict.fromkeys(r.sse_name for r in matrix_reports))
    grid = {(r.electrode_name, r.sse_name): r for r in matrix_reports}

    header_cells = "".join(
        f"<th>{html.escape(sse.split('(')[0].strip())}</th>" for sse in sses
    )
    body_rows = []
    for el in electrodes:
        cells = [f"<td class='row-label'>{html.escape(el)}</td>"]
        for sse in sses:
            rep = grid[(el, sse)]
            fg, bg = REGIME_COLORS[rep.regime.value]
            short_regime = {
                "THERMODYNAMICALLY_STABLE": "Stable",
                "KINETICALLY_METASTABLE": "Metastable",
                "PASSIVATING_SEI": "Passiv. SEI",
                "MIEC_DEGRADATION": "MIEC Fail",
                "SEVERE_REACTION": "Severe",
            }[rep.regime.value]
            tooltip = html.escape(
                f"{rep.summary} | Rxn: {rep.thermodynamics.reaction_equation}"
            )
            cells.append(
                f"<td style='background:{bg};color:{fg};' title='{tooltip}'>"
                f"<div class='cell-score'>{rep.compatibility_score:.0f}</div>"
                f"<div class='cell-tag'>{short_regime}</div>"
                f"<div class='cell-meta'>{rep.thermodynamics.reaction_energy_mev_per_atom:.0f} meV · "
                f"{rep.passivation.metallic_volume_fraction * 100:.0f}% met</div>"
                f"</td>"
            )
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    coating_rows = []
    coating_scatter = []
    for c in coatings:
        pareto_badge = "<span class='badge pareto'>Pareto</span>" if c.pareto_optimal else ""
        ea = c.coating_migration_barrier_ev if c.coating_migration_barrier_ev is not None else 0.55
        coating_rows.append(
            "<tr>"
            f"<td><strong>{html.escape(c.coating_name)}</strong> {pareto_badge}</td>"
            f"<td><strong>{c.viability_score:.1f}</strong></td>"
            f"<td>{c.electrode_interface.compatibility_score:.0f} ({html.escape(c.electrode_interface.regime.value.replace('_', ' '))})</td>"
            f"<td>{c.sse_interface.compatibility_score:.0f} ({html.escape(c.sse_interface.regime.value.replace('_', ' '))})</td>"
            f"<td>{c.worst_reaction_energy_mev:.1f}</td>"
            f"<td>{c.max_metallic_vol_frac * 100:.1f}%</td>"
            f"<td>{c.coating_band_gap_ev:.1f}</td>"
            f"<td>{ea:.2f}</td>"
            f"<td>${c.supply_chain.estimated_cost_usd_per_kg:.0f}</td>"
            "</tr>"
        )
        coating_scatter.append(
            {
                "name": c.coating_name,
                "ea": ea,
                "viability": c.viability_score,
                "cost": c.supply_chain.estimated_cost_usd_per_kg,
                "pareto": c.pareto_optimal,
            }
        )

    bench_rows = []
    for d in bench.details:
        n_mark = "&#10003;" if d["naive_ok"] else "&#10007;"
        c_mark = "&#10003;" if d["coupled_ok"] else "&#10007;"
        n_cls = "ok" if d["naive_ok"] else "fail"
        c_cls = "ok" if d["coupled_ok"] else "fail"
        bench_rows.append(
            "<tr>"
            f"<td>{html.escape(d['pair'])}</td>"
            f"<td>{html.escape(d['expected'])}</td>"
            f"<td>{d['dE_meV']:.1f}</td>"
            f"<td>{d['metal_vol_pct']:.1f}%</td>"
            f"<td class='{n_cls}'>{html.escape(d['naive_pred'])} {n_mark}</td>"
            f"<td class='{c_cls}'>{html.escape(d['coupled_pred'])} {c_mark}</td>"
            f"<td class='cite'>{html.escape(d['citation'])}</td>"
            "</tr>"
        )

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>interphase — Solid-State Battery Interface Screening Report ({html.escape(working_ion)}-ion)</title>
<style>
  :root {{
    --bg: #0b1020; --card: #121a30; --text: #e8eefc; --muted: #9aa7c7; --border: #243055;
    --accent: #5eead4; --ok: #4ade80; --fail: #f87171;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); padding: 28px; line-height: 1.45;
  }}
  .container {{ max-width: 1360px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; }}
  h1 {{ margin: 0; font-size: 1.75rem; letter-spacing: -0.02em; }}
  h1 span {{ color: var(--accent); }}
  .subtitle {{ color: var(--muted); font-size: 0.95rem; margin-top: 4px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 24px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; }}
  .kpi-label {{ color: var(--muted); font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi-value {{ font-size: 1.65rem; font-weight: 700; margin-top: 4px; color: var(--accent); }}
  .kpi-sub {{ font-size: 0.82rem; color: var(--muted); margin-top: 2px; }}
  section {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 20px; margin-bottom: 24px; overflow-x: auto; }}
  h2 {{ margin: 0 0 6px 0; font-size: 1.15rem; }}
  .section-note {{ color: var(--muted); font-size: 0.88rem; margin-bottom: 14px; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 0.85rem; }}
  th, td {{ border: 1px solid var(--border); padding: 8px 10px; text-align: center; }}
  th {{ background: #182342; color: #dbeafe; font-weight: 600; position: sticky; top: 0; }}
  td.row-label {{ text-align: left; font-weight: 600; background: #151f3b; white-space: nowrap; }}
  .cell-score {{ font-size: 1.05rem; font-weight: 700; }}
  .cell-tag {{ font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.03em; }}
  .cell-meta {{ font-size: 0.68rem; opacity: 0.85; margin-top: 2px; }}
  .data-table td, .data-table th {{ text-align: left; }}
  .badge.pareto {{ background: #0d9488; color: #ecfeff; font-size: 0.7rem; padding: 2px 6px; border-radius: 999px; margin-left: 6px; }}
  td.ok {{ color: var(--ok); font-weight: 600; }}
  td.fail {{ color: var(--fail); font-weight: 600; }}
  td.cite {{ color: var(--muted); font-size: 0.78rem; }}
  svg.pareto-plot {{ width: 100%; max-width: 680px; height: 260px; background: #0e1528; border: 1px solid var(--border); border-radius: 10px; margin-bottom: 16px; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1><span>interphase</span> · Solid-State Battery Interface Dashboard</h1>
      <div class="subtitle">Coupled Stratified Thermodynamics · Electronic Passivation · Chemo-Mechanics · Coating Search ({html.escape(working_ion)}-ion)</div>
    </div>
  </header>

  <div class="kpis">
    <div class="kpi">
      <div class="kpi-label">Coupled Benchmark Accuracy</div>
      <div class="kpi-value">{bench.coupled_accuracy * 100:.1f}%</div>
      <div class="kpi-sub">vs. {bench.naive_accuracy * 100:.1f}% naive &Delta;E<sub>rxn</sub> ({bench.total_cases} exp. pairs)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Coupled Macro-F1</div>
      <div class="kpi-value">{bench.coupled_macro_f1:.3f}</div>
      <div class="kpi-sub">vs. {bench.naive_macro_f1:.3f} naive &Delta;E<sub>rxn</sub></div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Viable-vs-Unstable Accuracy</div>
      <div class="kpi-value">{bench.coupled_binary_working_accuracy * 100:.1f}%</div>
      <div class="kpi-sub">vs. {bench.naive_binary_working_accuracy * 100:.1f}% naive &Delta;E<sub>rxn</sub></div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Cached Local Phases</div>
      <div class="kpi-value">{db.count()}</div>
      <div class="kpi-sub">Embedded DuckDB (offline-ready)</div>
    </div>
  </div>

  <section>
    <h2>1. Electrode &times; Solid Electrolyte Compatibility Matrix ({html.escape(working_ion)}-ion)</h2>
    <div class="section-note">Hover any cell for balanced reaction equation. Scores integrate full tie-line &Delta;E<sub>rxn</sub>, interphase metallic volume percolation, and chemo-mechanical strain.</div>
    <table>
      <thead><tr><th>Electrode \\ SSE</th>{header_cells}</tr></thead>
      <tbody>{"".join(body_rows)}</tbody>
    </table>
  </section>

  <section>
    <h2>2. Dual-Stable Coating Recommendations: {html.escape(coating_target[0])} | Coating | {html.escape(coating_target[1])}</h2>
    <div class="section-note">Simultaneously screens chemical stability, electronic blocking, Li<sup>+</sup>/Na<sup>+</sup> migration barrier, and raw elemental cost across both interfaces.</div>
    <svg id="pareto-svg" class="pareto-plot" viewBox="0 0 680 260"></svg>
    <table class="data-table">
      <thead>
        <tr>
          <th>Coating</th><th>Viability</th><th>vs. {html.escape(coating_target[0])}</th>
          <th>vs. {html.escape(coating_target[1])}</th><th>Worst &Delta;E (meV/at)</th>
          <th>Max Metal %</th><th>E<sub>g</sub> (eV)</th><th>E<sub>a</sub> (eV)</th><th>Cost ($/kg)</th>
        </tr>
      </thead>
      <tbody>{"".join(coating_rows)}</tbody>
    </table>
  </section>

  <section>
    <h2>3. Experimental Validation Benchmark (Naive &Delta;E<sub>rxn</sub> vs. Coupled Interphase)</h2>
    <div class="section-note">Demonstrates why electronic passivation and full tie-line metallic percolation are essential to separate self-passivating SEIs (LPSCl, LPS, LiPON) from runaway MIEC failures (LGPS, LATP, LIC).</div>
    <table class="data-table">
      <thead>
        <tr>
          <th>Interface Pair</th><th>Experimental</th><th>&Delta;E<sub>rxn</sub> (meV/at)</th>
          <th>Metal Vol %</th><th>Naive &Delta;E<sub>rxn</sub></th><th>Coupled Interphase</th><th>Reference</th>
        </tr>
      </thead>
      <tbody>{"".join(bench_rows)}</tbody>
    </table>
  </section>
</div>
<script>
(function() {{
  const data = {json.dumps(coating_scatter)};
  const svg = document.getElementById("pareto-svg");
  const W = 680, H = 260, pad = {{l: 54, r: 26, t: 24, b: 42}};
  const xs = data.map(d => d.ea), ys = data.map(d => d.viability);
  const xMin = Math.max(0.2, Math.min(...xs) - 0.05), xMax = Math.max(...xs) + 0.08;
  const yMin = Math.max(0, Math.min(...ys) - 8), yMax = 104;
  const sx = x => pad.l + (x - xMin) / (xMax - xMin || 1) * (W - pad.l - pad.r);
  const sy = y => H - pad.b - (y - yMin) / (yMax - yMin || 1) * (H - pad.t - pad.b);

  let html = "";
  html += `<line x1="${{pad.l}}" y1="${{H-pad.b}}" x2="${{W-pad.r}}" y2="${{H-pad.b}}" stroke="#334155"/>`;
  html += `<line x1="${{pad.l}}" y1="${{pad.t}}" x2="${{pad.l}}" y2="${{H-pad.b}}" stroke="#334155"/>`;
  html += `<text x="${{W/2}}" y="${{H-10}}" fill="#94a3b8" font-size="11" text-anchor="middle">Ion Migration Barrier E_a (eV) — lower is faster</text>`;
  html += `<text x="16" y="${{H/2}}" fill="#94a3b8" font-size="11" text-anchor="middle" transform="rotate(-90 16 ${{H/2}})">Coating Viability Score</text>`;
  for (const d of data) {{
    const cx = sx(d.ea).toFixed(1), cy = sy(d.viability).toFixed(1);
    const fill = d.pareto ? "#2dd4bf" : "#64748b";
    const r = d.pareto ? 6.5 : 4.5;
    html += `<circle cx="${{cx}}" cy="${{cy}}" r="${{r}}" fill="${{fill}}" stroke="#0f172a" stroke-width="1.2"><title>${{d.name}}: Viability ${{d.viability}}, Ea ${{d.ea}} eV, $${{d.cost}}/kg</title></circle>`;
    html += `<text x="${{Number(cx)+8}}" y="${{Number(cy)+4}}" fill="#e2e8f0" font-size="10">${{d.name}}</text>`;
  }}
  svg.innerHTML = html;
}})();
</script>
</body>
</html>
"""

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_doc, encoding="utf-8")
    return out
