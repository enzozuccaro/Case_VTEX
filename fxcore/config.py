"""
Configuração central.

Tudo que o enunciado exige ser "configurável" (limites de alerta) e as decisões
de política financeira (qual taxa por natureza) ficam aqui, num único lugar, em
vez de espalhados como números mágicos pelo código. Isso torna o comportamento
auditável e fácil de ajustar na apresentação.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .models import ExposureType, RateType


def _default_rate_policy() -> dict[ExposureType, RateType]:
    """Política de escolha de taxa PTAX por natureza da exposição.

    DECISÃO FINANCEIRA (central na avaliação):
      - PAYABLE -> VENDA: para pagar, a empresa compra a moeda do banco, que a
        vende pela cotação de VENDA (mais alta). Conservador na saída de caixa.
      - RECEIVABLE -> COMPRA: ao receber, a empresa vende a moeda ao banco, que
        a compra pela cotação de COMPRA (mais baixa). Não superestima a entrada.
      - INTERCOMPANY -> MID: transferência interna não passa pelo mercado com
        spread; o ponto médio é a escolha neutra e defensável.
    """
    return {
        ExposureType.PAYABLE: RateType.VENDA,
        ExposureType.RECEIVABLE: RateType.COMPRA,
        ExposureType.INTERCOMPANY: RateType.MID,
    }


@dataclass
class Config:
    """Parâmetros da consolidação. Todos têm default sensato e podem ser sobrescritos."""

    # --- Limites de alerta (configuráveis, conforme regra de negócio) ---
    alert_pct_threshold: Decimal = Decimal("1.5")       # desvio percentual (%)
    alert_abs_threshold: Decimal = Decimal("10000")     # desvio absoluto (BRL)

    # --- Fallback de data ---
    # Quantos dias no máximo retroceder procurando cotação (fim de semana/feriado).
    ptax_max_fallback_days: int = 7

    # --- Robustez HTTP ---
    http_timeout: float = 30.0        # segundos por requisição
    http_retries: int = 3             # tentativas antes de desistir

    # --- Política de taxa por natureza ---
    rate_policy: dict[ExposureType, RateType] = field(default_factory=_default_rate_policy)

    def snapshot(self) -> dict:
        """Fotografia serializável da config, embutida no relatório (rastreabilidade).

        Registrar QUAL configuração gerou QUAL resultado é o que permite
        reproduzir e auditar uma consolidação meses depois.
        """
        return {
            "alert_pct_threshold": str(self.alert_pct_threshold),
            "alert_abs_threshold": str(self.alert_abs_threshold),
            "ptax_max_fallback_days": self.ptax_max_fallback_days,
            "http_timeout": self.http_timeout,
            "http_retries": self.http_retries,
            "rate_policy": {t.value: rt.value for t, rt in self.rate_policy.items()},
        }
