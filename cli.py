"""
Interface de linha de comando (a "casca" fina sobre o core).

Esta camada só faz três coisas:
  1. Ler argumentos (arquivo de entrada, data de reprocesso, limites, modo live).
  2. Montar os providers (com cache) e chamar o motor.
  3. Imprimir o relatório e salvar o JSON.

Nenhuma regra financeira aqui — tudo mora em fxcore. Amanhã, a interface gráfica
vai fazer exatamente estes três passos, só que com botões em vez de argumentos.

Exemplos de uso (PowerShell):
    python cli.py
    python cli.py --date 2026-06-30
    python cli.py --live
    python cli.py --input data/exposures.json --alert-pct 1.0 --alert-abs 5000
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from fxcore import Config, ConsolidationEngine, load_exposures
from fxcore.cache import CachingProvider, QuoteCache
from fxcore.clients import FrankfurterClient, HttpTransport, PtaxClient
from fxcore.models import Source
from fxcore.reporting import render_text, save_report
# Caminhos resolvidos de forma robusta (funciona também dentro do .exe empacotado).
from runtime_paths import CACHE_FILE, DEFAULT_INPUT, OUTPUT_DIR


def build_engine(config: Config, live: bool) -> ConsolidationEngine:
    """Monta o motor com transporte HTTP real, clientes e cache."""
    transport = HttpTransport(timeout=config.http_timeout, retries=config.http_retries)
    cache = QuoteCache(CACHE_FILE)

    ptax = CachingProvider(
        PtaxClient(transport, max_fallback_days=config.ptax_max_fallback_days),
        cache, Source.PTAX, live=live,
    )
    frank = CachingProvider(
        FrankfurterClient(transport),
        cache, Source.FRANKFURTER, live=live,
    )
    engine = ConsolidationEngine(ptax, frank, config)
    # Guardamos o cache no motor só para conseguir salvá-lo ao final.
    engine._cache = cache  # type: ignore[attr-defined]
    return engine


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Motor de Consolidação Cambial para Tesouraria (PTAX x Frankfurter)."
    )
    p.add_argument("--input", type=Path, default=DEFAULT_INPUT,
                   help="Arquivo de exposições (JSON ou CSV). Default: data/exposures.json")
    p.add_argument("--date", dest="reference_date", type=date.fromisoformat, default=None,
                   help="Data de VALORAÇÃO (YYYY-MM-DD): marca TODAS as exposições nesta "
                        "data. Sem isto, usa o último dia útil disponível (hoje).")
    p.add_argument("--live", action="store_true",
                   help="Ignora o cache na leitura e busca dados frescos nas APIs.")
    p.add_argument("--alert-pct", type=Decimal, default=None,
                   help="Limite de alerta de desvio percentual (default 1.5).")
    p.add_argument("--alert-abs", type=Decimal, default=None,
                   help="Limite de alerta de desvio absoluto em BRL (default 10000).")
    p.add_argument("--output-dir", type=Path, default=OUTPUT_DIR,
                   help="Pasta onde salvar o JSON de consolidação.")
    return p.parse_args(argv)


def main(argv=None) -> int:
    # O terminal do Windows costuma usar cp1252 e embaralha acentos ao imprimir
    # UTF-8. Forçamos UTF-8 na saída para o relatório sair legível.
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    args = parse_args(argv)

    config = Config()
    if args.alert_pct is not None:
        config.alert_pct_threshold = args.alert_pct
    if args.alert_abs is not None:
        config.alert_abs_threshold = args.alert_abs

    exposures = load_exposures(args.input)
    engine = build_engine(config, live=args.live)

    # Data de VALORAÇÃO: se o usuário não informar, usa "hoje" (date.today()).
    # As exposições são marcadas nesta data; se cair em fim de semana/feriado, o
    # fallback dos clientes usa o último dia útil disponível.
    reference_date = args.reference_date or date.today()
    report = engine.run(exposures, reference_date=reference_date)

    # Persiste o cache atualizado (para a próxima execução ser offline/rápida).
    engine._cache.save()  # type: ignore[attr-defined]

    # Nome do arquivo determinístico por data de valoração (idempotência).
    out_path = args.output_dir / f"consolidation_{reference_date.isoformat()}.json"
    save_report(report, out_path)

    print(render_text(report))
    print(f"\nJSON de consolidação salvo em: {out_path}")
    print(f"Cache de cotações em:          {CACHE_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
