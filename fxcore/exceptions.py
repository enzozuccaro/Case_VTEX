"""
Exceções do domínio.

Ter exceções próprias (em vez de deixar vazar erros genéricos de `requests`)
permite ao motor decidir o que fazer em cada caso e permite ao relatório
registrar POR QUE uma exposição não pôde ser convertida — parte da
rastreabilidade exigida no case.
"""

from __future__ import annotations


class FxCoreError(Exception):
    """Erro base do pacote. Qualquer erro tratável herda deste."""


class ProviderError(FxCoreError):
    """Falha de comunicação com uma API (timeout, HTTP != 200, JSON inválido)."""


class QuoteNotAvailable(FxCoreError):
    """Não há cotação para a moeda/data mesmo após aplicar o fallback de datas."""


class CurrencyNotSupported(FxCoreError):
    """A moeda não é suportada por aquela fonte (ex.: moeda fora do conjunto do BCE)."""
