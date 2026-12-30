"""interphase: Coupled chemo-mechanical & electronic passivation screening for solid-state batteries."""

from interphase.benchmark import EXPERIMENTAL_BENCHMARK_CASES, run_experimental_benchmark
from interphase.cache import PhaseStore
from interphase.engine.coating import CoatingRecommender
from interphase.engine.mlip import (
    calibrate_mlip_formation_energy,
    evaluate_cif_candidate,
    fit_elemental_reference_energies,
)
from interphase.engine.screener import InterphaseScreener
from interphase.models import (
    BenchmarkSummary,
    CoatingRecommendation,
    InterfaceReport,
    InterphaseRegime,
    MaterialRole,
    PhaseEntry,
)
from interphase.report import generate_html_report

__version__ = "0.1.0"

__all__ = [
    "EXPERIMENTAL_BENCHMARK_CASES",
    "BenchmarkSummary",
    "CoatingRecommendation",
    "CoatingRecommender",
    "InterfaceReport",
    "InterphaseRegime",
    "InterphaseScreener",
    "MaterialRole",
    "PhaseEntry",
    "PhaseStore",
    "calibrate_mlip_formation_energy",
    "evaluate_cif_candidate",
    "fit_elemental_reference_energies",
    "generate_html_report",
    "run_experimental_benchmark",
]
