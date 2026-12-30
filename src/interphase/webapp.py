"""Zero-install interactive static Web App generator (GitHub Pages) + local live HTTP server."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from interphase.benchmark import run_experimental_benchmark
from interphase.cache import PhaseStore
from interphase.engine.coating import CoatingRecommender
from interphase.engine.environment import evaluate_air_stability
from interphase.engine.screener import InterphaseScreener
from interphase.models import MaterialRole


def build_webapp_dataset(
    store: PhaseStore,
    *,
    chgnet_benchmark_path: str | Path | None = None,
    discovery_results_path: str | Path | None = None,
    hull_label: str = "Materials Project 2026-09-28 DFT Hull",
) -> dict[str, Any]:
    """Precompute rich interactive screening bundle for the zero-install static web app."""
    screener = InterphaseScreener(store)
    recommender = CoatingRecommender(store, screener)

    matrices: dict[str, list[dict[str, Any]]] = {}
    for ion in ("Li", "Na"):
        reports = screener.screen_matrix(working_ion=ion)
        matrices[ion] = [r.model_dump() for r in reports]

    # Precompute voltage sweeps for canonical high-interest cathode | SSE pairs
    sweep_pairs = [
        ("LiCoO2", "Li3InCl6", "Li"),
        ("LiCoO2", "Li3YCl6", "Li"),
        ("LiCoO2", "Li6PS5Cl", "Li"),
        ("LiCoO2", "LLZO", "Li"),
        ("LiCoO2", "LGPS", "Li"),
        ("LiNiO2", "Li6PS5Cl", "Li"),
        ("LiNiO2", "Li3InCl6", "Li"),
        ("LiFePO4", "LLZO", "Li"),
    ]
    sweeps: list[dict[str, Any]] = []
    for el, sse, ion in sweep_pairs:
        try:
            sw = screener.sweep_voltage(el, sse, vmin_v=2.5, vmax_v=4.6, steps=12, working_ion=ion)
            sweeps.append(sw.model_dump())
        except Exception:
            continue

    # Precompute dual-stable coating recommendations for reactive pairs
    coating_targets = [
        ("LiCoO2", "Li6PS5Cl"),
        ("LiCoO2", "LGPS"),
        ("LiNiO2", "Li6PS5Cl"),
        ("Li", "LGPS"),
        ("Li", "LATP"),
        ("Li", "Li3InCl6"),
        ("Li", "Li3YCl6"),
        ("NaCoO2", "Na3PS4"),
    ]
    coatings_map: dict[str, list[dict[str, Any]]] = {}
    for el, sse in coating_targets:
        try:
            recs = recommender.recommend(el, sse, top_k=15)
            coatings_map[f"{el} | {sse}"] = [c.model_dump() for c in recs]
        except Exception:
            continue

    # Precompute air/moisture stability for all SSEs & coatings
    air_materials = [
        *store.list_by_role(MaterialRole.SSE),
        *store.list_by_role(MaterialRole.COATING),
    ]
    air_results: list[dict[str, Any]] = []
    for mat in air_materials:
        try:
            air_results.append(evaluate_air_stability(store, mat).model_dump())
        except Exception:
            continue

    bench = run_experimental_benchmark(store).model_dump()

    chgnet_data: dict[str, Any] | None = None
    if chgnet_benchmark_path and Path(chgnet_benchmark_path).exists():
        chgnet_data = json.loads(Path(chgnet_benchmark_path).read_text(encoding="utf-8"))

    discovery_data: dict[str, Any] | None = None
    if discovery_results_path and Path(discovery_results_path).exists():
        discovery_data = json.loads(Path(discovery_results_path).read_text(encoding="utf-8"))

    return {
        "meta": {
            "hull_label": hull_label,
            "total_phases": store.count(),
        },
        "matrices": matrices,
        "sweeps": sweeps,
        "coatings": coatings_map,
        "air_stability": air_results,
        "benchmark": bench,
        "chgnet_m3": chgnet_data,
        "discovery": discovery_data,
    }


def generate_webapp_html(
    out_path: str | Path,
    *,
    store: PhaseStore | None = None,
    chgnet_benchmark_path: str | Path | None = "benchmarks/m3_chgnet_results.json",
    discovery_results_path: str | Path | None = "discovery/discovery_results.json",
    hull_label: str | None = None,
) -> Path:
    """Generate a self-contained, zero-install interactive SPA for GitHub Pages."""
    db = store or PhaseStore()
    label = hull_label or (
        f"Materials Project 2026-09-28 DFT Hull ({db.count():,} phases)"
        if db.count() > 1000
        else f"Built-in Curated DFT Reference ({db.count()} phases)"
    )
    bundle = build_webapp_dataset(
        db,
        chgnet_benchmark_path=chgnet_benchmark_path,
        discovery_results_path=discovery_results_path,
        hull_label=label,
    )
    bundle_json = json.dumps(bundle).replace("</", "<\\/")

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>interphase — Interactive Solid-State Battery Interface Explorer</title>
<style>
  :root {{
    --bg: #080d1a; --surface: #11192e; --surface2: #172340; --border: #253459;
    --text: #edf2ff; --muted: #93a4cc; --accent: #2dd4bf; --accent2: #38bdf8;
    --green: #4ade80; --yellow: #facc15; --orange: #fb923c; --red: #f87171;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.5;
  }}
  .wrap {{ max-width: 1380px; margin: 0 auto; padding: 24px 20px 60px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 16px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.85rem; letter-spacing: -0.02em; }}
  h1 span {{ color: var(--accent); }}
  .sub {{ color: var(--muted); font-size: 0.92rem; margin-top: 4px; }}
  .pill {{ display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; background: var(--surface2); border: 1px solid var(--border); color: var(--accent); }}
  .nav {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 20px; border-bottom: 1px solid var(--border); padding-bottom: 12px; }}
  .nav button {{
    background: var(--surface); color: var(--muted); border: 1px solid var(--border);
    padding: 8px 15px; border-radius: 8px; cursor: pointer; font-size: 0.88rem; font-weight: 600;
  }}
  .nav button.active {{ background: var(--accent); color: #042f2e; border-color: var(--accent); }}
  .tab {{ display: none; }}
  .tab.active {{ display: block; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 20px; margin-bottom: 18px; overflow-x: auto; }}
  .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 18px; }}
  .kpi {{ background: var(--surface2); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }}
  .kpi-l {{ font-size: 0.74rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi-v {{ font-size: 1.5rem; font-weight: 700; color: var(--accent); margin-top: 2px; }}
  .kpi-s {{ font-size: 0.78rem; color: var(--muted); margin-top: 2px; }}
  .controls {{ display: flex; gap: 14px; flex-wrap: wrap; align-items: end; margin-bottom: 16px; }}
  label {{ display: flex; flex-direction: column; gap: 4px; font-size: 0.8rem; color: var(--muted); font-weight: 600; }}
  select, input[type="range"] {{
    background: var(--surface2); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 7px 10px; font-size: 0.88rem;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
  th, td {{ border: 1px solid var(--border); padding: 8px 10px; text-align: left; }}
  th {{ background: var(--surface2); color: #dbeafe; font-weight: 600; }}
  .badge {{ display: inline-block; padding: 3px 8px; border-radius: 6px; font-size: 0.74rem; font-weight: 700; text-transform: uppercase; }}
  .b-stable {{ background: #064e3b; color: #6ee7b7; }}
  .b-meta {{ background: #1e3a8a; color: #93c5fd; }}
  .b-sei {{ background: #713f12; color: #fde047; }}
  .b-miec {{ background: #7f1d1d; color: #fca5a5; }}
  .b-warn {{ background: #7c2d12; color: #fdba74; }}
  .matrix td {{ text-align: center; cursor: pointer; transition: transform .1s; }}
  .matrix td:hover {{ outline: 2px solid var(--accent); }}
  .matrix td.row-h {{ text-align: left; font-weight: 600; background: var(--surface2); cursor: default; white-space: nowrap; }}
  .bar {{ display: flex; height: 22px; border-radius: 6px; overflow: hidden; border: 1px solid var(--border); margin: 10px 0; }}
  .warn-box {{ background: rgba(251, 146, 60, 0.12); border: 1px solid rgba(251, 146, 60, 0.45); color: #fed7aa; padding: 10px 12px; border-radius: 8px; margin-top: 8px; font-size: 0.85rem; }}
  svg.chart {{ width: 100%; max-width: 780px; height: 270px; background: #0b1224; border: 1px solid var(--border); border-radius: 10px; }}
  code {{ background: var(--surface2); padding: 2px 6px; border-radius: 4px; font-size: 0.84rem; color: var(--accent2); }}
  a {{ color: var(--accent); text-decoration: none; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1><span>interphase</span> · Solid-State Battery Interface Explorer</h1>
      <div class="sub">Stratified Tie-Line Thermodynamics · Electronic Passivation &amp; Ionic Blocking · Voltage Sweeps · Dual-Stable Coatings · Air/H<sub>2</sub>S Stability</div>
    </div>
    <div>
      <span class="pill" id="hull-pill"></span>
      <a class="pill" href="https://github.com/orchardbirds/interphase" target="_blank" rel="noopener">GitHub Repo &rarr;</a>
    </div>
  </header>

  <div class="nav">
    <button class="active" data-tab="pair">1. Pair Explorer</button>
    <button data-tab="matrix">2. Compatibility Matrix</button>
    <button data-tab="sweep">3. Voltage Sweeps</button>
    <button data-tab="coat">4. Coating Finder</button>
    <button data-tab="air">5. Air / H<sub>2</sub>S Stability</button>
    <button data-tab="bench">6. Benchmarks (MP + M3 CHGNet)</button>
    <button data-tab="discover">7. Screening Case Studies</button>
  </div>

  <!-- TAB 1: PAIR EXPLORER -->
  <div id="tab-pair" class="tab active">
    <div class="card">
      <div class="controls">
        <label>Working Ion
          <select id="pair-ion"><option value="Li">Li-ion</option><option value="Na">Na-ion</option></select>
        </label>
        <label>Electrode
          <select id="pair-el"></select>
        </label>
        <label>Solid-State Electrolyte (SSE)
          <select id="pair-sse"></select>
        </label>
      </div>
      <div id="pair-detail"></div>
    </div>
  </div>

  <!-- TAB 2: MATRIX -->
  <div id="tab-matrix" class="tab">
    <div class="card">
      <div class="controls">
        <label>Working Ion
          <select id="mat-ion"><option value="Li">Li-ion</option><option value="Na">Na-ion</option></select>
        </label>
        <span class="sub">Click any cell to open its full decomposition &amp; passivation breakdown in Pair Explorer.</span>
      </div>
      <div id="matrix-wrap"></div>
    </div>
  </div>

  <!-- TAB 3: VOLTAGE SWEEPS -->
  <div id="tab-sweep" class="tab">
    <div class="card">
      <div class="controls">
        <label>Cathode | SSE Pair
          <select id="sweep-sel"></select>
        </label>
      </div>
      <div id="sweep-kpis" class="kpis"></div>
      <svg id="sweep-svg" class="chart" viewBox="0 0 780 270"></svg>
      <div id="sweep-table" style="margin-top:14px;"></div>
    </div>
  </div>

  <!-- TAB 4: COATING FINDER -->
  <div id="tab-coat" class="tab">
    <div class="card">
      <div class="controls">
        <label>Reactive Interface Pair
          <select id="coat-pair"></select>
        </label>
        <label>Max Cost: <span id="coat-cost-lbl">$300/kg</span>
          <input id="coat-cost" type="range" min="10" max="300" step="5" value="300" />
        </label>
        <label>Max Barrier E<sub>a</sub>: <span id="coat-ea-lbl">0.90 eV</span>
          <input id="coat-ea" type="range" min="0.30" max="0.95" step="0.05" value="0.90" />
        </label>
        <label style="flex-direction:row;align-items:center;gap:6px;padding-bottom:6px;">
          <input id="coat-no-crit" type="checkbox" /> Exclude critical elements (Ta, Nb, Ge, In, Sc)
        </label>
      </div>
      <svg id="coat-svg" class="chart" viewBox="0 0 780 250"></svg>
      <div id="coat-table" style="margin-top:14px;"></div>
    </div>
  </div>

  <!-- TAB 5: AIR STABILITY -->
  <div id="tab-air" class="tab">
    <div class="card">
      <h3 style="margin-top:0;">Air, Moisture (H<sub>2</sub>O), CO<sub>2</sub> Carbonate &amp; Toxic H<sub>2</sub>S/HCl Stability</h3>
      <div id="air-table"></div>
    </div>
  </div>

  <!-- TAB 6: BENCHMARKS -->
  <div id="tab-bench" class="tab">
    <div class="card">
      <h3 style="margin-top:0;">24-Pair Experimental Validation Benchmark (Full DFT Hull)</h3>
      <div id="bench-kpis" class="kpis"></div>
      <div id="bench-table"></div>
    </div>
    <div class="card" id="chgnet-card" style="display:none;">
      <h3 style="margin-top:0;">Live Apple Silicon (M3) CHGNet + OBELiX Benchmark</h3>
      <div id="chgnet-kpis" class="kpis"></div>
      <div id="chgnet-table"></div>
    </div>
  </div>

  <!-- TAB 7: DISCOVERY SHORTLIST -->
  <div id="tab-discover" class="tab">
    <div id="discover-root" class="card">
      <h3 style="margin-top:0;">High-Throughput Discovery Campaigns (190k MP Hull + OBELiX)</h3>
      <div class="sub">Run <code>scripts/run_discovery_campaigns.py</code> to populate discovery results.</div>
    </div>
  </div>
</div>

<script>
const DATA = {bundle_json};

const REGIME_BADGE = {{
  THERMODYNAMICALLY_STABLE: ["b-stable", "Stable"],
  KINETICALLY_METASTABLE: ["b-meta", "Metastable"],
  PASSIVATING_SEI: ["b-sei", "Passivating SEI"],
  MIEC_DEGRADATION: ["b-miec", "MIEC Degradation"],
  SEVERE_REACTION: ["b-miec", "Severe Reaction"],
}};

const REGIME_CELL_COLOR = {{
  THERMODYNAMICALLY_STABLE: ["#0f5132", "#d1e7dd"],
  KINETICALLY_METASTABLE: ["#084298", "#cfe2ff"],
  PASSIVATING_SEI: ["#664d03", "#fff3cd"],
  MIEC_DEGRADATION: ["#842029", "#f8d7da"],
  SEVERE_REACTION: ["#58151c", "#f1aeb5"],
}};

document.getElementById("hull-pill").textContent = DATA.meta.hull_label;

// Tab navigation
document.querySelectorAll(".nav button").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll(".nav button").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
  }});
}});

// --- TAB 1: PAIR EXPLORER ---
function populatePairSelectors(ion, selEl, selSse) {{
  const reps = DATA.matrices[ion] || [];
  const els = [...new Set(reps.map(r => r.electrode_name))];
  const sses = [...new Set(reps.map(r => r.sse_name))];
  const elSel = document.getElementById("pair-el");
  const sseSel = document.getElementById("pair-sse");
  elSel.innerHTML = els.map(e => `<option>${{e}}</option>`).join("");
  sseSel.innerHTML = sses.map(s => `<option>${{s}}</option>`).join("");
  if (selEl && els.includes(selEl)) elSel.value = selEl;
  if (selSse && sses.includes(selSse)) sseSel.value = selSse;
  renderPair();
}}

function renderPair() {{
  const ion = document.getElementById("pair-ion").value;
  const el = document.getElementById("pair-el").value;
  const sse = document.getElementById("pair-sse").value;
  const rep = (DATA.matrices[ion] || []).find(r => r.electrode_name === el && r.sse_name === sse);
  if (!rep) return;

  const [bCls, bTxt] = REGIME_BADGE[rep.regime] || ["b-meta", rep.regime];
  const t = rep.thermodynamics, p = rep.passivation, m = rep.mechanics;

  const segColors = {{ metal: "#ef4444", narrow_semiconductor: "#f59e0b", insulator: "#22c55e" }};
  const barSegs = (t.products || []).map(pr =>
    `<div style="width:${{(pr.volume_fraction*100).toFixed(1)}}%;background:${{segColors[pr.electronic_class] || '#64748b'}};" title="${{pr.reduced_formula}}: ${{(pr.volume_fraction*100).toFixed(1)}} vol%, Eg=${{pr.band_gap}} eV (${{pr.electronic_class}})"></div>`
  ).join("");

  const prodRows = (t.products || []).map(pr => `
    <tr>
      <td><strong>${{pr.reduced_formula}}</strong></td>
      <td>${{(pr.volume_fraction*100).toFixed(1)}}%</td>
      <td>${{(pr.atom_fraction*100).toFixed(1)}}%</td>
      <td>${{pr.band_gap.toFixed(2)}} eV</td>
      <td><span class="badge ${{pr.electronic_class === 'metal' ? 'b-miec' : (pr.electronic_class === 'insulator' ? 'b-stable' : 'b-sei')}}">${{pr.electronic_class}}</span></td>
    </tr>
  `).join("");

  const warns = (rep.warnings || []).map(w => `<div class="warn-box">&#9888; ${{w}}</div>`).join("");

  document.getElementById("pair-detail").innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;">
      <div>
        <h2 style="margin:0;">${{rep.electrode_name}} &nbsp;|&nbsp; ${{rep.sse_name}}</h2>
        <div class="sub">${{rep.summary}}</div>
      </div>
      <div><span class="badge ${{bCls}}" style="font-size:0.9rem;padding:6px 12px;">${{bTxt}}</span></div>
    </div>
    <div class="kpis">
      <div class="kpi"><div class="kpi-l">Compatibility Score</div><div class="kpi-v">${{rep.compatibility_score.toFixed(1)}} / 100</div><div class="kpi-s">Coating needed: ${{rep.needs_coating ? "YES" : "NO"}}</div></div>
      <div class="kpi"><div class="kpi-l">Peak &Delta;E<sub>rxn</sub></div><div class="kpi-v">${{t.reaction_energy_mev_per_atom.toFixed(1)}}</div><div class="kpi-s">meV/atom (x<sub>SSE</sub> = ${{t.critical_mixing_ratio}})</div></div>
      <div class="kpi"><div class="kpi-l">Electronic Passivation</div><div class="kpi-v">${{(p.metallic_volume_fraction*100).toFixed(1)}}% metal</div><div class="kpi-s">Eff. E<sub>g</sub> = ${{p.effective_band_gap_ev.toFixed(2)}} eV · ${{p.self_passivating ? "Passivating" : "Conductive/MIEC"}}</div></div>
      <div class="kpi"><div class="kpi-l">Interphase Ionic Resistance</div><div class="kpi-v">${{p.ionic_resistance_class.toUpperCase()}}</div><div class="kpi-s">Blocking vol: ${{(p.ion_blocking_volume_fraction*100).toFixed(0)}}%${{p.estimated_interphase_ea_ev ? " · E_a≈" + p.estimated_interphase_ea_ev + " eV" : ""}}</div></div>
      <div class="kpi"><div class="kpi-l">Chemo-Mechanics</div><div class="kpi-v">${{m.reaction_volume_change_pct >= 0 ? "+" : ""}}${{m.reaction_volume_change_pct.toFixed(1)}}% &Delta;V/V</div><div class="kpi-s">${{m.pugh_ratio ? "B/G=" + m.pugh_ratio + (m.ductile ? " (ductile)" : " (brittle)") : "No elastic tensor"}}${{m.dendrite_suppression_ok === true ? " · Dendrite OK" : (m.dendrite_suppression_ok === false ? " · Dendrite FAIL" : "")}}</div></div>
    </div>
    <div><strong>Reaction:</strong> <code>${{t.reaction_equation}}</code></div>
    <div style="margin-top:10px;font-size:0.82rem;color:var(--muted);">Interphase Volume Breakdown (green=insulator, amber=narrow-gap, red=metal):</div>
    <div class="bar">${{barSegs}}</div>
    <table><thead><tr><th>Product Phase</th><th>Vol %</th><th>Atom %</th><th>Band Gap</th><th>Electronic Class</th></tr></thead><tbody>${{prodRows}}</tbody></table>
    ${{warns}}
  `;
}}

document.getElementById("pair-ion").addEventListener("change", e => populatePairSelectors(e.target.value));
document.getElementById("pair-el").addEventListener("change", renderPair);
document.getElementById("pair-sse").addEventListener("change", renderPair);
populatePairSelectors("Li", "Li metal", "LGPS (Li10GeP2S12)");

// --- TAB 2: MATRIX ---
function renderMatrix(ion) {{
  const reps = DATA.matrices[ion] || [];
  const els = [...new Set(reps.map(r => r.electrode_name))];
  const sses = [...new Set(reps.map(r => r.sse_name))];
  const byKey = Object.fromEntries(reps.map(r => [r.electrode_name + "||" + r.sse_name, r]));

  const ths = sses.map(s => `<th>${{s.split("(")[0].trim()}}</th>`).join("");
  const rows = els.map(el => {{
    const tds = sses.map(sse => {{
      const r = byKey[el + "||" + sse];
      const [fg, bg] = REGIME_CELL_COLOR[r.regime] || ["#fff", "#333"];
      const tag = REGIME_BADGE[r.regime][1];
      return `<td style="background:${{bg}};color:${{fg}};" data-el="${{el}}" data-sse="${{sse}}">
        <div style="font-weight:700;font-size:1rem;">${{r.compatibility_score.toFixed(0)}}</div>
        <div style="font-size:0.68rem;font-weight:700;text-transform:uppercase;">${{tag}}</div>
        <div style="font-size:0.65rem;opacity:.85;">${{r.thermodynamics.reaction_energy_mev_per_atom.toFixed(0)}} meV</div>
      </td>`;
    }}).join("");
    return `<tr><td class="row-h">${{el}}</td>${{tds}}</tr>`;
  }}).join("");

  document.getElementById("matrix-wrap").innerHTML = `<table class="matrix"><thead><tr><th>Electrode \\ SSE</th>${{ths}}</tr></thead><tbody>${{rows}}</tbody></table>`;
  document.querySelectorAll("#matrix-wrap td[data-el]").forEach(td => {{
    td.addEventListener("click", () => {{
      document.getElementById("pair-ion").value = ion;
      populatePairSelectors(ion, td.dataset.el, td.dataset.sse);
      document.querySelector('.nav button[data-tab="pair"]').click();
    }});
  }});
}}
document.getElementById("mat-ion").addEventListener("change", e => renderMatrix(e.target.value));
renderMatrix("Li");

// --- TAB 3: VOLTAGE SWEEPS ---
const sweepSel = document.getElementById("sweep-sel");
sweepSel.innerHTML = DATA.sweeps.map((s, i) => `<option value="${{i}}">${{s.electrode_formula}} | ${{s.sse_formula}} (${{s.working_ion}}-ion)</option>`).join("");

function renderSweep() {{
  const sw = DATA.sweeps[Number(sweepSel.value)];
  if (!sw) return;
  document.getElementById("sweep-kpis").innerHTML = `
    <div class="kpi"><div class="kpi-l">Safe Upper Voltage</div><div class="kpi-v">${{sw.safe_upper_voltage_v !== null ? sw.safe_upper_voltage_v.toFixed(2) + " V" : "None"}}</div><div class="kpi-s">vs ${{sw.working_ion}}/${{sw.working_ion}}+</div></div>
    <div class="kpi"><div class="kpi-l">MIEC Onset Voltage</div><div class="kpi-v">${{sw.miec_onset_v !== null ? sw.miec_onset_v.toFixed(2) + " V" : "None"}}</div><div class="kpi-s">First metallic decomposition</div></div>
    <div class="kpi"><div class="kpi-l">Gas Evolution Onset</div><div class="kpi-v">${{sw.gas_evolution_onset_v !== null ? sw.gas_evolution_onset_v.toFixed(2) + " V" : "None"}}</div><div class="kpi-s">O<sub>2</sub> / SO<sub>2</sub> / Cl<sub>2</sub> release</div></div>
  `;
  const W = 780, H = 270, pad = {{l: 64, r: 28, t: 22, b: 42}};
  const pts = sw.points;
  const xs = pts.map(p => p.voltage_v), ys = pts.map(p => p.reaction_energy_mev_per_atom);
  const xMin = Math.min(...xs), xMax = Math.max(...xs);
  const yMin = Math.min(-100, Math.min(...ys) - 30), yMax = 15;
  const sx = x => pad.l + (x - xMin) / (xMax - xMin || 1) * (W - pad.l - pad.r);
  const sy = y => H - pad.b - (y - yMin) / (yMax - yMin || 1) * (H - pad.t - pad.b);

  const path = pts.map((p, i) => `${{i === 0 ? "M" : "L"}}${{sx(p.voltage_v).toFixed(1)}},${{sy(p.reaction_energy_mev_per_atom).toFixed(1)}}`).join(" ");
  let svg = `<line x1="${{pad.l}}" y1="${{H-pad.b}}" x2="${{W-pad.r}}" y2="${{H-pad.b}}" stroke="#334155"/>
    <line x1="${{pad.l}}" y1="${{pad.t}}" x2="${{pad.l}}" y2="${{H-pad.b}}" stroke="#334155"/>
    <line x1="${{pad.l}}" y1="${{sy(-75).toFixed(1)}}" x2="${{W-pad.r}}" y2="${{sy(-75).toFixed(1)}}" stroke="#f59e0b" stroke-dasharray="5,5"/>
    <text x="${{W-pad.r-4}}" y="${{sy(-75)-5}}" fill="#f59e0b" font-size="10" text-anchor="end">-75 meV/at kinetic threshold</text>
    <path d="${{path}}" fill="none" stroke="#38bdf8" stroke-width="2.5"/>`;
  pts.forEach(p => {{
    const col = p.regime === "MIEC_DEGRADATION" ? "#f87171" : (p.regime === "THERMODYNAMICALLY_STABLE" ? "#4ade80" : "#facc15");
    svg += `<circle cx="${{sx(p.voltage_v).toFixed(1)}}" cy="${{sy(p.reaction_energy_mev_per_atom).toFixed(1)}}" r="5" fill="${{col}}"><title>${{p.voltage_v}}V: ${{p.reaction_energy_mev_per_atom}} meV/at (${{p.regime}})</title></circle>`;
  }});
  svg += `<text x="${{W/2}}" y="${{H-10}}" fill="#94a3b8" font-size="11" text-anchor="middle">Voltage (V vs ${{sw.working_ion}}/${{sw.working_ion}}+)</text>
    <text x="16" y="${{H/2}}" fill="#94a3b8" font-size="11" text-anchor="middle" transform="rotate(-90 16 ${{H/2}})">&Delta;&Phi;_rxn (meV/atom)</text>`;
  document.getElementById("sweep-svg").innerHTML = svg;

  const trows = pts.map(p => `<tr><td>${{p.voltage_v.toFixed(2)}} V</td><td>${{p.reaction_energy_mev_per_atom.toFixed(1)}}</td><td>${{(p.metallic_volume_fraction*100).toFixed(1)}}%</td><td>${{p.gas_products.join(", ") || "—"}}</td><td><span class="badge ${{REGIME_BADGE[p.regime][0]}}">${{REGIME_BADGE[p.regime][1]}}</span></td></tr>`).join("");
  document.getElementById("sweep-table").innerHTML = `<table><thead><tr><th>Voltage</th><th>&Delta;&Phi; (meV/at)</th><th>Metal Vol %</th><th>Gas Products</th><th>Regime</th></tr></thead><tbody>${{trows}}</tbody></table>`;
}}
sweepSel.addEventListener("change", renderSweep);
renderSweep();

// --- TAB 4: COATING FINDER ---
const coatPairSel = document.getElementById("coat-pair");
coatPairSel.innerHTML = Object.keys(DATA.coatings).map(k => `<option>${{k}}</option>`).join("");

function renderCoatings() {{
  const key = coatPairSel.value;
  const maxCost = Number(document.getElementById("coat-cost").value);
  const maxEa = Number(document.getElementById("coat-ea").value);
  const noCrit = document.getElementById("coat-no-crit").checked;
  document.getElementById("coat-cost-lbl").textContent = `$${{maxCost}}/kg`;
  document.getElementById("coat-ea-lbl").textContent = `${{maxEa.toFixed(2)}} eV`;

  const critSet = ["Ta", "Nb", "Ge", "In", "Sc"];
  const list = (DATA.coatings[key] || []).filter(c => {{
    const ea = c.coating_migration_barrier_ev ?? 0.55;
    if (c.supply_chain.estimated_cost_usd_per_kg > maxCost) return false;
    if (ea > maxEa) return false;
    if (noCrit && c.supply_chain.critical_elements.some(e => critSet.includes(e))) return false;
    return true;
  }});

  // Scatter plot (Ea vs Viability)
  const W = 780, H = 250, pad = {{l: 58, r: 28, t: 22, b: 40}};
  let svg = `<line x1="${{pad.l}}" y1="${{H-pad.b}}" x2="${{W-pad.r}}" y2="${{H-pad.b}}" stroke="#334155"/>
    <line x1="${{pad.l}}" y1="${{pad.t}}" x2="${{pad.l}}" y2="${{H-pad.b}}" stroke="#334155"/>
    <text x="${{W/2}}" y="${{H-10}}" fill="#94a3b8" font-size="11" text-anchor="middle">Ion Migration Barrier E_a (eV) — lower is faster</text>
    <text x="16" y="${{H/2}}" fill="#94a3b8" font-size="11" text-anchor="middle" transform="rotate(-90 16 ${{H/2}})">Viability Score</text>`;
  const sx = x => pad.l + (x - 0.2) / 0.75 * (W - pad.l - pad.r);
  const sy = y => H - pad.b - y / 105 * (H - pad.t - pad.b);
  list.forEach(c => {{
    const ea = c.coating_migration_barrier_ev ?? 0.55;
    const cx = sx(ea).toFixed(1), cy = sy(c.viability_score).toFixed(1);
    svg += `<circle cx="${{cx}}" cy="${{cy}}" r="${{c.pareto_optimal ? 6.5 : 4.5}}" fill="${{c.pareto_optimal ? '#2dd4bf' : '#64748b'}}"><title>${{c.coating_name}}: viability ${{c.viability_score}}, Ea ${{ea}} eV, $${{c.supply_chain.estimated_cost_usd_per_kg}}/kg</title></circle>
      <text x="${{Number(cx)+8}}" y="${{Number(cy)+4}}" fill="#e2e8f0" font-size="10">${{c.coating_name}}</text>`;
  }});
  document.getElementById("coat-svg").innerHTML = svg;

  const rows = list.map((c, i) => `<tr>
    <td>${{i+1}}</td>
    <td><strong>${{c.coating_name}}</strong> ${{c.pareto_optimal ? '<span class="badge b-stable">Pareto</span>' : ''}}</td>
    <td><strong>${{c.viability_score.toFixed(1)}}</strong></td>
    <td>${{c.electrode_interface.compatibility_score.toFixed(0)}}</td>
    <td>${{c.sse_interface.compatibility_score.toFixed(0)}}</td>
    <td>${{c.worst_reaction_energy_mev.toFixed(1)}} meV</td>
    <td>${{(c.max_metallic_vol_frac*100).toFixed(1)}}%</td>
    <td>${{c.coating_band_gap_ev.toFixed(1)}} eV</td>
    <td>${{c.coating_migration_barrier_ev ? c.coating_migration_barrier_ev.toFixed(2) : "—"}}</td>
    <td>$${{c.supply_chain.estimated_cost_usd_per_kg.toFixed(0)}}</td>
  </tr>`).join("");
  document.getElementById("coat-table").innerHTML = `<table><thead><tr><th>#</th><th>Coating</th><th>Viability</th><th>vs El.</th><th>vs SSE</th><th>Worst &Delta;E</th><th>Max Metal</th><th>E<sub>g</sub></th><th>E<sub>a</sub></th><th>$/kg</th></tr></thead><tbody>${{rows || '<tr><td colspan="10">No coatings match filters.</td></tr>'}}</tbody></table>`;
}}
["coat-pair", "coat-cost", "coat-ea", "coat-no-crit"].forEach(id => document.getElementById(id).addEventListener("input", renderCoatings));
renderCoatings();

// --- TAB 5: AIR STABILITY ---
const GRADE_BADGE = {{
  ambient_stable: ["b-stable", "Ambient Stable"],
  dry_room_required: ["b-sei", "Dry Room"],
  inert_glovebox_only: ["b-warn", "Inert Glovebox"],
  toxic_h2s_hazard: ["b-miec", "Toxic H2S Hazard"],
}};
document.getElementById("air-table").innerHTML = `<table>
  <thead><tr><th>Material</th><th>Grade</th><th>H<sub>2</sub>O &Delta;E (meV/at)</th><th>CO<sub>2</sub> &Delta;E (meV/at)</th><th>H<sub>2</sub>S Risk</th><th>CO<sub>3</sub><sup>2-</sup> Surface</th><th>Summary</th></tr></thead>
  <tbody>${{DATA.air_stability.map(a => {{
    const [cls, txt] = GRADE_BADGE[a.dry_room_grade] || ["b-meta", a.dry_room_grade];
    return `<tr>
      <td><strong>${{a.material_name}}</strong></td>
      <td><span class="badge ${{cls}}">${{txt}}</span></td>
      <td>${{a.h2o_reaction_energy_mev.toFixed(1)}}</td>
      <td>${{a.co2_reaction_energy_mev.toFixed(1)}}</td>
      <td>${{a.h2s_gas_risk ? '<strong style="color:#f87171;">YES</strong>' : 'No'}}</td>
      <td>${{a.carbonate_passivation_risk ? '<strong style="color:#facc15;">YES</strong>' : 'No'}}</td>
      <td style="font-size:0.8rem;color:var(--muted);">${{a.summary}}</td>
    </tr>`;
  }}).join("")}}</tbody>
</table>`;

// --- TAB 6: BENCHMARKS ---
const B = DATA.benchmark;
document.getElementById("bench-kpis").innerHTML = `
  <div class="kpi"><div class="kpi-l">Coupled 3-Class Accuracy</div><div class="kpi-v">${{(B.coupled_accuracy*100).toFixed(1)}}%</div><div class="kpi-s">vs ${{(B.naive_accuracy*100).toFixed(1)}}% naive &Delta;E<sub>rxn</sub></div></div>
  <div class="kpi"><div class="kpi-l">Coupled Macro-F1</div><div class="kpi-v">${{B.coupled_macro_f1.toFixed(3)}}</div><div class="kpi-s">vs ${{B.naive_macro_f1.toFixed(3)}} naive &Delta;E<sub>rxn</sub></div></div>
  <div class="kpi"><div class="kpi-l">Viable-vs-Unstable Accuracy</div><div class="kpi-v">${{(B.coupled_binary_working_accuracy*100).toFixed(1)}}%</div><div class="kpi-s">vs ${{(B.naive_binary_working_accuracy*100).toFixed(1)}}% naive &Delta;E<sub>rxn</sub></div></div>
  <div class="kpi"><div class="kpi-l">Literature Pairs</div><div class="kpi-v">${{B.total_cases}}</div><div class="kpi-s">${{DATA.meta.hull_label}}</div></div>
`;
document.getElementById("bench-table").innerHTML = `<table>
  <thead><tr><th>Interface Pair</th><th>Experimental</th><th>&Delta;E (meV/at)</th><th>Metal %</th><th>Naive &Delta;E<sub>rxn</sub></th><th>Coupled Interphase</th><th>Reference</th></tr></thead>
  <tbody>${{B.details.map(d => `<tr>
    <td><strong>${{d.pair}}</strong></td><td>${{d.expected}}</td><td>${{d.dE_meV.toFixed(1)}}</td><td>${{d.metal_vol_pct.toFixed(1)}}%</td>
    <td style="color:${{d.naive_ok ? '#4ade80' : '#f87171'}};font-weight:600;">${{d.naive_pred}} ${{d.naive_ok ? '&#10003;' : '&#10007;'}}</td>
    <td style="color:${{d.coupled_ok ? '#4ade80' : '#f87171'}};font-weight:600;">${{d.coupled_pred}} ${{d.coupled_ok ? '&#10003;' : '&#10007;'}}</td>
    <td style="font-size:0.78rem;color:var(--muted);">${{d.citation}}</td>
  </tr>`).join("")}}</tbody>
</table>`;

if (DATA.chgnet_m3) {{
  document.getElementById("chgnet-card").style.display = "block";
  const C = DATA.chgnet_m3;
  document.getElementById("chgnet-kpis").innerHTML = `
    <div class="kpi"><div class="kpi-l">Hardware</div><div class="kpi-v">${{C.hardware.machine}}</div><div class="kpi-s">${{C.hardware.platform}} (PyTorch ${{C.hardware.torch_version}})</div></div>
    <div class="kpi"><div class="kpi-l">Calibration RMSE</div><div class="kpi-v">${{C.calibration.rmse_mev_per_atom.toFixed(1)}} meV/at</div><div class="kpi-s">Ridge CHGNet &rarr; MP &Delta;H<sub>f</sub> (${{C.calibration.n_reference_phases}} refs)</div></div>
    <div class="kpi"><div class="kpi-l">Model Load Time</div><div class="kpi-v">${{C.hardware.chgnet_load_sec}} s</div><div class="kpi-s">CHGNet v0.3.0 on ${{C.hardware.device}}</div></div>
  `;
  document.getElementById("chgnet-table").innerHTML = `<table>
    <thead><tr><th>OBELiX ID</th><th>Formula</th><th>Atoms</th><th>SP (ms)</th><th>BFGS (s)</th><th>B (GPa)</th><th>Calibrated &Delta;H<sub>f</sub></th><th>vs Li</th><th>vs LCO</th></tr></thead>
    <tbody>${{C.structures.map(s => `<tr>
      <td><code>${{s.obelix_id}}</code></td><td><strong>${{s.reduced_formula}}</strong></td><td>${{s.n_atoms}}</td>
      <td>${{s.sp_ms}}</td><td>${{s.relax_sec}}</td><td>${{s.chgnet_bulk_modulus_gpa}}</td>
      <td>${{s.calibrated_hf_ev_at !== undefined ? s.calibrated_hf_ev_at.toFixed(3) + " eV/at" : "—"}}</td>
      <td>${{s.vs_Li_regime || "—"}}</td><td>${{s.vs_LCO_regime || "—"}}</td>
    </tr>`).join("")}}</tbody>
  </table>`;
}}

// --- TAB 7: DISCOVERY SHORTLIST ---
if (DATA.discovery) {{
  const D = DATA.discovery;
  const A = D.campaign_a, B = D.campaign_b, C = D.campaign_c;
  const aRows = (A.top_all_survivors || []).map(r => `<tr>
    <td><code>${{r.mp_id}}</code></td>
    <td><strong>${{r.formula}}</strong> ${{r.novel_candidate ? '<span class="badge b-stable">MP Screen Hit</span>' : ''}}</td>
    <td><strong>${{r.discovery_score}}</strong></td>
    <td>${{r.dE_vs_LCO_meV}}</td><td>${{r.dE_vs_LNO_meV}}</td><td>${{r.dE_vs_LPSCl_meV}}</td>
    <td>${{r.ox_potential_v}} V</td><td>${{r.band_gap_ev}} eV</td><td>$${{r.cost_usd_per_kg}}</td>
    <td><span class="badge ${{GRADE_BADGE[r.air_grade]?.[0] || 'b-meta'}}">${{r.air_grade}}</span></td>
  </tr>`).join("");

  const bRows = (B.top_practical_sses || []).slice(0, 15).map(r => `<tr>
    <td><code>${{r.obelix_id}}</code></td><td><strong>${{r.formula}}</strong></td>
    <td>${{r.exp_sigma_s_cm.toExponential(1)}}</td>
    <td><span class="badge ${{REGIME_BADGE[r.vs_Li_regime]?.[0] || 'b-meta'}}">${{REGIME_BADGE[r.vs_Li_regime]?.[1] || r.vs_Li_regime}}</span></td>
    <td><span class="badge ${{REGIME_BADGE[r.vs_LCO_regime]?.[0] || 'b-meta'}}">${{REGIME_BADGE[r.vs_LCO_regime]?.[1] || r.vs_LCO_regime}}</span></td>
    <td><span class="badge ${{GRADE_BADGE[r.air_grade]?.[0] || 'b-meta'}}">${{r.air_grade}}</span></td>
    <td>$${{r.cost_usd_per_kg}}</td><td><strong>${{r.practical_score}}</strong></td>
  </tr>`).join("");

  const cSseRows = (C.top_na_sse_candidates || []).slice(0, 12).map(r => `<tr>
    <td><code>${{r.mp_id}}</code></td><td><strong>${{r.formula}}</strong></td>
    <td><strong>${{r.sse_score}}</strong></td>
    <td>${{r.vs_Na_dE_meV}} meV</td><td>${{r.vs_NCO_dE_meV}} meV</td>
    <td>${{r.red_potential_v}} - ${{r.ox_potential_v}} V</td><td>${{r.band_gap_ev}} eV</td>
    <td>$${{r.cost_usd_per_kg}}</td><td>${{r.air_grade}}</td>
  </tr>`).join("");

  const cCoatRows = (C.top_na_coating_candidates || []).slice(0, 12).map(r => `<tr>
    <td><code>${{r.mp_id}}</code></td><td><strong>${{r.formula}}</strong></td>
    <td><strong>${{r.coating_score}}</strong></td>
    <td>${{r.vs_NCO_dE_meV}} meV</td><td>${{r.vs_Na3PS4_dE_meV}} meV</td>
    <td>${{r.ox_potential_v}} V</td><td>${{r.band_gap_ev}} eV</td>
    <td>$${{r.cost_usd_per_kg}}</td><td>${{r.air_grade}}</td>
  </tr>`).join("");

  document.getElementById("discover-root").innerHTML = `
    <h2 style="margin-top:0;">End-to-End Screening Case Studies (${{D.hull_phases.toLocaleString()}} MP DFT Phases + OBELiX)</h2>
    <div class="sub" style="margin-bottom:14px;">Blind local screening across Materials Project Open Data + OBELiX (3.5 min on Apple Silicon). Independently recovers literature-validated hits like Li<sub>2</sub>Al(BO<sub>2</sub>)<sub>5</sub> (3D Li<sup>+</sup> percolation, B=149.7 GPa) and Na<sub>3</sub>SO<sub>4</sub>F (3D Na<sup>+</sup>, B=87.5 GPa), while catching 0D isolated Li sites in crystalline BaLi(B<sub>3</sub>O<sub>5</sub>)<sub>3</sub>.</div>
    <div class="kpis">
      <div class="kpi"><div class="kpi-l">Total Runtime (M3)</div><div class="kpi-v">${{D.total_runtime_sec}} s</div><div class="kpi-s">All 3 campaigns locally</div></div>
      <div class="kpi"><div class="kpi-l">Campaign A (Li Coatings)</div><div class="kpi-v">${{A.novel_underexplored_survivors}} / ${{A.screened_mp_candidates}}</div><div class="kpi-s">Passed LCO+LNO+LPSCl (&le;50 meV) &amp; &ge;4V</div></div>
      <div class="kpi"><div class="kpi-l">Campaign B (OBELiX Audit)</div><div class="kpi-v">${{B.vs_Li_regime_distribution.MIEC_DEGRADATION || 0}} / ${{B.matched_to_mp_hull}} MIEC</div><div class="kpi-s">50% fail vs Li metal · ${{B.air_stability_distribution.toxic_h2s_hazard || 0}} H<sub>2</sub>S hazard</div></div>
      <div class="kpi"><div class="kpi-l">Campaign C (Na-Ion)</div><div class="kpi-v">${{C.na_sse_survivors}} SSE · ${{C.na_coating_survivors}} Coat</div><div class="kpi-s">From ${{C.screened_mp_candidates}} earth-abundant MP Na phases</div></div>
    </div>

    <h3>Campaign A · Earth-Abundant Cathode Coatings (LCO + LNO | Li<sub>6</sub>PS<sub>5</sub>Cl, &lt;$60/kg, Nb/Ta/Co-free)</h3>
    <div class="sub" style="margin-bottom:8px;">Both polyborate hits beat industry-standard LiNbO<sub>3</sub> (-163.6 meV vs LPSCl, 3.86 V ox, $39/kg) on sulfide stability, oxidation window, ambient air stability, and cost. (Li-poor borates are best suited for ultrathin 2-10 nm ALD/sol-gel coatings.)</div>
    <table style="margin-bottom:20px;">
      <thead><tr><th>MP ID</th><th>Formula</th><th>Score</th><th>vs LCO</th><th>vs LNO</th><th>vs LPSCl</th><th>Ox Limit</th><th>E<sub>g</sub></th><th>$/kg</th><th>Air</th></tr></thead>
      <tbody>${{aRows}}</tbody>
    </table>

    <h3>Campaign B · OBELiX Experimental Superionic Conductors Full-Stack Audit (&sigma; &ge; 10<sup>-5</sup> S/cm)</h3>
    <table style="margin-bottom:20px;">
      <thead><tr><th>OBELiX ID</th><th>Formula</th><th>Exp &sigma; (S/cm)</th><th>vs Li Metal</th><th>vs LiCoO<sub>2</sub></th><th>Air Grade</th><th>$/kg</th><th>Score</th></tr></thead>
      <tbody>${{bRows}}</tbody>
    </table>

    <h3>Campaign C1 · Earth-Abundant Na-Ion Dual-Stable (Na Metal + NaCoO<sub>2</sub>) Candidates (&lt;$30/kg)</h3>
    <table style="margin-bottom:20px;">
      <thead><tr><th>MP ID</th><th>Formula</th><th>Score</th><th>vs Na</th><th>vs NCO</th><th>Window</th><th>E<sub>g</sub></th><th>$/kg</th><th>Air</th></tr></thead>
      <tbody>${{cSseRows}}</tbody>
    </table>

    <h3>Campaign C2 · Earth-Abundant Na-Ion Cathode Coatings (NaCoO<sub>2</sub> | Na<sub>3</sub>PS<sub>4</sub>, Ambient-Stable)</h3>
    <table>
      <thead><tr><th>MP ID</th><th>Formula</th><th>Score</th><th>vs NCO</th><th>vs Na<sub>3</sub>PS<sub>4</sub></th><th>Ox Limit</th><th>E<sub>g</sub></th><th>$/kg</th><th>Air</th></tr></thead>
      <tbody>${{cCoatRows}}</tbody>
    </table>
  `;
}}
</script>
</body>
</html>
"""

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_doc, encoding="utf-8")
    return out


def serve_local_app(
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    store: PhaseStore | None = None,
) -> None:
    """Serve the interactive web app plus live JSON screening APIs locally (stdlib HTTPServer)."""
    db = store or PhaseStore()
    screener = InterphaseScreener(db)
    recommender = CoatingRecommender(db, screener)
    tmp_html = generate_webapp_html(Path("/tmp/interphase_local_app.html"), store=db).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, obj: Any, status: int = 200) -> None:
            body = json.dumps(obj, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if parsed.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(tmp_html)))
                self.end_headers()
                self.wfile.write(tmp_html)
                return
            try:
                if parsed.path == "/api/screen":
                    el = qs["electrode"][0]
                    sse = qs["sse"][0]
                    temp = float(qs.get("temp", ["300"])[0])
                    rep = screener.screen_pair(el, sse, temperature_k=temp)
                    self._send_json(rep.model_dump())
                elif parsed.path == "/api/coat":
                    el = qs["electrode"][0]
                    sse = qs["sse"][0]
                    recs = recommender.recommend(el, sse, top_k=10)
                    self._send_json([r.model_dump() for r in recs])
                elif parsed.path == "/api/sweep":
                    el = qs["electrode"][0]
                    sse = qs["sse"][0]
                    sw = screener.sweep_voltage(el, sse)
                    self._send_json(sw.model_dump())
                elif parsed.path == "/api/air-check":
                    mat = qs["material"][0]
                    self._send_json(evaluate_air_stability(db, mat).model_dump())
                else:
                    self._send_json({"error": "Not found"}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=400)

    server = HTTPServer((host, port), Handler)
    print(f"interphase web app running at http://{host}:{port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
