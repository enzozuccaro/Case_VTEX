"""
fxcore — Motor de Consolidação Cambial para Tesouraria (VTEX).

Este pacote contém TODO o núcleo (core) da solução, sem nenhuma dependência
de interface. A ideia é que qualquer camada de apresentação (CLI de terminal
hoje, interface gráfica depois) apenas chame `ConsolidationEngine.run(...)` e
receba um objeto `Report` estruturado — nunca lógica de negócio espalhada na UI.

Fluxo em alto nível:
    exposições (arquivo) -> clients (PTAX / Frankfurter) -> converter ->
    consolidation + alerts -> Report -> reporting (texto / JSON / GUI)
"""

from .models import (
    Exposure,
    ExposureType,
    RateType,
    Source,
    Quote,
    Conversion,
    ExposureResult,
    Report,
)
from .config import Config
from .engine import ConsolidationEngine
from .loader import load_exposures

__all__ = [
    "Exposure",
    "ExposureType",
    "RateType",
    "Source",
    "Quote",
    "Conversion",
    "ExposureResult",
    "Report",
    "Config",
    "ConsolidationEngine",
    "load_exposures",
]

__version__ = "1.0.0"
