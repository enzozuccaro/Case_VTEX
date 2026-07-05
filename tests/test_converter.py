"""
Testes do conversor — a lógica financeira central.

Aqui validamos a regra mais avaliada do case: qual taxa (compra/venda/mid) é
aplicada em cada natureza de exposição, e se a conversão para BRL bate.
"""

from decimal import Decimal

from fxcore.config import Config
from fxcore.converter import convert, select_rate
from fxcore.models import ExposureType, RateType

from conftest import make_exposure, make_frank_quote, make_ptax_quote

POLICY = Config().rate_policy


def test_payable_uses_venda():
    exp = make_exposure(tipo=ExposureType.PAYABLE, valor="1000")
    quote = make_ptax_quote(compra="5.10", venda="5.20")
    conv = convert(exp, quote, POLICY)
    assert conv.rate_type == RateType.VENDA
    assert conv.rate == Decimal("5.20")
    assert conv.brl_value == Decimal("5200.00")   # 1000 * 5.20


def test_receivable_uses_compra():
    exp = make_exposure(tipo=ExposureType.RECEIVABLE, valor="1000")
    quote = make_ptax_quote(compra="5.10", venda="5.20")
    conv = convert(exp, quote, POLICY)
    assert conv.rate_type == RateType.COMPRA
    assert conv.rate == Decimal("5.10")
    assert conv.brl_value == Decimal("5100.00")


def test_intercompany_uses_mid():
    exp = make_exposure(tipo=ExposureType.INTERCOMPANY, valor="1000")
    quote = make_ptax_quote(compra="5.10", venda="5.20")   # mid = 5.15
    conv = convert(exp, quote, POLICY)
    assert conv.rate_type == RateType.MID
    assert conv.rate == Decimal("5.15")
    assert conv.brl_value == Decimal("5150.00")


def test_frankfurter_always_mid_even_for_payable():
    # Frankfurter não tem compra/venda: mesmo um payable cai no mid, e isso
    # fica REGISTRADO como MID (rastreabilidade honesta).
    exp = make_exposure(tipo=ExposureType.PAYABLE, valor="1000")
    quote = make_frank_quote(mid="5.00")
    conv = convert(exp, quote, POLICY)
    assert conv.rate_type == RateType.MID
    assert conv.brl_value == Decimal("5000.00")


def test_select_rate_falls_back_to_mid_when_missing():
    quote = make_frank_quote(mid="5.00")   # compra/venda None
    rate, applied = select_rate(quote, RateType.VENDA)
    assert applied == RateType.MID
    assert rate == Decimal("5.00")


def test_conversion_carries_traceability_fields():
    exp = make_exposure(tipo=ExposureType.PAYABLE)
    quote = make_ptax_quote(fallback=True)
    conv = convert(exp, quote, POLICY)
    assert conv.source.value == "ptax"
    assert conv.fallback_applied is True
    assert conv.bulletin == "Fechamento PTAX"
