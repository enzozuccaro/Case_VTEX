"""
Camada de transporte HTTP.

Por que existir uma camada separada em vez de chamar `requests.get` direto nos
clientes?
  1. Centraliza timeout, tentativas (retry) e tratamento de erro num só lugar.
  2. Desacopla os clientes da biblioteca `requests`. Nos testes, injetamos um
     transporte falso (`FakeTransport`) que devolve dicionários fixos, sem
     nenhuma chamada de rede. Isso torna os testes rápidos e determinísticos.

Um "Transport" é qualquer objeto com um método `get_json(url) -> dict`.
"""

from __future__ import annotations

from typing import Protocol

from ..exceptions import ProviderError


class Transport(Protocol):
    """Interface mínima que os clientes esperam de um transporte HTTP."""

    def get_json(self, url: str) -> dict:
        ...


class HttpTransport:
    """Transporte real, baseado em `requests`, com timeout e retry."""

    def __init__(self, timeout: float = 30.0, retries: int = 3):
        self.timeout = timeout
        self.retries = max(1, retries)
        # Importação adiada: só exige `requests` quem realmente for à rede.
        # Os testes usam FakeTransport e não precisam da lib instalada.
        import requests
        self._session = requests.Session()
        self._requests = requests

    def get_json(self, url: str) -> dict:
        """Faz GET e devolve o JSON como dict. Erros viram ProviderError.

        Tenta novamente em falhas transitórias (timeout, erro de conexão,
        HTTP 5xx). Um HTTP 4xx normalmente indica requisição inválida e não é
        repetido.
        """
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                resp = self._session.get(url, timeout=self.timeout)
            except self._requests.RequestException as exc:
                # Erro de rede/timeout: vale a pena tentar de novo.
                last_error = exc
                continue

            if 500 <= resp.status_code < 600:
                last_error = ProviderError(f"HTTP {resp.status_code} em {url}")
                continue  # erro do servidor: tenta de novo

            if resp.status_code != 200:
                # 4xx: erro do cliente, não adianta repetir.
                raise ProviderError(f"HTTP {resp.status_code} em {url}")

            try:
                return resp.json()
            except ValueError as exc:
                raise ProviderError(f"Resposta não-JSON de {url}: {exc}") from exc

        raise ProviderError(
            f"Falha ao acessar {url} após {self.retries} tentativa(s): {last_error}"
        )
