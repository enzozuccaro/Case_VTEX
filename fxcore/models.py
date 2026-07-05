"""
Modelos de dados (o "vocabulário" do domínio).

Usamos `dataclasses` porque geram classes limpas e legíveis sem boilerplate.
Vários modelos são `frozen=True` (imutáveis): uma vez que uma cotação foi
buscada e uma conversão foi calculada, ela não deve mudar — isso protege a
rastreabilidade e a idempotência.

Todos os valores monetários e taxas são `Decimal` (ver money.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


# ---------------------------------------------------------------------------
# Enumerações — herdam de `str` para serializarem direto em JSON como texto.
# ---------------------------------------------------------------------------
class ExposureType(str, Enum):
    """Natureza da exposição cambial.

    - PAYABLE (passiva): a empresa VAI PAGAR moeda estrangeira. Risco: a moeda
      subir frente ao BRL (paga mais reais).
    - RECEIVABLE (ativa): a empresa VAI RECEBER moeda estrangeira. Risco: a
      moeda cair frente ao BRL (recebe menos reais).
    - INTERCOMPANY: transferência interna entre entidades do grupo.
    """
    PAYABLE = "payable"
    RECEIVABLE = "receivable"
    INTERCOMPANY = "intercompany"


class RateType(str, Enum):
    """Tipo de taxa aplicada na conversão.

    - COMPRA: taxa em que o banco COMPRA a moeda de você (menor). Usada em
      receivables — coerente com a entrada de caixa.
    - VENDA: taxa em que o banco VENDE a moeda para você (maior). Usada em
      payables — conservadora do ponto de vista da saída de caixa.
    - MID: ponto médio (compra+venda)/2. Usada em intercompany (transferência
      interna, sem spread de mercado) e é a única disponível na Frankfurter.
    """
    COMPRA = "compra"
    VENDA = "venda"
    MID = "mid"


class Source(str, Enum):
    """Fonte da cotação."""
    PTAX = "ptax"
    FRANKFURTER = "frankfurter"


# ---------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Exposure:
    """Uma exposição cambial: um compromisso financeiro futuro em moeda estrangeira."""
    id: int
    tipo: ExposureType
    moeda: str                 # código ISO da moeda estrangeira (USD, EUR, ...)
    valor: Decimal             # valor NA MOEDA ESTRANGEIRA (não em BRL)
    vencimento: date
    descricao: str


# ---------------------------------------------------------------------------
# Dados de câmbio
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Quote:
    """Uma cotação já normalizada de UMA fonte, para UMA moeda e data.

    Este é o "contrato de dados único" que normaliza PTAX e Frankfurter num só
    formato (requisito de normalização entre as duas fontes). Todas as taxas
    estão em BRL por 1 unidade da moeda estrangeira.

    - compra / venda: existem na PTAX; são None na Frankfurter (mid-market).
    - mid: sempre presente. Na PTAX = (compra+venda)/2; na Frankfurter = a taxa.
    - requested_date: a data que pedimos.
    - effective_date: a data realmente usada (pode diferir por fallback).
    - fallback_applied: True se effective_date != requested_date.
    - bulletin: identificação do boletim de origem (ex.: "Fechamento PTAX").
    """
    source: Source
    currency: str
    requested_date: date
    effective_date: date
    mid: Decimal
    fallback_applied: bool
    compra: Decimal | None = None
    venda: Decimal | None = None
    bulletin: str | None = None


@dataclass(frozen=True)
class Conversion:
    """Resultado de converter UMA exposição em BRL usando UMA fonte.

    Guarda tudo que a auditoria precisa: fonte, tipo de taxa, a taxa em si, a
    data efetiva, se houve fallback e o valor final em BRL.
    """
    source: Source
    rate_type: RateType
    rate: Decimal
    brl_value: Decimal
    requested_date: date
    effective_date: date
    fallback_applied: bool
    bulletin: str | None = None


# ---------------------------------------------------------------------------
# Resultado consolidado
# ---------------------------------------------------------------------------
@dataclass
class ExposureResult:
    """Uma exposição com suas duas conversões (PTAX e Frankfurter) e a comparação."""
    exposure: Exposure
    reference_date: date               # data efetivamente usada para valorar (por linha)
    ptax: Conversion | None = None
    frankfurter: Conversion | None = None
    diff_abs: Decimal | None = None    # frank_brl - ptax_brl (com sinal)
    diff_pct: Decimal | None = None    # diff_abs / ptax_brl * 100 (com sinal)
    alerts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        """True quando as DUAS fontes produziram conversão (dá para comparar)."""
        return self.ptax is not None and self.frankfurter is not None


@dataclass(frozen=True)
class CurrencyTotal:
    """Consolidação por moeda."""
    currency: str
    total_original: Decimal            # soma dos valores na moeda estrangeira
    total_brl_ptax: Decimal
    total_brl_frankfurter: Decimal
    diff_abs: Decimal
    diff_pct: Decimal


@dataclass(frozen=True)
class TypePosition:
    """Posição consolidada por natureza (payable / receivable / intercompany)."""
    tipo: ExposureType
    total_brl_ptax: Decimal
    total_brl_frankfurter: Decimal


@dataclass(frozen=True)
class NetPosition:
    """Posição líquida de caixa: receivables (entram) menos payables (saem).

    Intercompany é reportado à parte, pois é movimentação interna e não
    representa exposição líquida ao mercado da mesma forma.
    """
    net_brl_ptax: Decimal
    net_brl_frankfurter: Decimal


@dataclass(frozen=True)
class TopDiff:
    """Item do ranking das maiores diferenças financeiras entre as fontes."""
    id: int
    descricao: str
    moeda: str
    diff_abs: Decimal
    diff_pct: Decimal


@dataclass
class Report:
    """O objeto de saída do motor. É TUDO que a apresentação (CLI/GUI) consome."""
    reference_date: date | None        # None = cada exposição valorada no seu vencimento
    generated_at: datetime
    results: list[ExposureResult]
    by_currency: list[CurrencyTotal]
    by_type: list[TypePosition]
    net_position: NetPosition
    top_diffs: list[TopDiff]
    config_snapshot: dict              # limites e políticas usados (rastreabilidade)

    @property
    def all_alerts(self) -> list[tuple[int, str]]:
        """Lista achatada de (id_da_exposição, mensagem_de_alerta)."""
        out: list[tuple[int, str]] = []
        for r in self.results:
            for msg in r.alerts:
                out.append((r.exposure.id, msg))
        return out
