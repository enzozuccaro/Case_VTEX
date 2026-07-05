"""
Cliente da API PTAX (Banco Central do Brasil, via OData/Olinda).

Características da PTAX confirmadas com chamadas reais à API:
  - A data no parâmetro vai no formato AMERICANO 'MM-DD-YYYY' (não ISO!).
  - `CotacaoDolarDia` devolve UM registro (o boletim de fechamento do dólar),
    com cotacaoCompra e cotacaoVenda.
  - `CotacaoMoedaDia` (para EUR, GBP, CAD, ...) devolve VÁRIOS boletins no dia
    (Abertura, Intermediário, Fechamento PTAX). Usamos o de "Fechamento PTAX",
    que é a cotação oficial de referência.
  - Em fim de semana/feriado a API devolve lista vazia -> aplicamos fallback:
    retrocedemos dia a dia até achar cotação (limite configurável).

Todas as cotações já vêm em BRL por 1 unidade da moeda estrangeira, que é
exatamente o que precisamos — não é necessário cruzar paridades manualmente.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..exceptions import QuoteNotAvailable
from ..models import Quote, Source
from ..money import to_rate, dec
from .transport import Transport

_BASE = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata"
_FECHAMENTO = "Fechamento PTAX"


class PtaxClient:
    """Busca cotações oficiais do BCB, com fallback de data rastreável."""

    def __init__(self, transport: Transport, max_fallback_days: int = 7):
        self.transport = transport
        self.max_fallback_days = max_fallback_days

    def get_quote(self, currency: str, requested_date: date) -> Quote:
        """Retorna a cotação PTAX para a moeda na data (ou no dia útil anterior).

        Levanta QuoteNotAvailable se não achar cotação dentro da janela de
        fallback — o que também cobre, na prática, moedas sem cotação no BCB.
        """
        currency = currency.upper()
        # Tenta a data pedida e, se vazio, vai retrocedendo (D-1, D-2, ...).
        for back in range(self.max_fallback_days + 1):
            day = requested_date - timedelta(days=back)
            record = self._fetch_day(currency, day)
            if record is not None:
                compra = to_rate(record["cotacaoCompra"])
                venda = to_rate(record["cotacaoVenda"])
                mid = to_rate((dec(compra) + dec(venda)) / 2)
                return Quote(
                    source=Source.PTAX,
                    currency=currency,
                    requested_date=requested_date,
                    effective_date=day,
                    mid=mid,
                    compra=compra,
                    venda=venda,
                    fallback_applied=(day != requested_date),
                    bulletin=record.get("_bulletin", _FECHAMENTO),
                )

        raise QuoteNotAvailable(
            f"PTAX sem cotação para {currency} entre "
            f"{requested_date - timedelta(days=self.max_fallback_days)} e {requested_date}"
        )

    # ------------------------------------------------------------------ #
    # Internos
    # ------------------------------------------------------------------ #
    def _fetch_day(self, currency: str, day: date) -> dict | None:
        """Busca o boletim relevante de um dia específico. None se não houver."""
        data_str = day.strftime("%m-%d-%Y")  # formato americano exigido pela API
        if currency == "USD":
            url = (
                f"{_BASE}/CotacaoDolarDia(dataCotacao=@dataCotacao)"
                f"?@dataCotacao='{data_str}'&$format=json"
            )
            values = self.transport.get_json(url).get("value", [])
            if not values:
                return None
            # O dólar devolve um único registro (fechamento).
            rec = dict(values[-1])
            rec["_bulletin"] = rec.get("tipoBoletim") or _FECHAMENTO
            return rec

        # Demais moedas: filtra o boletim de Fechamento PTAX entre os vários do dia.
        url = (
            f"{_BASE}/CotacaoMoedaDia(moeda=@moeda,dataCotacao=@dataCotacao)"
            f"?@moeda='{currency}'&@dataCotacao='{data_str}'&$format=json"
        )
        values = self.transport.get_json(url).get("value", [])
        if not values:
            return None

        fechamento = [v for v in values if v.get("tipoBoletim") == _FECHAMENTO]
        chosen = fechamento[-1] if fechamento else values[-1]
        rec = dict(chosen)
        rec["_bulletin"] = rec.get("tipoBoletim") or _FECHAMENTO
        return rec
