"""Testes das regras de alerta (limites configuráveis)."""

from decimal import Decimal

from fxcore.alerts import evaluate
from fxcore.config import Config
from fxcore.models import ExposureResult

from conftest import make_exposure


def _result_with_diff(diff_abs, diff_pct, complete=True):
    r = ExposureResult(exposure=make_exposure(), reference_date=make_exposure().vencimento)
    if complete:
        # Marca como completo dando as duas conversões fictícias.
        from conftest import make_ptax_quote, make_frank_quote
        from fxcore.converter import convert
        r.ptax = convert(make_exposure(), make_ptax_quote(), Config().rate_policy)
        r.frankfurter = convert(make_exposure(), make_frank_quote(), Config().rate_policy)
    r.diff_abs = Decimal(diff_abs)
    r.diff_pct = Decimal(diff_pct)
    return r


def test_alert_when_pct_above_threshold():
    r = _result_with_diff("100.00", "2.00")           # 2% > 1.5%
    msgs = evaluate(r, Config())
    assert any("percentual" in m for m in msgs)


def test_alert_when_abs_above_threshold():
    r = _result_with_diff("15000.00", "0.50")         # BRL 15k > 10k
    msgs = evaluate(r, Config())
    assert any("absoluto" in m for m in msgs)


def test_no_alert_when_below_both_thresholds():
    r = _result_with_diff("500.00", "0.30")
    assert evaluate(r, Config()) == []


def test_thresholds_are_configurable():
    r = _result_with_diff("500.00", "0.30")
    cfg = Config(alert_pct_threshold=Decimal("0.1"), alert_abs_threshold=Decimal("100"))
    msgs = evaluate(r, cfg)
    assert len(msgs) == 2                              # agora os dois disparam


def test_incomplete_result_has_no_alert():
    r = _result_with_diff("99999.00", "99.0", complete=False)
    assert evaluate(r, Config()) == []
