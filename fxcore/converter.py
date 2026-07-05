"""
Conversão de exposições para BRL — o CORAÇÃO FINANCEIRO da solução.

Toda a lógica de "qual taxa usar" está concentrada aqui, de propósito: é a parte
mais sensível e a que a banca vai querer ver explicada. Manter isolada facilita
auditar e testar.

Regra (ver Config.rate_policy):
  - payable      -> VENDA  (conservador na saída de caixa)
  - receivable   -> COMPRA (não superestima a entrada)
  - intercompany -> MID    (transferência interna, sem spread)

A Frankfurter é mid-market: só tem uma taxa. Então, qualquer que seja a política,
a conversão pela Frankfurter usa o mid. Registramos isso explicitamente para que
a comparação PTAX x Frankfurter deixe claro que parte da diferença é o próprio
spread de compra/venda que a Frankfurter não possui.
"""

from __future__ import annotations

from .exceptions import QuoteNotAvailable
from .models import Conversion, Exposure, Quote, RateType, Source
from .money import to_money


def select_rate(quote: Quote, rate_type: RateType):
    """Escolhe o valor de taxa dentro de uma cotação, conforme o tipo pedido.

    Se a fonte não tiver compra/venda (caso da Frankfurter), cai para o mid —
    é a única taxa disponível e a decisão fica documentada no resultado.
    """
    if rate_type == RateType.COMPRA and quote.compra is not None:
        return quote.compra, RateType.COMPRA
    if rate_type == RateType.VENDA and quote.venda is not None:
        return quote.venda, RateType.VENDA
    # MID, ou fonte sem compra/venda:
    return quote.mid, RateType.MID


def convert(exposure: Exposure, quote: Quote, rate_policy: dict) -> Conversion:
    """Converte uma exposição em BRL usando UMA cotação e a política de taxa.

    O tipo de taxa "desejado" vem da política (por natureza). O tipo realmente
    aplicado pode virar MID se a fonte não oferecer compra/venda — e é esse que
    fica registrado, para a rastreabilidade não mentir.
    """
    desired = rate_policy[exposure.tipo]
    rate, applied = select_rate(quote, desired)
    if rate is None:
        raise QuoteNotAvailable(
            f"Cotação sem taxa utilizável para {exposure.moeda} em {quote.effective_date}"
        )

    brl = to_money(exposure.valor * rate)
    return Conversion(
        source=quote.source,
        rate_type=applied,
        rate=rate,
        brl_value=brl,
        requested_date=quote.requested_date,
        effective_date=quote.effective_date,
        fallback_applied=quote.fallback_applied,
        bulletin=quote.bulletin,
    )
