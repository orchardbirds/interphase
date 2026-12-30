"""Pydantic data models for coupled solid-state battery interface screening."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class MaterialRole(StrEnum):
    ANODE = "anode"
    CATHODE = "cathode"
    SSE = "sse"
    COATING = "coating"
    DECOMPOSITION = "decomposition"
    ELEMENT = "element"
    CANDIDATE = "candidate"


class InterphaseRegime(StrEnum):
    THERMODYNAMICALLY_STABLE = "THERMODYNAMICALLY_STABLE"
    PASSIVATING_SEI = "PASSIVATING_SEI"
    KINETICALLY_METASTABLE = "KINETICALLY_METASTABLE"
    MIEC_DEGRADATION = "MIEC_DEGRADATION"
    SEVERE_REACTION = "SEVERE_REACTION"


class PhaseEntry(BaseModel):
    """Canonical phase entry stored in the local DuckDB cache."""

    entry_id: str
    name: str
    formula: str
    reduced_formula: str
    chemsys: str
    role: MaterialRole = MaterialRole.DECOMPOSITION
    working_ion: str | None = None
    formation_energy_per_atom: float = Field(
        description="Formation energy in eV/atom relative to elemental ground states."
    )
    band_gap: float = Field(default=0.0, ge=0.0, description="Electronic band gap in eV.")
    volume_per_atom: float = Field(gt=0.0, description="Molar volume normalized per atom (A^3/atom).")
    bulk_modulus: float | None = Field(default=None, description="Voigt-Reuss-Hill bulk modulus (GPa).")
    shear_modulus: float | None = Field(default=None, description="Voigt-Reuss-Hill shear modulus (GPa).")
    migration_barrier_ev: float | None = Field(
        default=None, description="Working-ion migration barrier E_a (eV) from BVSE/NEB/literature."
    )
    source: str = "curated"
    notes: str = ""
    structure_cif: str | None = None

    @property
    def is_metal(self) -> bool:
        return self.band_gap < 0.1

    @property
    def is_insulator(self) -> bool:
        return self.band_gap >= 1.5


class DecompositionProduct(BaseModel):
    """Single decomposition phase formed at the critical interface mixing ratio."""

    formula: str
    reduced_formula: str
    entry_id: str | None = None
    molar_fraction: float = Field(ge=0.0, le=1.0)
    atom_fraction: float = Field(ge=0.0, le=1.0)
    volume_fraction: float = Field(ge=0.0, le=1.0)
    band_gap: float = Field(ge=0.0)
    volume_per_atom: float = Field(gt=0.0)
    electronic_class: str = Field(description="metal | narrow_semiconductor | insulator")


class ThermodynamicResult(BaseModel):
    """Thermodynamic driving force and decomposition pathway at an interface."""

    reactant_a: str
    reactant_b: str
    critical_mixing_ratio: float = Field(
        description="Molar fraction x of reactant_b (normalized per atom) at peak reaction driving force."
    )
    reaction_energy_ev_per_atom: float = Field(
        description="Most negative interfacial reaction energy in eV/atom (<= 0)."
    )
    reaction_energy_mev_per_atom: float
    reaction_equation: str
    products: list[DecompositionProduct]
    open_element: str | None = None
    voltage_vs_ion: float | None = None
    temperature_k: float = 300.0
    gas_products: list[str] = Field(default_factory=list)


class PassivationResult(BaseModel):
    """Electronic passivation and percolation risk of the predicted interphase."""

    metallic_volume_fraction: float = Field(ge=0.0, le=1.0)
    narrow_gap_volume_fraction: float = Field(ge=0.0, le=1.0)
    insulator_volume_fraction: float = Field(ge=0.0, le=1.0)
    effective_band_gap_ev: float = Field(ge=0.0)
    min_product_band_gap_ev: float = Field(ge=0.0)
    percolates_electronically: bool = Field(
        description="True when metallic volume fraction exceeds 3D continuum percolation threshold (0.16)."
    )
    miec_risk: bool = Field(
        description="True when metallic products exceed partial MIEC threshold (0.05) or percolate."
    )
    self_passivating: bool
    metallic_phases: list[str] = Field(default_factory=list)
    alkali_conducting_volume_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    ion_blocking_volume_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_interphase_ea_ev: float | None = None
    ionic_resistance_class: str = Field(
        default="low", description="low | moderate | blocking"
    )
    blocking_phases: list[str] = Field(default_factory=list)


class MechanicalResult(BaseModel):
    """Chemo-mechanical compatibility and dendrite suppression metrics."""

    reaction_volume_change_pct: float = Field(
        description="Percentage volume change (V_products - V_reactants) / V_reactants * 100."
    )
    fracture_risk: str = Field(description="low | moderate | high")
    sse_bulk_modulus_gpa: float | None = None
    sse_shear_modulus_gpa: float | None = None
    pugh_ratio: float | None = Field(
        default=None, description="B/G ratio; > 1.75 indicates ductility, < 1.75 indicates brittleness."
    )
    ductile: bool | None = None
    dendrite_suppression_ok: bool | None = Field(
        default=None, description="Monroe-Newman criterion: G_SSE >= 2 * G_anode."
    )


class ElectrochemicalWindowResult(BaseModel):
    """Electrochemical stability window of a solid electrolyte vs. its working ion."""

    formula: str
    working_ion: str
    reduction_potential_v: float
    oxidation_potential_v: float
    window_width_v: float
    reduction_products: list[str] = Field(default_factory=list)
    oxidation_products: list[str] = Field(default_factory=list)


class TransportResult(BaseModel):
    """Ion transport barrier and estimated room-temperature conductivity."""

    working_ion: str
    migration_barrier_ev: float | None = None
    estimated_conductivity_s_cm: float | None = None
    method: str = "curated"
    percolation_dimension: int | None = None


class SupplyChainMetrics(BaseModel):
    """Elemental cost and supply-chain concentration risk."""

    formula: str
    estimated_cost_usd_per_kg: float
    max_supply_risk_score: float = Field(ge=0.0, le=1.0)
    critical_elements: list[str] = Field(default_factory=list)
    toxic_or_restricted_elements: list[str] = Field(default_factory=list)


class InterfaceReport(BaseModel):
    """Complete coupled assessment of a solid-state battery interface pair."""

    electrode_name: str
    electrode_formula: str
    sse_name: str
    sse_formula: str
    working_ion: str
    thermodynamics: ThermodynamicResult
    passivation: PassivationResult
    mechanics: MechanicalResult
    sse_window: ElectrochemicalWindowResult | None = None
    sse_transport: TransportResult | None = None
    regime: InterphaseRegime
    compatibility_score: float = Field(ge=0.0, le=100.0)
    needs_coating: bool
    summary: str
    warnings: list[str] = Field(default_factory=list)
    temperature_k: float = 300.0


class VoltageSweepPoint(BaseModel):
    """Single voltage point along a grand-potential interface sweep."""

    voltage_v: float
    reaction_energy_mev_per_atom: float
    metallic_volume_fraction: float
    regime: InterphaseRegime
    compatibility_score: float
    gas_products: list[str] = Field(default_factory=list)
    reaction_equation: str


class VoltageSweepResult(BaseModel):
    """Grand-potential voltage sweep of an Electrode | SSE interface."""

    electrode_name: str
    electrode_formula: str
    sse_name: str
    sse_formula: str
    working_ion: str
    vmin_v: float
    vmax_v: float
    miec_onset_v: float | None = None
    gas_evolution_onset_v: float | None = None
    safe_upper_voltage_v: float | None = None
    points: list[VoltageSweepPoint]


class AirStabilityResult(BaseModel):
    """Moisture (H2O), CO2 carbonate, and dry-air (O2) chemical stability assessment."""

    material_name: str
    material_formula: str
    h2o_reaction_energy_mev: float
    h2o_reaction_equation: str
    h2o_products: list[str] = Field(default_factory=list)
    co2_reaction_energy_mev: float
    co2_reaction_equation: str
    co2_products: list[str] = Field(default_factory=list)
    o2_reaction_energy_mev: float
    o2_reaction_equation: str
    h2s_gas_risk: bool = False
    hcl_gas_risk: bool = False
    carbonate_passivation_risk: bool = False
    dry_room_grade: str = Field(
        description="ambient_stable | dry_room_required | inert_glovebox_only | toxic_h2s_hazard"
    )
    summary: str


class CoatingRecommendation(BaseModel):
    """Evaluated protective buffer/coating layer bridging an electrode and SSE."""

    coating_name: str
    coating_formula: str
    electrode_interface: InterfaceReport
    sse_interface: InterfaceReport
    coating_band_gap_ev: float
    coating_migration_barrier_ev: float | None = None
    supply_chain: SupplyChainMetrics
    worst_reaction_energy_mev: float
    max_metallic_vol_frac: float
    max_abs_volume_change_pct: float
    viability_score: float = Field(ge=0.0, le=100.0)
    pareto_optimal: bool = False
    rationale: str


class BenchmarkCase(BaseModel):
    """Single experimentally validated solid-state interface benchmark entry."""

    case_id: str
    electrode: str
    sse: str
    working_ion: str = "Li"
    expected_outcome: str = Field(description="stable | passivating | unstable")
    citation: str
    notes: str = ""


class BenchmarkSummary(BaseModel):
    """Comparison of naive thermodynamics vs. coupled interphase classification."""

    total_cases: int
    naive_accuracy: float
    coupled_accuracy: float
    naive_macro_f1: float
    coupled_macro_f1: float
    naive_binary_working_accuracy: float
    coupled_binary_working_accuracy: float
    details: list[dict[str, Any]]
