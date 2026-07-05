"""
Regras de alerta.

Regra de negócio: uma posição gera alerta quando o desvio entre as duas fontes
ultrapassa QUALQUER um dos limites (configuráveis):
  - desvio percentual > 1,5%   (default), OU
  - desvio absoluto   > BRL 10.000 (default)

Só faz sentido avaliar alerta quando a exposição tem as DUAS conversões (dá para
comparar). Se faltou uma fonte, isso é registrado como erro, não como alerta.
"""

from __future__ import annotations

from decimal import Decimal

from .config import Config
from .models import ExposureResult


def evaluate(result: ExposureResult, config: Config) -> list[str]:
    """Retorna as mensagens de alerta para uma exposição (lista vazia se nenhuma)."""
    if not result.is_complete or result.diff_abs is None or result.diff_pct is None:
        return []

    messages: list[str] = []
    abs_dev = abs(result.diff_abs)
    pct_dev = abs(result.diff_pct)

    if pct_dev > config.alert_pct_threshold:
        messages.append(
            f"Desvio percentual de {pct_dev:.2f}% entre PTAX e Frankfurter "
            f"(limite {config.alert_pct_threshold}%)"
        )
    if abs_dev > config.alert_abs_threshold:
        messages.append(
            f"Desvio absoluto de BRL {abs_dev:,.2f} entre PTAX e Frankfurter "
            f"(limite BRL {config.alert_abs_threshold:,.2f})"
        )
    return messages
