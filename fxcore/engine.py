"""
Motor de consolidação — orquestra todas as peças.

Este é o ÚNICO ponto de entrada que a apresentação (CLI hoje, GUI depois) precisa
conhecer:

    engine = ConsolidationEngine(ptax_provider, frankfurter_provider, config)
    report = engine.run(exposures, reference_date=None)

Nenhuma regra de negócio vive na UI. Tudo que a UI faz é chamar `run` e formatar
o `Report`. É isso que deixa a solução pronta para ganhar uma interface gráfica
sem reescrever nada do core.

Sobre `reference_date`:
  - None  -> cada exposição é valorada na data do seu VENCIMENTO (visão natural
             de "quanto vale cada compromisso na data em que ocorre").
  - uma data -> TODAS as exposições são valoradas naquela data única (reprocesso
             "marcar a carteira a uma data X", ex.: fechamento de mês).
"""

from __future__ import annotations

from datetime import date, datetime

from . import alerts, consolidation
from .config import Config
from .converter import convert
from .exceptions import CurrencyNotSupported, ProviderError, QuoteNotAvailable
from .models import Exposure, ExposureResult, Report, Source
from .money import to_money, to_pct


class ConsolidationEngine:
    """Recebe providers já configurados (com cache, se quiser) e produz o Report."""

    def __init__(self, ptax_provider, frankfurter_provider, config: Config | None = None):
        self.ptax = ptax_provider
        self.frankfurter = frankfurter_provider
        self.config = config or Config()

    def run(
        self,
        exposures: list[Exposure],
        reference_date: date | None = None,
    ) -> Report:
        """Processa todas as exposições e devolve o relatório consolidado."""
        results = [self._process_one(exp, reference_date) for exp in exposures]

        by_currency = consolidation.by_currency(results)
        by_type = consolidation.by_type(results)
        net = consolidation.net_position(by_type)
        top = consolidation.top_diffs(results, n=3)

        return Report(
            reference_date=reference_date,
            generated_at=datetime.now(),
            results=results,
            by_currency=by_currency,
            by_type=by_type,
            net_position=net,
            top_diffs=top,
            config_snapshot=self.config.snapshot(),
        )

    # ------------------------------------------------------------------ #
    def _process_one(self, exp: Exposure, reference_date: date | None) -> ExposureResult:
        """Converte uma exposição pelas duas fontes e calcula o desvio + alertas."""
        ref = reference_date or exp.vencimento
        result = ExposureResult(exposure=exp, reference_date=ref)

        # --- PTAX ---
        try:
            quote = self.ptax.get_quote(exp.moeda, ref)
            result.ptax = convert(exp, quote, self.config.rate_policy)
        except (CurrencyNotSupported, QuoteNotAvailable, ProviderError) as exc:
            result.errors.append(f"PTAX: {exc}")

        # --- Frankfurter ---
        try:
            quote = self.frankfurter.get_quote(exp.moeda, ref)
            result.frankfurter = convert(exp, quote, self.config.rate_policy)
        except (CurrencyNotSupported, QuoteNotAvailable, ProviderError) as exc:
            result.errors.append(f"Frankfurter: {exc}")

        # --- Comparação (só se as duas fontes responderam) ---
        if result.is_complete:
            diff = result.frankfurter.brl_value - result.ptax.brl_value
            result.diff_abs = to_money(diff)
            result.diff_pct = to_pct(diff, result.ptax.brl_value)
            result.alerts = alerts.evaluate(result, self.config)

        return result
