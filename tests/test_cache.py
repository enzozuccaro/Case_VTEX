"""
Testes do cache e do modo live.

Cobrimos:
  - round-trip de serialização (Quote -> JSON -> Quote) preservando Decimal.
  - CachingProvider servindo do cache sem chamar o provider interno.
  - modo live ignorando o cache na leitura, mas ainda gravando.
"""

from datetime import date
from decimal import Decimal

from fxcore.cache import CachingProvider, QuoteCache
from fxcore.models import Source

from conftest import FakeProvider, make_ptax_quote


class CountingProvider(FakeProvider):
    """FakeProvider que conta quantas vezes foi realmente chamado."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.hits = 0

    def get_quote(self, currency, requested_date):
        self.hits += 1
        return super().get_quote(currency, requested_date)


def test_cache_roundtrip_preserves_decimal(tmp_path):
    path = tmp_path / "cache.json"
    cache = QuoteCache(path)
    q = make_ptax_quote(compra="5.123456", venda="5.234567")
    cache.put(q)
    cache.save()

    reloaded = QuoteCache(path).get(Source.PTAX, "USD", date(2026, 6, 5))
    assert reloaded is not None
    assert reloaded.compra == Decimal("5.123456")
    assert reloaded.venda == Decimal("5.234567")
    assert reloaded.effective_date == date(2026, 6, 5)


def test_caching_provider_serves_from_cache():
    q = make_ptax_quote()
    inner = CountingProvider(quotes={("USD", date(2026, 6, 5)): q})
    cache = QuoteCache()
    provider = CachingProvider(inner, cache, Source.PTAX, live=False)

    provider.get_quote("USD", date(2026, 6, 5))   # 1ª: chama o inner e grava
    provider.get_quote("USD", date(2026, 6, 5))   # 2ª: vem do cache
    assert inner.hits == 1                          # inner chamado só uma vez


def test_live_mode_bypasses_cache_read_but_still_writes():
    q = make_ptax_quote()
    inner = CountingProvider(quotes={("USD", date(2026, 6, 5)): q})
    cache = QuoteCache()
    provider = CachingProvider(inner, cache, Source.PTAX, live=True)

    provider.get_quote("USD", date(2026, 6, 5))
    provider.get_quote("USD", date(2026, 6, 5))
    assert inner.hits == 2                          # live sempre busca fresco
    # mesmo em live, o cache foi populado:
    assert cache.get(Source.PTAX, "USD", date(2026, 6, 5)) is not None
