"""Testes das agregações: por moeda, por natureza, posição líquida e top 3."""

from datetime import date
from decimal import Decimal

from fxcore.config import Config
from fxcore.consolidation import by_currency, by_type, net_position, top_diffs
from fxcore.converter import convert
from fxcore.models import ExposureResult, ExposureType

from conftest import make_exposure, make_frank_quote, make_ptax_quote

POLICY = Config().rate_policy


def _result(id, tipo, moeda, valor, ptax_c="5.10", ptax_v="5.20", frank="5.00"):
    """Monta um ExposureResult já convertido pelas duas fontes."""
    exp = make_exposure(id=id, tipo=tipo, moeda=moeda, valor=valor)
    r = ExposureResult(exposure=exp, reference_date=exp.vencimento)
    r.ptax = convert(exp, make_ptax_quote(currency=moeda, compra=ptax_c, venda=ptax_v), POLICY)
    r.frankfurter = convert(exp, make_frank_quote(currency=moeda, mid=frank), POLICY)
    from fxcore.money import to_money, to_pct
    r.diff_abs = to_money(r.frankfurter.brl_value - r.ptax.brl_value)
    r.diff_pct = to_pct(r.diff_abs, r.ptax.brl_value)
    return r


def test_by_currency_sums_per_currency():
    results = [
        _result(1, ExposureType.PAYABLE, "USD", "1000"),     # ptax venda 5.20 -> 5200
        _result(2, ExposureType.PAYABLE, "USD", "2000"),     # -> 10400
        _result(3, ExposureType.RECEIVABLE, "EUR", "1000"),  # ptax compra 5.10 -> 5100
    ]
    totals = {c.currency: c for c in by_currency(results)}
    assert totals["USD"].total_brl_ptax == Decimal("15600.00")
    assert totals["EUR"].total_brl_ptax == Decimal("5100.00")
    assert totals["USD"].total_original == Decimal("3000.00")


def test_by_type_sums_per_nature():
    results = [
        _result(1, ExposureType.PAYABLE, "USD", "1000"),      # 5200
        _result(2, ExposureType.RECEIVABLE, "USD", "1000"),   # 5100 (compra)
        _result(3, ExposureType.INTERCOMPANY, "USD", "1000"), # 5150 (mid)
    ]
    by = {t.tipo: t for t in by_type(results)}
    assert by[ExposureType.PAYABLE].total_brl_ptax == Decimal("5200.00")
    assert by[ExposureType.RECEIVABLE].total_brl_ptax == Decimal("5100.00")
    assert by[ExposureType.INTERCOMPANY].total_brl_ptax == Decimal("5150.00")


def test_net_position_is_receivable_minus_payable():
    results = [
        _result(1, ExposureType.PAYABLE, "USD", "1000"),      # 5200 sai
        _result(2, ExposureType.RECEIVABLE, "USD", "2000"),   # 10200 entra (compra 5.10)
        _result(3, ExposureType.INTERCOMPANY, "USD", "1000"), # fora do líquido
    ]
    net = net_position(by_type(results))
    # 10200 - 5200 = 5000 (intercompany não entra)
    assert net.net_brl_ptax == Decimal("5000.00")


def test_top_diffs_ranks_by_absolute_difference():
    results = [
        _result(1, ExposureType.PAYABLE, "USD", "1000", frank="5.00"),   # diff pequeno
        _result(2, ExposureType.PAYABLE, "USD", "100000", frank="4.00"), # diff enorme
        _result(3, ExposureType.PAYABLE, "USD", "5000", frank="5.00"),
    ]
    top = top_diffs(results, n=2)
    assert len(top) == 2
    assert top[0].id == 2                          # maior diferença absoluta primeiro
    assert abs(top[0].diff_abs) >= abs(top[1].diff_abs)


def test_consolidation_ignores_results_without_ptax():
    # Uma exposição sem PTAX (só erro) não entra nos totais.
    exp = make_exposure(id=9, moeda="ARS", valor="1000")
    incomplete = ExposureResult(exposure=exp, reference_date=exp.vencimento)
    incomplete.errors.append("PTAX: indisponível")
    results = [_result(1, ExposureType.PAYABLE, "USD", "1000"), incomplete]
    currencies = [c.currency for c in by_currency(results)]
    assert "ARS" not in currencies
    assert "USD" in currencies
