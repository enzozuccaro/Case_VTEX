"""
Testes do motor ponta a ponta, com providers falsos.

Cobrem o comportamento que a banca vai querer ver:
  - conversão pelas duas fontes + cálculo de desvio + alerta;
  - tratamento de moeda não suportada (uma fonte falha, a outra segue);
  - reprocessamento por data fixa;
  - IDEMPOTÊNCIA: rodar duas vezes o mesmo conjunto/data dá o mesmo resultado.
"""

from datetime import date
from decimal import Decimal

from fxcore.config import Config
from fxcore.engine import ConsolidationEngine
from fxcore.exceptions import CurrencyNotSupported
from fxcore.models import ExposureType
from fxcore.reporting import report_to_dict

from conftest import FakeProvider, make_exposure, make_frank_quote, make_ptax_quote


def _engine(ptax_quotes, frank_quotes, frank_error=None, config=None):
    ptax = FakeProvider(quotes=ptax_quotes)
    frank = FakeProvider(quotes=frank_quotes, error=frank_error)
    return ConsolidationEngine(ptax, frank, config or Config())


def test_end_to_end_payable_conversion_and_diff():
    d = date(2026, 6, 5)
    exp = make_exposure(id=1, tipo=ExposureType.PAYABLE, moeda="USD", valor="125000", vencimento=d)
    engine = _engine(
        ptax_quotes={("USD", d): make_ptax_quote("USD", d, compra="5.1238", venda="5.1244")},
        frank_quotes={("USD", d): make_frank_quote("USD", d, mid="5.0599")},
    )
    report = engine.run([exp])
    r = report.results[0]

    assert r.ptax.brl_value == Decimal("640550.00")        # 125000 * 5.1244
    assert r.frankfurter.brl_value == Decimal("632487.50") # 125000 * 5.0599
    assert r.diff_abs == Decimal("-8062.50")               # frank - ptax
    # desvio absoluto > 10.000? não; mas percentual ~ -1.26% < 1.5% -> sem alerta
    assert r.alerts == []


def test_alert_triggers_on_large_position():
    d = date(2026, 6, 15)
    exp = make_exposure(id=4, tipo=ExposureType.INTERCOMPANY, moeda="USD", valor="300000", vencimento=d)
    engine = _engine(
        ptax_quotes={("USD", d): make_ptax_quote("USD", d, compra="5.10", venda="5.20")},  # mid 5.15
        frank_quotes={("USD", d): make_frank_quote("USD", d, mid="5.00")},
    )
    report = engine.run([exp])
    r = report.results[0]
    # diff = 300000*(5.00-5.15) = -45000 -> acima de BRL 10.000 -> alerta
    assert r.diff_abs == Decimal("-45000.00")
    assert any("absoluto" in m for m in r.alerts)


def test_unsupported_currency_records_error_but_keeps_ptax():
    d = date(2026, 6, 18)
    exp = make_exposure(id=7, tipo=ExposureType.RECEIVABLE, moeda="ARS", valor="5000000", vencimento=d)
    engine = _engine(
        ptax_quotes={("ARS", d): make_ptax_quote("ARS", d, compra="0.0050", venda="0.0051")},
        frank_quotes={},
        frank_error=CurrencyNotSupported("ARS fora do BCE"),
    )
    report = engine.run([exp])
    r = report.results[0]
    assert r.ptax is not None                 # PTAX converteu
    assert r.frankfurter is None              # Frankfurter falhou
    assert r.is_complete is False
    assert any("Frankfurter" in e for e in r.errors)
    assert r.alerts == []                     # sem comparação, sem alerta


def test_reference_date_overrides_maturity():
    venc = date(2026, 6, 20)
    ref = date(2026, 6, 30)
    exp = make_exposure(id=5, moeda="USD", valor="1000", vencimento=venc)
    engine = _engine(
        ptax_quotes={("USD", ref): make_ptax_quote("USD", ref)},   # só existe na data de ref
        frank_quotes={("USD", ref): make_frank_quote("USD", ref)},
    )
    report = engine.run([exp], reference_date=ref)
    r = report.results[0]
    assert r.reference_date == ref
    assert r.ptax.requested_date == ref


def test_idempotency_same_inputs_same_output():
    d = date(2026, 6, 5)
    exps = [
        make_exposure(id=1, tipo=ExposureType.PAYABLE, moeda="USD", valor="125000", vencimento=d),
        make_exposure(id=2, tipo=ExposureType.RECEIVABLE, moeda="USD", valor="98000", vencimento=d),
    ]
    engine = _engine(
        ptax_quotes={("USD", d): make_ptax_quote("USD", d)},
        frank_quotes={("USD", d): make_frank_quote("USD", d)},
    )
    r1 = report_to_dict(engine.run(exps))
    r2 = report_to_dict(engine.run(exps))
    # Ignoramos apenas o carimbo de tempo; o conteúdo financeiro deve ser idêntico.
    r1["metadata"].pop("generated_at")
    r2["metadata"].pop("generated_at")
    assert r1 == r2
