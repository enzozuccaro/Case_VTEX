"""
Peças reutilizáveis pelos testes.

Os testes NÃO tocam a rede. Em vez disso usamos:
  - FakeTransport: recebe uma função que, dada uma URL, devolve um JSON fixo.
    Assim testamos os clientes REAIS (PtaxClient/FrankfurterClient) com respostas
    controladas — inclusive fim de semana, boletins múltiplos e moeda ausente.
  - FakeProvider: um provider já no nível de Quote, para testar o motor sem
    depender do parsing dos clientes.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from fxcore.exceptions import QuoteNotAvailable
from fxcore.models import Exposure, ExposureType, Quote, Source


# --------------------------------------------------------------------------- #
# Fakes
# --------------------------------------------------------------------------- #
class FakeTransport:
    """Transporte HTTP falso: delega a resposta a uma função handler(url)->dict."""

    def __init__(self, handler):
        self.handler = handler
        self.calls: list[str] = []

    def get_json(self, url: str) -> dict:
        self.calls.append(url)
        return self.handler(url)


class FakeProvider:
    """Provider de cotações falso, indexado por (moeda, data_solicitada)."""

    def __init__(self, quotes: dict | None = None, error: Exception | None = None):
        self.quotes = quotes or {}
        self.error = error

    def get_quote(self, currency: str, requested_date: date) -> Quote:
        if self.error is not None:
            raise self.error
        key = (currency.upper(), requested_date)
        if key in self.quotes:
            return self.quotes[key]
        raise QuoteNotAvailable(f"sem cotação para {currency} em {requested_date}")


# --------------------------------------------------------------------------- #
# Fábricas de objetos de teste
# --------------------------------------------------------------------------- #
def make_ptax_quote(currency="USD", d=date(2026, 6, 5), compra="5.10", venda="5.20",
                    effective=None, fallback=False) -> Quote:
    compra_d = Decimal(compra)
    venda_d = Decimal(venda)
    return Quote(
        source=Source.PTAX,
        currency=currency,
        requested_date=d,
        effective_date=effective or d,
        mid=(compra_d + venda_d) / 2,
        compra=compra_d,
        venda=venda_d,
        fallback_applied=fallback,
        bulletin="Fechamento PTAX",
    )


def make_frank_quote(currency="USD", d=date(2026, 6, 5), mid="5.00",
                     effective=None, fallback=False) -> Quote:
    return Quote(
        source=Source.FRANKFURTER,
        currency=currency,
        requested_date=d,
        effective_date=effective or d,
        mid=Decimal(mid),
        compra=None,
        venda=None,
        fallback_applied=fallback,
        bulletin="ECB reference (16h CET)",
    )


def make_exposure(id=1, tipo=ExposureType.PAYABLE, moeda="USD", valor="1000",
                  vencimento=date(2026, 6, 5), descricao="teste") -> Exposure:
    return Exposure(
        id=id, tipo=tipo, moeda=moeda, valor=Decimal(valor),
        vencimento=vencimento, descricao=descricao,
    )


@pytest.fixture
def ptax_quote():
    return make_ptax_quote()


@pytest.fixture
def frank_quote():
    return make_frank_quote()
