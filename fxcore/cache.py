"""
Cache local de cotações.

Objetivos (todos exigidos no case):
  - Permitir uma demo OFFLINE e rápida (não bater na API toda vez).
  - Ter um MODO LIVE demonstrável (`live=True`) que ignora o cache na leitura e
    sempre busca dados frescos — mas ainda grava o resultado no cache.
  - Contribuir para a IDEMPOTÊNCIA: reprocessar a mesma moeda/data devolve a
    mesma cotação, logo o mesmo resultado.

A chave do cache é (fonte, moeda, data_solicitada). Guardamos a Quote já
resolvida (inclusive a data efetiva e se houve fallback).

`CachingProvider` "embrulha" qualquer cliente (PTAX ou Frankfurter) e expõe o
mesmo método `get_quote`, de forma transparente para o motor.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .models import Quote, Source


class QuoteCache:
    """Armazém simples de cotações, persistido em um arquivo JSON."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else None
        self._data: dict[str, dict] = {}
        if self.path and self.path.exists():
            self._load()

    @staticmethod
    def _key(source: Source, currency: str, requested_date: date) -> str:
        return f"{source.value}:{currency.upper()}:{requested_date.isoformat()}"

    def get(self, source: Source, currency: str, requested_date: date) -> Quote | None:
        raw = self._data.get(self._key(source, currency, requested_date))
        return _quote_from_dict(raw) if raw else None

    def put(self, quote: Quote) -> None:
        key = self._key(quote.source, quote.currency, quote.requested_date)
        self._data[key] = _quote_to_dict(quote)

    def save(self) -> None:
        """Grava o cache em disco (chaves ordenadas -> arquivo determinístico)."""
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2, ensure_ascii=False, sort_keys=True)

    def _load(self) -> None:
        with self.path.open("r", encoding="utf-8") as fh:
            self._data = json.load(fh)


class CachingProvider:
    """Decorador que adiciona cache a um provider (PTAX/Frankfurter).

    Expõe o mesmo `get_quote(currency, requested_date)`, então o motor não sabe
    (nem precisa saber) se está falando com o cache ou com a API.
    """

    def __init__(self, inner, cache: QuoteCache, source: Source, live: bool = False):
        self.inner = inner
        self.cache = cache
        self.source = source
        self.live = live

    def get_quote(self, currency: str, requested_date: date) -> Quote:
        if not self.live:
            cached = self.cache.get(self.source, currency, requested_date)
            if cached is not None:
                return cached
        quote = self.inner.get_quote(currency, requested_date)
        self.cache.put(quote)
        return quote


# --------------------------------------------------------------------------- #
# Serialização de Quote <-> dict (para o JSON do cache)
# --------------------------------------------------------------------------- #
def _quote_to_dict(q: Quote) -> dict:
    return {
        "source": q.source.value,
        "currency": q.currency,
        "requested_date": q.requested_date.isoformat(),
        "effective_date": q.effective_date.isoformat(),
        "mid": str(q.mid),
        "compra": str(q.compra) if q.compra is not None else None,
        "venda": str(q.venda) if q.venda is not None else None,
        "fallback_applied": q.fallback_applied,
        "bulletin": q.bulletin,
    }


def _quote_from_dict(d: dict) -> Quote:
    from decimal import Decimal
    return Quote(
        source=Source(d["source"]),
        currency=d["currency"],
        requested_date=date.fromisoformat(d["requested_date"]),
        effective_date=date.fromisoformat(d["effective_date"]),
        mid=Decimal(d["mid"]),
        compra=Decimal(d["compra"]) if d["compra"] is not None else None,
        venda=Decimal(d["venda"]) if d["venda"] is not None else None,
        fallback_applied=d["fallback_applied"],
        bulletin=d.get("bulletin"),
    )
