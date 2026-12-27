"""CapIV-Toolkit — Arg Energy Lab.

Módulos principales:
- ingest: ingesta y cruce Cap. IV (Producción) + Adjunto IV (Fracturas) con DuckDB.
- type_curves: curvas tipo P10/P50/P90 (absolutas, /1.000 m de rama, /etapa) y acumulada 180d.
- arps: ajuste de declinación de Arps (Exponencial, Hiperbólica, Hiperbólica Modificada) y EUR.
- plots: gráficos oscuros 1600×900 px para visualización técnica.
"""

from .arps import (
    ArpsFitResult,
    ArpsSensitivityResult,
    arps_exponential,
    arps_hyperbolic,
    arps_modified_hyperbolic,
    fit_arps_sensitivity,
    fit_arps_type_curve,
)
from .ingest import IngestConfig, load_and_join_capiv
from .type_curves import compute_area_ranking_180d, compute_type_curves, compute_well_180d

__all__ = [
    "ArpsFitResult",
    "ArpsSensitivityResult",
    "IngestConfig",
    "arps_exponential",
    "arps_hyperbolic",
    "arps_modified_hyperbolic",
    "compute_area_ranking_180d",
    "compute_type_curves",
    "compute_well_180d",
    "fit_arps_sensitivity",
    "fit_arps_type_curve",
    "load_and_join_capiv",
]
__version__ = "0.1.0"
