"""interphase: Coupled chemo-mechanical & electronic passivation screening for solid-state batteries."""

from interphase.benchmark import EXPERIMENTAL_BENCHMARK_CASES, run_experimental_benchmark
from interphase.cache import PhaseStore
from interphase.data.mp_opendata import download_mp_opendata_hull
from interphase.engine.coating import CoatingRecommender
from interphase.engine.environment import evaluate_air_stability
from interphase.engine.mlip import (
    calibrate_mlip_formation_energy,
    evaluate_cif_candidate,
    fit_elemental_reference_energies,
)
from interphase.engine.screener import InterphaseScreener
from interphase.models import (
    AirStabilityResult,
    BenchmarkSummary,
    CoatingRecommendation,
    InterfaceReport,
    InterphaseRegime,
    MaterialRole,
    PhaseEntry,
    VoltageSweepResult,
)
from interphase.report import generate_html_report
from interphase.webapp import generate_webapp_html

__version__ = "0.2.0"

__all__ = [
    "EXPERIMENTAL_BENCHMARK_CASES",
    "AirStabilityResult",
    "BenchmarkSummary",
    "CoatingRecommendation",
    "CoatingRecommender",
    "InterfaceReport",
    "InterphaseRegime",
    "InterphaseScreener",
    "MaterialRole",
    "PhaseEntry",
    "PhaseStore",
    "VoltageSweepResult",
    "calibrate_mlip_formation_energy",
    "download_mp_opendata_hull",
    "evaluate_air_stability",
    "evaluate_cif_candidate",
    "fit_elemental_reference_energies",
    "generate_html_report",
    "generate_webapp_html",
    "run_experimental_benchmark",
]
