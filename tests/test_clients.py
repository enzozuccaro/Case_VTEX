"""
Testes dos clientes REAIS (PtaxClient / FrankfurterClient) usando FakeTransport.

Não há rede: alimentamos respostas fixas que imitam exatamente o que as APIs
devolvem (verificado com chamadas reais), inclusive os casos difíceis:
  - PTAX: formato de data americano, boletins múltiplos, fim de semana + fallback.
  - Frankfurter: moeda não suportada, fallback embutido de fim de semana.
"""

from datetime import date
from decimal import Decimal

import pytest

from fxcore.clients import FrankfurterClient, PtaxClient
from fxcore.exceptions import CurrencyNotSupported, QuoteNotAvailable

from conftest import FakeTransport


# --------------------------------------------------------------------------- #
# PTAX
# --------------------------------------------------------------------------- #
def test_ptax_dollar_uses_american_date_and_parses():
    captured = {}

    def handler(url):
        captured["url"] = url
        return {"value": [{"cotacaoCompra": 5.1238, "cotacaoVenda": 5.1244,
                           "dataHoraCotacao": "2026-06-05 13:03:38"}]}

    client = PtaxClient(FakeTransport(handler))
    q = client.get_quote("USD", date(2026, 6, 5))

    assert "06-05-2026" in captured["url"]           # data em MM-DD-YYYY
    assert "CotacaoDolarDia" in captured["url"]
    assert q.compra == Decimal("5.123800")
    assert q.venda == Decimal("5.124400")
    assert q.mid == Decimal("5.124100")              # (compra+venda)/2
    assert q.fallback_applied is False


def test_ptax_moeda_picks_fechamento_bulletin():
    # A resposta traz vários boletins; deve escolher o "Fechamento PTAX".
    def handler(url):
        assert "CotacaoMoedaDia" in url
        assert "EUR" in url
        return {"value": [
            {"cotacaoCompra": 5.9497, "cotacaoVenda": 5.9509, "tipoBoletim": "Abertura"},
            {"cotacaoCompra": 5.9742, "cotacaoVenda": 5.9754, "tipoBoletim": "Intermediário"},
            {"cotacaoCompra": 5.9665, "cotacaoVenda": 5.9682, "tipoBoletim": "Fechamento PTAX"},
        ]}

    client = PtaxClient(FakeTransport(handler))
    q = client.get_quote("EUR", date(2026, 6, 8))
    assert q.compra == Decimal("5.966500")           # o de fechamento
    assert q.venda == Decimal("5.968200")
    assert q.bulletin == "Fechamento PTAX"


def test_ptax_weekend_falls_back_to_previous_business_day():
    # 2026-06-06 é sábado (vazio); 2026-06-05 (sexta) tem cotação.
    def handler(url):
        if "06-06-2026" in url:
            return {"value": []}                     # sábado: vazio
        return {"value": [{"cotacaoCompra": 5.12, "cotacaoVenda": 5.13}]}

    client = PtaxClient(FakeTransport(handler), max_fallback_days=7)
    q = client.get_quote("USD", date(2026, 6, 6))
    assert q.requested_date == date(2026, 6, 6)
    assert q.effective_date == date(2026, 6, 5)      # retrocedeu 1 dia
    assert q.fallback_applied is True


def test_ptax_raises_when_no_quote_within_window():
    client = PtaxClient(FakeTransport(lambda url: {"value": []}), max_fallback_days=3)
    with pytest.raises(QuoteNotAvailable):
        client.get_quote("USD", date(2026, 6, 6))


# --------------------------------------------------------------------------- #
# Frankfurter
# --------------------------------------------------------------------------- #
def _frank_handler(rates_date="2026-06-05", brl=5.0599, supported=("USD", "EUR", "GBP", "CAD", "BRL")):
    def handler(url):
        if url.endswith("/currencies"):
            return {c: c for c in supported}
        return {"amount": 1.0, "base": "USD", "date": rates_date, "rates": {"BRL": brl}}
    return handler


def test_frankfurter_parses_mid_only():
    client = FrankfurterClient(FakeTransport(_frank_handler()))
    q = client.get_quote("USD", date(2026, 6, 5))
    assert q.mid == Decimal("5.059900")
    assert q.compra is None and q.venda is None      # mid-market: sem bid/ask
    assert q.fallback_applied is False


def test_frankfurter_weekend_uses_effective_date_from_payload():
    # Pede sábado (06-06); a API responde com date=06-05 -> fallback rastreável.
    client = FrankfurterClient(FakeTransport(_frank_handler(rates_date="2026-06-05")))
    q = client.get_quote("EUR", date(2026, 6, 6))
    assert q.effective_date == date(2026, 6, 5)
    assert q.fallback_applied is True


def test_frankfurter_unsupported_currency_raises():
    # ARS não está na lista do BCE.
    client = FrankfurterClient(FakeTransport(_frank_handler()))
    with pytest.raises(CurrencyNotSupported):
        client.get_quote("ARS", date(2026, 6, 5))


def test_frankfurter_brl_to_brl_rejected():
    client = FrankfurterClient(FakeTransport(_frank_handler()))
    with pytest.raises(CurrencyNotSupported):
        client.get_quote("BRL", date(2026, 6, 5))
