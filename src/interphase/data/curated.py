"""Curated DFT/Materials-Project-consistent reference dataset for solid-state battery screening.

Includes elemental references, anodes, cathodes, oxide/sulfide/halide/nitride solid-state
electrolytes (Li and Na), protective coatings, and key binary/ternary decomposition phases.

Formation energies (eV/atom) are aligned to GGA/GGA+U Materials Project conventions; band gaps
(eV) reflect electronic character (metal vs. narrow-gap semiconductor vs. insulator) grounded
in PBE/HSE/experimental solid-state battery literature (Zhu et al. 2015, Richards et al. 2016,
Xiao et al. 2019, Banerjee et al. 2020).
"""

from __future__ import annotations

from pymatgen.core import Composition

from interphase.models import MaterialRole, PhaseEntry


def _make_entry(
    entry_id: str,
    name: str,
    formula: str,
    role: MaterialRole,
    hf: float,
    gap: float,
    vol_per_atom: float,
    *,
    working_ion: str | None = None,
    bulk_mod: float | None = None,
    shear_mod: float | None = None,
    ea: float | None = None,
    notes: str = "",
) -> PhaseEntry:
    comp = Composition(formula)
    chemsys = "-".join(sorted(el.symbol for el in comp.elements))
    return PhaseEntry(
        entry_id=entry_id,
        name=name,
        formula=formula,
        reduced_formula=comp.reduced_formula,
        chemsys=chemsys,
        role=role,
        working_ion=working_ion,
        formation_energy_per_atom=hf,
        band_gap=gap,
        volume_per_atom=vol_per_atom,
        bulk_modulus=bulk_mod,
        shear_modulus=shear_mod,
        migration_barrier_ev=ea,
        source="curated",
        notes=notes,
    )


def get_curated_entries() -> list[PhaseEntry]:
    """Return the built-in curated reference phase database."""
    E = _make_entry
    R = MaterialRole

    return [
        # =====================================================================
        # 1. ELEMENTAL REFERENCES (dHf = 0.0 eV/atom)
        # =====================================================================
        E("cur-Li", "Li metal", "Li", R.ANODE, 0.0, 0.0, 20.6, working_ion="Li", bulk_mod=11.0, shear_mod=3.4),
        E("cur-Na", "Na metal", "Na", R.ANODE, 0.0, 0.0, 37.8, working_ion="Na", bulk_mod=6.3, shear_mod=2.0),
        E("cur-C", "Graphite", "C", R.ANODE, 0.0, 0.0, 8.8, working_ion="Li", bulk_mod=34.0, shear_mod=15.0),
        E("cur-Si", "Silicon", "Si", R.ANODE, 0.0, 1.12, 20.0, working_ion="Li", bulk_mod=98.0, shear_mod=66.0),
        E("cur-O", "Oxygen", "O2", R.ELEMENT, 0.0, 6.0, 14.0),
        E("cur-S", "Sulfur", "S", R.ELEMENT, 0.0, 2.6, 25.8),
        E("cur-P", "Phosphorus", "P", R.ELEMENT, 0.0, 1.8, 19.0),
        E("cur-Cl", "Chlorine", "Cl2", R.ELEMENT, 0.0, 5.5, 29.0),
        E("cur-F", "Fluorine", "F2", R.ELEMENT, 0.0, 8.0, 15.0),
        E("cur-N", "Nitrogen", "N2", R.ELEMENT, 0.0, 7.0, 16.0),
        E("cur-B", "Boron", "B", R.ELEMENT, 0.0, 1.5, 7.3),
        E("cur-Al", "Aluminum", "Al", R.ELEMENT, 0.0, 0.0, 16.6),
        E("cur-Ti", "Titanium", "Ti", R.ELEMENT, 0.0, 0.0, 17.6),
        E("cur-Mn", "Manganese", "Mn", R.ELEMENT, 0.0, 0.0, 12.2),
        E("cur-Fe", "Iron", "Fe", R.ELEMENT, 0.0, 0.0, 11.8),
        E("cur-Co", "Cobalt", "Co", R.ELEMENT, 0.0, 0.0, 11.1),
        E("cur-Ni", "Nickel", "Ni", R.ELEMENT, 0.0, 0.0, 10.9),
        E("cur-Ge", "Germanium", "Ge", R.ELEMENT, 0.0, 0.67, 22.6),
        E("cur-Y", "Yttrium", "Y", R.ELEMENT, 0.0, 0.0, 33.0),
        E("cur-Zr", "Zirconium", "Zr", R.ELEMENT, 0.0, 0.0, 23.3),
        E("cur-Nb", "Niobium", "Nb", R.ELEMENT, 0.0, 0.0, 18.0),
        E("cur-In", "Indium", "In", R.ELEMENT, 0.0, 0.0, 26.2),
        E("cur-La", "Lanthanum", "La", R.ELEMENT, 0.0, 0.0, 37.5),
        E("cur-Ta", "Tantalum", "Ta", R.ELEMENT, 0.0, 0.0, 18.1),
        E("cur-Sc", "Scandium", "Sc", R.ELEMENT, 0.0, 0.0, 25.0),
        E("cur-Sn", "Tin", "Sn", R.ELEMENT, 0.0, 0.0, 27.0),
        E("cur-Br", "Bromine", "Br2", R.ELEMENT, 0.0, 2.5, 32.0),

        # =====================================================================
        # 2. ANODES (INTERCALATION & ALLOY)
        # =====================================================================
        E("cur-LTO", "Li4Ti5O12 (LTO)", "Li4Ti5O12", R.ANODE, -2.99, 2.8, 10.7, working_ion="Li", bulk_mod=138.0, shear_mod=76.0, ea=0.35, notes="Zero-strain 1.55 V spinel anode"),
        E("cur-LiC6", "Lithiated graphite (LiC6)", "LiC6", R.ANODE, -0.025, 0.0, 9.8, working_ion="Li"),
        E("cur-Li22Si5", "Li22Si5 alloy", "Li22Si5", R.DECOMPOSITION, -0.25, 0.0, 16.5, working_ion="Li"),

        # =====================================================================
        # 3. CATHODES (Li & Na)
        # =====================================================================
        E("cur-LCO", "LiCoO2 (LCO)", "LiCoO2", R.CATHODE, -1.78, 2.4, 8.1, working_ion="Li", bulk_mod=149.0, shear_mod=80.0, notes="Canonical 4V layered oxide cathode"),
        E("cur-LCO-chg", "Li0.5CoO2 (charged LCO)", "LiCo2O4", R.CATHODE, -1.52, 0.0, 8.4, working_ion="Li", notes="Delithiated ~4.2V LCO state"),
        E("cur-LFP", "LiFePO4 (LFP)", "LiFePO4", R.CATHODE, -2.41, 3.6, 10.4, working_ion="Li", bulk_mod=94.0, shear_mod=48.0, notes="3.45V olivine phosphate cathode"),
        E("cur-FP", "FePO4 (charged LFP)", "FePO4", R.CATHODE, -2.20, 2.1, 11.4, working_ion="Li", notes="Delithiated LFP"),
        E("cur-LMO", "LiMn2O4 (LMO)", "LiMn2O4", R.CATHODE, -2.07, 1.2, 9.9, working_ion="Li", bulk_mod=121.0, shear_mod=66.0, notes="4V spinel cathode"),
        E("cur-LNO", "LiNiO2 (LNO)", "LiNiO2", R.CATHODE, -1.55, 0.5, 8.4, working_ion="Li", bulk_mod=132.0, shear_mod=71.0, notes="Ni-rich layered oxide proxy for NMC811"),
        E("cur-NCO", "NaCoO2 (NCO)", "NaCoO2", R.CATHODE, -1.68, 2.1, 9.8, working_ion="Na", notes="Layered sodium cathode"),
        E("cur-NFP", "NaFePO4 (NFP)", "NaFePO4", R.CATHODE, -2.35, 3.4, 11.5, working_ion="Na", notes="Sodium iron phosphate cathode"),

        # =====================================================================
        # 4. SOLID-STATE ELECTROLYTES (SSEs)
        # =====================================================================
        # Oxides
        E("cur-LLZO", "LLZO (Li7La3Zr2O12)", "Li7La3Zr2O12", R.SSE, -3.07, 5.5, 11.5, working_ion="Li", bulk_mod=117.0, shear_mod=61.0, ea=0.30, notes="Garnet oxide; kinetically/nearly thermodynamically stable vs Li metal"),
        E("cur-LATP", "LATP (LiTi2(PO4)3)", "LiTi2P3O12", R.SSE, -3.14, 3.4, 11.2, working_ion="Li", bulk_mod=88.0, shear_mod=42.0, ea=0.28, notes="NASICON oxide; reduces Ti4+ -> Ti3+/Ti0 vs Li metal"),
        E("cur-LLTO", "LLTO (Li0.5La0.5TiO3)", "LiLaTi2O6", R.SSE, -3.22, 3.2, 11.9, working_ion="Li", bulk_mod=143.0, shear_mod=79.0, ea=0.33, notes="Perovskite oxide; Ti4+ reduction vs Li metal"),
        E("cur-LiPON", "LiPON (Li2PO2N)", "Li2PO2N", R.SSE, -2.18, 5.2, 10.2, working_ion="Li", bulk_mod=58.0, shear_mod=31.0, ea=0.55, notes="Thin-film oxynitride; forms passivating Li3N+Li3P+Li2O SEI vs Li"),
        E("cur-NZSP", "NASICON (Na3Zr2Si2PO12)", "Na3Zr2Si2PO12", R.SSE, -3.18, 4.8, 12.8, working_ion="Na", bulk_mod=74.0, shear_mod=37.0, ea=0.26, notes="Sodium NASICON; high stability vs Na metal"),

        # Sulfides
        E("cur-LPS", "beta-Li3PS4 (LPS)", "Li3PS4", R.SSE, -1.25, 3.4, 19.8, working_ion="Li", bulk_mod=24.0, shear_mod=11.0, ea=0.36, notes="Thiophosphate sulfide; forms passivating Li2S+Li3P SEI vs Li"),
        E("cur-LPSCl", "Argyrodite (Li6PS5Cl)", "Li6PS5Cl", R.SSE, -1.44, 3.2, 18.6, working_ion="Li", bulk_mod=28.0, shear_mod=13.0, ea=0.22, notes="Argyrodite sulfide; forms insulating Li2S+Li3P+LiCl SEI vs Li; reacts with bare LCO"),
        E("cur-LPSBr", "Argyrodite (Li6PS5Br)", "Li6PS5Br", R.SSE, -1.40, 3.0, 19.4, working_ion="Li", bulk_mod=26.0, shear_mod=12.0, ea=0.24, notes="Bromide argyrodite; passivating SEI vs Li"),
        E("cur-Li7P3S11", "Li7P3S11", "Li7P3S11", R.SSE, -1.16, 2.9, 20.4, working_ion="Li", bulk_mod=22.0, shear_mod=10.0, ea=0.19, notes="Glass-ceramic superionic sulfide"),
        E("cur-LGPS", "LGPS (Li10GeP2S12)", "Li10GeP2S12", R.SSE, -1.23, 3.1, 19.6, working_ion="Li", bulk_mod=27.0, shear_mod=11.5, ea=0.22, notes="Superionic sulfide; reduces to metallic Li15Ge4 vs Li metal (MIEC!)"),
        E("cur-LSPS", "Li10SnP2S12 (LSPS)", "Li10SnP2S12", R.SSE, -1.21, 2.8, 20.5, working_ion="Li", bulk_mod=25.0, shear_mod=10.5, ea=0.25, notes="Sn-substituted LGPS; reduces to metallic Li-Sn alloys vs Li"),
        E("cur-Na3PS4", "Na3PS4", "Na3PS4", R.SSE, -1.18, 3.2, 23.1, working_ion="Na", bulk_mod=21.0, shear_mod=9.5, ea=0.28, notes="Sodium thiophosphate; forms passivating Na2S+Na3P vs Na"),

        # Halides & Anti-perovskites
        E("cur-Li3ClO", "Li3OCl (anti-perovskite)", "Li3ClO", R.SSE, -2.06, 4.5, 11.4, working_ion="Li", bulk_mod=54.0, shear_mod=26.0, ea=0.26, notes="Anti-perovskite; near-zero reaction energy vs Li metal"),
        E("cur-LIC", "Li3InCl6 (LIC)", "Li3InCl6", R.SSE, -1.79, 4.3, 21.8, working_ion="Li", bulk_mod=22.0, shear_mod=10.0, ea=0.31, notes="Halide SSE; stable vs 4V LCO/NMC, reduces to metallic Li-In vs Li metal"),
        E("cur-LYC", "Li3YCl6 (LYC)", "Li3YCl6", R.SSE, -2.28, 5.4, 22.9, working_ion="Li", bulk_mod=21.0, shear_mod=9.5, ea=0.34, notes="Halide SSE; high-voltage cathode stable, reduces to metallic Y vs Li metal"),
        E("cur-LSC", "Li3ScCl6 (LSC)", "Li3ScCl6", R.SSE, -2.20, 5.1, 21.2, working_ion="Li", bulk_mod=24.0, shear_mod=11.0, ea=0.29, notes="Scandium halide SSE; very expensive Sc"),
        E("cur-LZC", "Li2ZrCl6 (LZC)", "Li2ZrCl6", R.SSE, -2.14, 4.6, 22.4, working_ion="Li", bulk_mod=20.0, shear_mod=9.0, ea=0.35, notes="Low-cost halide SSE; cathode compatible, unstable vs Li metal"),

        # =====================================================================
        # 5. PROTECTIVE COATINGS / BUFFER LAYERS
        # =====================================================================
        E("cur-LiNbO3", "LiNbO3", "LiNbO3", R.COATING, -2.76, 3.8, 10.6, working_ion="Li", bulk_mod=112.0, shear_mod=66.0, ea=0.38, notes="Benchmark cathode coating for sulfide ASSBs"),
        E("cur-LiTaO3", "LiTaO3", "LiTaO3", R.COATING, -2.97, 4.6, 10.7, working_ion="Li", bulk_mod=121.0, shear_mod=72.0, ea=0.40, notes="Ultra-stable cathode coating; high Ta cost"),
        E("cur-Li3BO3", "Li3BO3", "Li3BO3", R.COATING, -2.81, 5.6, 9.7, working_ion="Li", bulk_mod=73.0, shear_mod=38.0, ea=0.45, notes="Low-melting oxide buffer & sintering aid"),
        E("cur-Li2ZrO3", "Li2ZrO3", "Li2ZrO3", R.COATING, -3.02, 5.2, 10.9, working_ion="Li", bulk_mod=125.0, shear_mod=69.0, ea=0.46, notes="Chemically stable oxide cathode coating"),
        E("cur-LiAlO2", "LiAlO2", "LiAlO2", R.COATING, -3.05, 6.2, 9.8, working_ion="Li", bulk_mod=129.0, shear_mod=75.0, ea=0.48, notes="Wide-gap low-cost oxide coating"),
        E("cur-Li3PO4", "Li3PO4", "Li3PO4", R.COATING, -2.72, 6.0, 10.0, working_ion="Li", bulk_mod=78.0, shear_mod=42.0, ea=0.42, notes="Wide-window phosphate coating; dual-stable vs sulfides & cathodes"),
        E("cur-Li2SiO3", "Li2SiO3", "Li2SiO3", R.COATING, -2.86, 5.5, 9.9, working_ion="Li", bulk_mod=82.0, shear_mod=44.0, ea=0.49, notes="Abundant silicate coating"),
        E("cur-Li2TiO3", "Li2TiO3", "Li2TiO3", R.COATING, -2.93, 3.6, 10.4, working_ion="Li", bulk_mod=126.0, shear_mod=70.0, ea=0.44, notes="Titanate cathode coating (reduces vs Li metal)"),
        E("cur-Al2O3", "Al2O3", "Al2O3", R.COATING, -3.45, 6.4, 8.5, working_ion="Li", bulk_mod=252.0, shear_mod=162.0, ea=0.85, notes="ALD ultrathin barrier; high migration barrier if thick"),
        E("cur-LiF", "LiF", "LiF", R.COATING, -3.14, 8.9, 8.1, working_ion="Li", bulk_mod=66.0, shear_mod=45.0, ea=0.72, notes="Ultra-wide window electronic insulator; classic anode SEI buffer"),
        E("cur-Li3N", "Li3N", "Li3N", R.COATING, -0.51, 1.3, 11.4, working_ion="Li", bulk_mod=48.0, shear_mod=24.0, ea=0.25, notes="Fast Li+ conductor stable vs Li metal; oxidizes easily (>0.45 V)"),
        E("cur-Na3PO4", "Na3PO4", "Na3PO4", R.COATING, -2.56, 5.4, 12.1, working_ion="Na", bulk_mod=54.0, shear_mod=28.0, ea=0.44, notes="Sodium phosphate buffer coating"),
        E("cur-NaNbO3", "NaNbO3", "NaNbO3", R.COATING, -2.68, 3.4, 12.0, working_ion="Na", bulk_mod=110.0, shear_mod=58.0, ea=0.42, notes="Sodium niobate cathode coating"),

        # =====================================================================
        # 6. BINARY & TERNARY DECOMPOSITION / INTERPHASE PHASES
        # =====================================================================
        # Alkali binaries
        E("cur-Li2O", "Li2O", "Li2O", R.DECOMPOSITION, -2.07, 5.3, 8.3, working_ion="Li"),
        E("cur-Li2O2", "Li2O2", "Li2O2", R.DECOMPOSITION, -1.65, 2.2, 10.6, working_ion="Li"),
        E("cur-Li2S", "Li2S", "Li2S", R.DECOMPOSITION, -1.49, 3.5, 15.6, working_ion="Li"),
        E("cur-Li3P", "Li3P", "Li3P", R.DECOMPOSITION, -0.79, 0.72, 14.3, working_ion="Li"),
        E("cur-LiP", "LiP", "LiP", R.DECOMPOSITION, -0.58, 0.65, 14.9, working_ion="Li"),
        E("cur-LiP7", "LiP7", "LiP7", R.DECOMPOSITION, -0.22, 1.1, 17.5, working_ion="Li"),
        E("cur-LiCl", "LiCl", "LiCl", R.DECOMPOSITION, -2.06, 6.5, 17.0, working_ion="Li"),
        E("cur-LiBr", "LiBr", "LiBr", R.DECOMPOSITION, -1.80, 5.6, 20.8, working_ion="Li"),
        E("cur-Li2SO4", "Li2SO4", "Li2SO4", R.DECOMPOSITION, -2.14, 6.1, 11.7, working_ion="Li"),
        E("cur-Li4P2S6", "Li4P2S6", "Li4P2S6", R.DECOMPOSITION, -1.11, 2.5, 18.8, working_ion="Li"),
        E("cur-Li4GeS4", "Li4GeS4", "Li4GeS4", R.DECOMPOSITION, -1.21, 2.7, 19.3, working_ion="Li"),
        E("cur-Li4SnS4", "Li4SnS4", "Li4SnS4", R.DECOMPOSITION, -1.19, 2.4, 20.4, working_ion="Li"),
        E("cur-Na2O", "Na2O", "Na2O", R.DECOMPOSITION, -1.44, 2.4, 14.1, working_ion="Na"),
        E("cur-Na2S", "Na2S", "Na2S", R.DECOMPOSITION, -1.28, 2.9, 22.8, working_ion="Na"),
        E("cur-Na3P", "Na3P", "Na3P", R.DECOMPOSITION, -0.60, 0.55, 22.0, working_ion="Na"),
        E("cur-NaCl", "NaCl", "NaCl", R.DECOMPOSITION, -2.02, 5.8, 22.4, working_ion="Na"),
        E("cur-Na2SO4", "Na2SO4", "Na2SO4", R.DECOMPOSITION, -2.04, 5.6, 14.8, working_ion="Na"),

        # Li-metal / Na-metal reduction alloys (METALLIC -> MIEC risk!)
        E("cur-Li15Ge4", "Li15Ge4", "Li15Ge4", R.DECOMPOSITION, -0.35, 0.0, 17.6, working_ion="Li", notes="Metallic Li-Ge alloy formed on LGPS reduction"),
        E("cur-Li7Ge2", "Li7Ge2", "Li7Ge2", R.DECOMPOSITION, -0.34, 0.0, 17.9, working_ion="Li"),
        E("cur-Li17Sn4", "Li17Sn4", "Li17Sn4", R.DECOMPOSITION, -0.33, 0.0, 19.5, working_ion="Li", notes="Metallic Li-Sn alloy"),
        E("cur-LiIn", "LiIn", "LiIn", R.DECOMPOSITION, -0.27, 0.0, 21.8, working_ion="Li", notes="Metallic Li-In alloy formed on Li3InCl6 reduction"),
        E("cur-Li13In3", "Li13In3", "Li13In3", R.DECOMPOSITION, -0.23, 0.0, 19.6, working_ion="Li", notes="Metallic Li-rich In alloy"),

        # Phosphorus / Sulfur / Halide / Oxide binaries
        E("cur-P2S5", "P2S5", "P2S5", R.DECOMPOSITION, -0.68, 2.3, 21.5),
        E("cur-P4S10", "P4S10", "P4S10", R.DECOMPOSITION, -0.68, 2.3, 21.5),
        E("cur-P2O5", "P2O5", "P2O5", R.DECOMPOSITION, -2.28, 4.9, 13.8),
        E("cur-GeS2", "GeS2", "GeS2", R.DECOMPOSITION, -0.61, 2.2, 23.0),
        E("cur-SnS2", "SnS2", "SnS2", R.DECOMPOSITION, -0.58, 1.8, 24.4),
        E("cur-InCl3", "InCl3", "InCl3", R.DECOMPOSITION, -1.32, 3.2, 24.0),
        E("cur-YCl3", "YCl3", "YCl3", R.DECOMPOSITION, -2.54, 5.1, 26.5),
        E("cur-ScCl3", "ScCl3", "ScCl3", R.DECOMPOSITION, -2.38, 4.8, 23.2),
        E("cur-ZrCl4", "ZrCl4", "ZrCl4", R.DECOMPOSITION, -2.02, 4.1, 25.0),
        E("cur-In2O3", "In2O3", "In2O3", R.DECOMPOSITION, -1.94, 2.7, 13.0),
        E("cur-Y2O3", "Y2O3", "Y2O3", R.DECOMPOSITION, -3.95, 5.5, 14.9),
        E("cur-Sc2O3", "Sc2O3", "Sc2O3", R.DECOMPOSITION, -3.94, 5.7, 11.9),
        E("cur-La2O3", "La2O3", "La2O3", R.DECOMPOSITION, -3.72, 4.8, 16.5),
        E("cur-ZrO2", "ZrO2", "ZrO2", R.DECOMPOSITION, -3.75, 4.9, 11.8),
        E("cur-B2O3", "B2O3", "B2O3", R.DECOMPOSITION, -2.68, 6.2, 10.7),
        E("cur-SiO2", "SiO2", "SiO2", R.DECOMPOSITION, -3.15, 6.0, 12.6),
        E("cur-Nb2O5", "Nb2O5", "Nb2O5", R.DECOMPOSITION, -2.84, 3.1, 13.0),
        E("cur-NbO2", "NbO2", "NbO2", R.DECOMPOSITION, -2.68, 0.5, 11.2),
        E("cur-NbO", "NbO", "NbO", R.DECOMPOSITION, -2.18, 0.0, 10.0),
        E("cur-Ta2O5", "Ta2O5", "Ta2O5", R.DECOMPOSITION, -3.05, 3.9, 13.2),
        E("cur-NbS2", "NbS2", "NbS2", R.DECOMPOSITION, -1.18, 0.0, 18.0),
        E("cur-LiNbS2", "LiNbS2", "LiNbS2", R.DECOMPOSITION, -1.42, 0.0, 15.8),
        E("cur-TaS2", "TaS2", "TaS2", R.DECOMPOSITION, -1.15, 0.0, 18.1),

        # Titanium reduction ladder (explains LATP/LLTO instability vs Li metal!)
        E("cur-TiO2", "TiO2", "TiO2", R.DECOMPOSITION, -3.28, 3.0, 10.4),
        E("cur-Ti2O3", "Ti2O3", "Ti2O3", R.DECOMPOSITION, -3.16, 0.05, 10.4, notes="Narrow-gap/metallic reduced Ti3+ oxide"),
        E("cur-TiO", "TiO", "TiO", R.DECOMPOSITION, -2.76, 0.0, 9.5, notes="Metallic Ti2+ oxide"),
        E("cur-LiTiO2", "LiTiO2", "LiTiO2", R.DECOMPOSITION, -2.82, 0.0, 9.9, notes="Reduced Ti3+ oxide formed during LATP/LLTO reduction"),
        E("cur-TiP", "TiP", "TiP", R.DECOMPOSITION, -1.25, 0.0, 12.6, notes="Metallic titanium phosphide formed on LATP reduction"),
        E("cur-Ti3P", "Ti3P", "Ti3P", R.DECOMPOSITION, -0.82, 0.0, 14.3, notes="Metallic titanium phosphide"),
        E("cur-TiS2", "TiS2", "TiS2", R.DECOMPOSITION, -1.35, 0.2, 18.9),

        # Transition-metal cathode decomposition phases (Co, Fe, Mn, Ni)
        E("cur-CoO", "CoO", "CoO", R.DECOMPOSITION, -1.25, 2.2, 9.7),
        E("cur-Co3O4", "Co3O4", "Co3O4", R.DECOMPOSITION, -1.36, 1.5, 9.5),
        E("cur-Co9S8", "Co9S8", "Co9S8", R.DECOMPOSITION, -0.62, 0.0, 14.5, notes="Metallic cobalt sulfide formed at LCO|sulfide interfaces"),
        E("cur-Co3S4", "Co3S4", "Co3S4", R.DECOMPOSITION, -0.65, 0.0, 14.9, notes="Metallic/semimetallic cobalt sulfide"),
        E("cur-CoS2", "CoS2", "CoS2", R.DECOMPOSITION, -0.60, 0.0, 15.6, notes="Metallic cobalt disulfide"),
        E("cur-CoP", "CoP", "CoP", R.DECOMPOSITION, -0.64, 0.0, 11.4, notes="Metallic cobalt phosphide"),
        E("cur-CoCl2", "CoCl2", "CoCl2", R.DECOMPOSITION, -1.10, 2.4, 21.0),
        E("cur-Li2CoCl4", "Li2CoCl4", "Li2CoCl4", R.DECOMPOSITION, -1.68, 2.8, 18.8),

        E("cur-FeO", "FeO", "FeO", R.DECOMPOSITION, -1.38, 1.8, 10.2),
        E("cur-Fe2O3", "Fe2O3", "Fe2O3", R.DECOMPOSITION, -1.72, 2.0, 10.1),
        E("cur-Fe3O4", "Fe3O4", "Fe3O4", R.DECOMPOSITION, -1.68, 0.0, 10.5),
        E("cur-FeS", "FeS", "FeS", R.DECOMPOSITION, -0.56, 0.0, 15.1),
        E("cur-FeS2", "FeS2", "FeS2", R.DECOMPOSITION, -0.63, 0.9, 13.3),
        E("cur-Fe2P", "Fe2P", "Fe2P", R.DECOMPOSITION, -0.52, 0.0, 11.4),
        E("cur-FeCl2", "FeCl2", "FeCl2", R.DECOMPOSITION, -1.18, 2.6, 21.5),
        E("cur-FeCl3", "FeCl3", "FeCl3", R.DECOMPOSITION, -1.03, 1.9, 22.8),

        E("cur-MnO", "MnO", "MnO", R.DECOMPOSITION, -1.98, 2.4, 11.0),
        E("cur-Mn3O4", "Mn3O4", "Mn3O4", R.DECOMPOSITION, -2.07, 1.8, 11.2),
        E("cur-MnO2", "MnO2", "MnO2", R.DECOMPOSITION, -1.84, 1.2, 10.3),
        E("cur-MnS", "MnS", "MnS", R.DECOMPOSITION, -1.12, 2.3, 17.6),
        E("cur-MnCl2", "MnCl2", "MnCl2", R.DECOMPOSITION, -1.64, 3.2, 22.0),

        E("cur-NiO", "NiO", "NiO", R.DECOMPOSITION, -1.24, 3.1, 9.1),
        E("cur-Ni3S2", "Ni3S2", "Ni3S2", R.DECOMPOSITION, -0.49, 0.0, 14.3, notes="Metallic nickel sulfide"),
        E("cur-NiS", "NiS", "NiS", R.DECOMPOSITION, -0.51, 0.0, 14.0),
        E("cur-NiS2", "NiS2", "NiS2", R.DECOMPOSITION, -0.50, 0.3, 15.2),
        E("cur-NiCl2", "NiCl2", "NiCl2", R.DECOMPOSITION, -1.05, 2.5, 20.4),

        # Additional ternary phosphates / sulfates / oxides relevant to coatings & cathodes
        E("cur-Co3P2O8", "Co3(PO4)2", "Co3P2O8", R.DECOMPOSITION, -2.26, 2.8, 11.3),
        E("cur-LaPO4", "LaPO4", "LaPO4", R.DECOMPOSITION, -3.38, 5.8, 12.6),
        E("cur-ZrP2O7", "ZrP2O7", "ZrP2O7", R.DECOMPOSITION, -3.22, 5.4, 12.2),
        E("cur-Li2La2Ti3O10", "Li2La2Ti3O10", "Li2La2Ti3O10", R.DECOMPOSITION, -3.24, 3.4, 11.6),
        E("cur-ZrS2", "ZrS2", "ZrS2", R.DECOMPOSITION, -1.96, 1.5, 21.8),
        E("cur-La2S3", "La2S3", "La2S3", R.DECOMPOSITION, -2.42, 2.1, 22.4),
        E("cur-Al2S3", "Al2S3", "Al2S3", R.DECOMPOSITION, -1.45, 3.1, 20.2),
        E("cur-B2S3", "B2S3", "B2S3", R.DECOMPOSITION, -0.55, 2.4, 18.0),
        E("cur-SiS2", "SiS2", "SiS2", R.DECOMPOSITION, -0.78, 2.5, 22.6),
        E("cur-LiAlCl4", "LiAlCl4", "LiAlCl4", R.DECOMPOSITION, -2.01, 5.6, 21.4),
        E("cur-Li2S2O7", "Li2S2O7", "Li2S2O7", R.DECOMPOSITION, -2.18, 5.5, 12.4),
        E("cur-SO2", "SO2", "SO2", R.DECOMPOSITION, -1.06, 4.1, 18.0),
        E("cur-CoSO4", "CoSO4", "CoSO4", R.DECOMPOSITION, -1.55, 2.4, 12.8),
        E("cur-LiCoPO4", "LiCoPO4", "LiCoPO4", R.DECOMPOSITION, -2.32, 3.1, 10.2),
        E("cur-LiInO2", "LiInO2", "LiInO2", R.DECOMPOSITION, -2.05, 3.3, 12.0),
        E("cur-LiYO2", "LiYO2", "LiYO2", R.DECOMPOSITION, -3.26, 5.2, 13.0),

        # =====================================================================
        # 7. AIR / MOISTURE / HYDROLYSIS PHASES (H2O, CO2, H2S, HCl, LiOH, Li2CO3)
        # =====================================================================
        E("cur-H", "Hydrogen", "H2", R.ELEMENT, 0.0, 8.0, 12.0),
        E("cur-H2O", "Water (H2O)", "H2O", R.DECOMPOSITION, -0.99, 7.0, 10.0),
        E("cur-CO2", "Carbon dioxide (CO2)", "CO2", R.DECOMPOSITION, -1.36, 7.5, 16.0),
        E("cur-H2S", "Hydrogen sulfide (H2S)", "H2S", R.DECOMPOSITION, -0.14, 4.5, 17.5, notes="Toxic gas released by sulfide SSE hydrolysis"),
        E("cur-HCl", "Hydrogen chloride (HCl)", "HCl", R.DECOMPOSITION, -0.48, 6.0, 18.0, notes="Corrosive gas from halide SSE hydrolysis"),
        E("cur-LiOH", "LiOH", "LiOH", R.DECOMPOSITION, -1.68, 4.5, 9.2, working_ion="Li"),
        E("cur-Li2CO3", "Li2CO3", "Li2CO3", R.DECOMPOSITION, -2.10, 5.1, 9.8, working_ion="Li", notes="Insulating carbonate formed on garnet/oxide SSEs in air"),
        E("cur-NaOH", "NaOH", "NaOH", R.DECOMPOSITION, -1.48, 4.1, 10.4, working_ion="Na"),
        E("cur-Na2CO3", "Na2CO3", "Na2CO3", R.DECOMPOSITION, -1.96, 4.6, 11.4, working_ion="Na"),
        E("cur-H3PO4", "H3PO4", "H3PO4", R.DECOMPOSITION, -1.66, 5.5, 11.0),
        E("cur-LaOH3", "La(OH)3", "LaH3O3", R.DECOMPOSITION, -2.12, 4.8, 10.5),
        E("cur-InOH3", "In(OH)3", "InH3O3", R.DECOMPOSITION, -1.45, 3.2, 10.8),
        E("cur-YOH3", "Y(OH)3", "YH3O3", R.DECOMPOSITION, -2.15, 5.1, 10.2),
        E("cur-GeO2", "GeO2", "GeO2", R.DECOMPOSITION, -2.02, 4.6, 13.0),
        E("cur-Li2GeO3", "Li2GeO3", "Li2GeO3", R.DECOMPOSITION, -2.25, 4.4, 11.4, working_ion="Li"),
    ]
