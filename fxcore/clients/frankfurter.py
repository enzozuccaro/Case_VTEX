"""
Cliente da API Frankfurter.

Características confirmadas com chamadas reais:
  - Datas em formato ISO 'YYYY-MM-DD'.
  - Devolve UMA taxa mid-market (referência do BCE), sem compra/venda.
  - Fallback JÁ EMBUTIDO e rastreável: ao pedir um fim de semana/feriado, a API
    devolve o último dia útil disponível e informa a data efetiva no campo
    `date` da resposta. Nós apenas lemos esse campo e marcamos fallback_applied.
  - Suporta um conjunto de moedas do BCE (USD, EUR, GBP, CAD, BRL, ...). Se a
    moeda pedida não estiver nesse conjunto, levantamos CurrencyNotSupported.

Convertemos sempre 1 unidade da moeda estrangeira -> BRL (base=<moeda>&symbols=BRL).
"""

from __future__ import annotations

from datetime import date

from ..exceptions import CurrencyNotSupported, ProviderError, QuoteNotAvailable
from ..models import Quote, Source
from ..money import to_rate
from .transport import Transport

_BASE = "https://api.frankfurter.app"


class FrankfurterClient:
    """Busca a taxa de referência do BCE convertida para BRL."""

    def __init__(self, transport: Transport):
        self.transport = transport
        self._supported: set[str] | None = None  # cache das moedas suportadas

    def get_quote(self, currency: str, requested_date: date) -> Quote:
        currency = currency.upper()

        # BRL -> BRL não faz sentido pedir à API (e ela recusaria base==symbol).
        if currency == "BRL":
            raise CurrencyNotSupported("Frankfurter: conversão BRL->BRL não se aplica")

        if not self._is_supported(currency):
            raise CurrencyNotSupported(
                f"Frankfurter não suporta a moeda {currency} (fora do conjunto do BCE)"
            )

        data_str = requested_date.strftime("%Y-%m-%d")  # ISO
        url = f"{_BASE}/{data_str}?base={currency}&symbols=BRL"
        payload = self.transport.get_json(url)

        rates = payload.get("rates") or {}
        if "BRL" not in rates:
            raise QuoteNotAvailable(
                f"Frankfurter sem taxa BRL para {currency} em {data_str}"
            )

        mid = to_rate(rates["BRL"])
        # A API devolve a data efetivamente usada; se difere da pedida, houve fallback.
        effective_str = payload.get("date", data_str)
        effective_date = date.fromisoformat(effective_str)

        return Quote(
            source=Source.FRANKFURTER,
            currency=currency,
            requested_date=requested_date,
            effective_date=effective_date,
            mid=mid,
            compra=None,     # Frankfurter é mid-market: não há compra/venda
            venda=None,
            fallback_applied=(effective_date != requested_date),
            bulletin="ECB reference (16h CET)",
        )

    # ------------------------------------------------------------------ #
    def _is_supported(self, currency: str) -> bool:
        """Consulta (uma vez) a lista de moedas suportadas pela Frankfurter."""
        if self._supported is None:
            try:
                data = self.transport.get_json(f"{_BASE}/currencies")
                self._supported = {k.upper() for k in data.keys()}
            except ProviderError:
                # Se a lista falhar, não bloqueia: assume suportada e deixa a
                # chamada principal decidir (falha vira erro rastreável adiante).
                self._supported = set()
                return True
        return currency in self._supported
