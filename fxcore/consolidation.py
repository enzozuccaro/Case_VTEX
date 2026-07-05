"""
Consolidação: transforma a lista de resultados por exposição nas visões
agregadas que a tesouraria usa para decidir.

Produz:
  - by_currency: totais por moeda (original, BRL-PTAX, BRL-Frankfurter, desvio).
  - by_type: total por natureza (payable / receivable / intercompany).
  - net_position: posição líquida de caixa = receivables - payables.
  - top_diffs: as 3 exposições com maior diferença financeira entre as fontes.

PREMISSA DE CONSOLIDAÇÃO (documentada): a PTAX é a fonte oficial/de referência.
Só entram nos totais as exposições que tiveram conversão PTAX. O total pela
Frankfurter soma apenas as exposições que também tiveram conversão Frankfurter;
por isso os dois totais podem cobrir conjuntos ligeiramente diferentes quando
uma moeda não é suportada pela Frankfurter — o que fica explícito nos erros.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from .models import (
    CurrencyTotal,
    ExposureResult,
    ExposureType,
    NetPosition,
    TopDiff,
    TypePosition,
)
from .money import to_money, to_pct

_ZERO = Decimal("0")


def by_currency(results: list[ExposureResult]) -> list[CurrencyTotal]:
    """Agrupa por moeda e soma valores original, PTAX e Frankfurter."""
    orig: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    ptax: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    frank: dict[str, Decimal] = defaultdict(lambda: _ZERO)

    for r in results:
        if r.ptax is None:
            continue  # sem fonte de referência, não entra na consolidação
        cur = r.exposure.moeda
        orig[cur] += r.exposure.valor
        ptax[cur] += r.ptax.brl_value
        if r.frankfurter is not None:
            frank[cur] += r.frankfurter.brl_value

    out: list[CurrencyTotal] = []
    for cur in sorted(ptax.keys()):
        p = to_money(ptax[cur])
        f = to_money(frank[cur])
        diff = to_money(f - p)
        out.append(
            CurrencyTotal(
                currency=cur,
                total_original=to_money(orig[cur]),
                total_brl_ptax=p,
                total_brl_frankfurter=f,
                diff_abs=diff,
                diff_pct=to_pct(diff, p),
            )
        )
    return out


def by_type(results: list[ExposureResult]) -> list[TypePosition]:
    """Soma por natureza da exposição."""
    ptax: dict[ExposureType, Decimal] = defaultdict(lambda: _ZERO)
    frank: dict[ExposureType, Decimal] = defaultdict(lambda: _ZERO)

    for r in results:
        if r.ptax is None:
            continue
        t = r.exposure.tipo
        ptax[t] += r.ptax.brl_value
        if r.frankfurter is not None:
            frank[t] += r.frankfurter.brl_value

    # Ordem fixa e previsível das naturezas.
    order = [ExposureType.PAYABLE, ExposureType.RECEIVABLE, ExposureType.INTERCOMPANY]
    out: list[TypePosition] = []
    for t in order:
        if t in ptax:
            out.append(
                TypePosition(
                    tipo=t,
                    total_brl_ptax=to_money(ptax[t]),
                    total_brl_frankfurter=to_money(frank[t]),
                )
            )
    return out


def net_position(type_positions: list[TypePosition]) -> NetPosition:
    """Posição líquida de caixa: receivables (entram) menos payables (saem).

    Intercompany é deixado de fora do líquido de mercado, pois é movimentação
    interna do grupo (reportado à parte em by_type).
    """
    ptax_net = _ZERO
    frank_net = _ZERO
    for tp in type_positions:
        if tp.tipo == ExposureType.RECEIVABLE:
            ptax_net += tp.total_brl_ptax
            frank_net += tp.total_brl_frankfurter
        elif tp.tipo == ExposureType.PAYABLE:
            ptax_net -= tp.total_brl_ptax
            frank_net -= tp.total_brl_frankfurter
    return NetPosition(
        net_brl_ptax=to_money(ptax_net),
        net_brl_frankfurter=to_money(frank_net),
    )


def top_diffs(results: list[ExposureResult], n: int = 3) -> list[TopDiff]:
    """As n exposições com maior diferença financeira ABSOLUTA entre as fontes."""
    completas = [r for r in results if r.is_complete and r.diff_abs is not None]
    completas.sort(key=lambda r: abs(r.diff_abs), reverse=True)
    return [
        TopDiff(
            id=r.exposure.id,
            descricao=r.exposure.descricao,
            moeda=r.exposure.moeda,
            diff_abs=r.diff_abs,
            diff_pct=r.diff_pct,
        )
        for r in completas[:n]
    ]
