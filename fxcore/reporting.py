"""
Camada de apresentação/serialização.

IMPORTANTE: aqui NÃO há regra de negócio. Só transformamos o `Report` em:
  - um dicionário/JSON limpo e auditável (`report_to_dict` / `save_report`), e
  - texto para o terminal (`render_text`).

A futura interface gráfica vai consumir exatamente o mesmo `report_to_dict`,
sem precisar de nada novo no core. É essa separação que mantém o projeto pronto
para a GUI.

O JSON é escrito com `sort_keys=True` e sem o timestamp dentro do bloco de
resultados financeiros, de modo que reprocessar a mesma data + mesmas exposições
gera o MESMO conteúdo financeiro (idempotência). O `generated_at` fica isolado
em `metadata`, como carimbo de execução.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .models import Conversion, Report


# --------------------------------------------------------------------------- #
# Serialização (Report -> dict/JSON)
# --------------------------------------------------------------------------- #
def _num(value: Decimal | None):
    """Decimal -> float para o JSON. Os valores já vêm quantizados, então o
    float é apenas para leitura; a precisão do cálculo já aconteceu em Decimal."""
    return None if value is None else float(value)


def _conversion_dict(c: Conversion | None) -> dict | None:
    if c is None:
        return None
    return {
        "source": c.source.value,
        "rate_type": c.rate_type.value,
        "rate": _num(c.rate),
        "brl_value": _num(c.brl_value),
        "requested_date": c.requested_date.isoformat(),
        "effective_date": c.effective_date.isoformat(),
        "fallback_applied": c.fallback_applied,
        "bulletin": c.bulletin,
    }


def report_to_dict(report: Report) -> dict:
    """Converte o Report num dicionário JSON-serializável e auditável."""
    mode = "data-fixa" if report.reference_date else "por-vencimento"

    exposures = []
    for r in report.results:
        e = r.exposure
        exposures.append({
            "id": e.id,
            "tipo": e.tipo.value,
            "moeda": e.moeda,
            "valor_original": _num(e.valor),
            "vencimento": e.vencimento.isoformat(),
            "descricao": e.descricao,
            "data_referencia": r.reference_date.isoformat(),
            "ptax": _conversion_dict(r.ptax),
            "frankfurter": _conversion_dict(r.frankfurter),
            "diff_abs": _num(r.diff_abs),
            "diff_pct": _num(r.diff_pct),
            "alerts": list(r.alerts),
            "errors": list(r.errors),
        })

    return {
        "metadata": {
            "reference_date": report.reference_date.isoformat() if report.reference_date else None,
            "mode": mode,
            "generated_at": report.generated_at.isoformat(timespec="seconds"),
            "config": report.config_snapshot,
        },
        "exposures": exposures,
        "by_currency": [{
            "currency": c.currency,
            "total_original": _num(c.total_original),
            "total_brl_ptax": _num(c.total_brl_ptax),
            "total_brl_frankfurter": _num(c.total_brl_frankfurter),
            "diff_abs": _num(c.diff_abs),
            "diff_pct": _num(c.diff_pct),
        } for c in report.by_currency],
        "by_type": [{
            "tipo": t.tipo.value,
            "total_brl_ptax": _num(t.total_brl_ptax),
            "total_brl_frankfurter": _num(t.total_brl_frankfurter),
        } for t in report.by_type],
        "net_position": {
            "net_brl_ptax": _num(report.net_position.net_brl_ptax),
            "net_brl_frankfurter": _num(report.net_position.net_brl_frankfurter),
        },
        "top_diffs": [{
            "id": d.id,
            "descricao": d.descricao,
            "moeda": d.moeda,
            "diff_abs": _num(d.diff_abs),
            "diff_pct": _num(d.diff_pct),
        } for d in report.top_diffs],
        "alerts": [{"id": i, "message": m} for i, m in report.all_alerts],
    }


def save_report(report: Report, path: Path | str) -> Path:
    """Persiste o relatório em JSON e devolve o caminho gravado."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report_to_dict(report), fh, indent=2, ensure_ascii=False, sort_keys=True)
    return path


# --------------------------------------------------------------------------- #
# Renderização em texto (terminal)
# --------------------------------------------------------------------------- #
def _brl(value: Decimal | None) -> str:
    """Formata um Decimal como BRL legível: 1234567.8 -> 'R$ 1.234.567,80'."""
    if value is None:
        return "—"
    s = f"{value:,.2f}"                      # 1,234,567.80  (padrão en)
    s = s.replace(",", "_").replace(".", ",").replace("_", ".")  # -> 1.234.567,80
    return f"R$ {s}"


def render_text(report: Report) -> str:
    """Monta um relatório de texto puro (sem dependências externas)."""
    lines: list[str] = []
    add = lines.append

    mode = (f"valoração em {report.reference_date}" if report.reference_date
            else "cada exposição no seu vencimento")
    add("=" * 78)
    add("  CONSOLIDAÇÃO CAMBIAL — PTAX (BCB) x Frankfurter (BCE)")
    add(f"  Modo de valoração: {mode}")
    add(f"  Gerado em: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    add("=" * 78)

    # --- Exposições ---
    add("\nEXPOSIÇÕES")
    add("-" * 78)
    for r in report.results:
        e = r.exposure
        add(f"[{e.id}] {e.tipo.value:<12} {e.moeda} {e.valor:,.2f}  ({e.descricao})")
        if r.ptax:
            add(f"     PTAX        taxa {r.ptax.rate_type.value:<6} {r.ptax.rate}  "
                f"-> {_brl(r.ptax.brl_value)}  "
                f"[data efetiva {r.ptax.effective_date}"
                f"{' (fallback)' if r.ptax.fallback_applied else ''}]")
        if r.frankfurter:
            add(f"     Frankfurter taxa {r.frankfurter.rate_type.value:<6} {r.frankfurter.rate}  "
                f"-> {_brl(r.frankfurter.brl_value)}  "
                f"[data efetiva {r.frankfurter.effective_date}"
                f"{' (fallback)' if r.frankfurter.fallback_applied else ''}]")
        if r.is_complete:
            add(f"     Desvio: {_brl(r.diff_abs)}  ({r.diff_pct:+.2f}%)")
        for err in r.errors:
            add(f"     ! {err}")
        for al in r.alerts:
            add(f"     ⚠ ALERTA: {al}")
        add("")

    # --- Consolidação por moeda ---
    add("CONSOLIDAÇÃO POR MOEDA")
    add("-" * 78)
    add(f"{'Moeda':<6}{'Original':>16}{'BRL PTAX':>18}{'BRL Frankf.':>18}{'Desvio %':>10}")
    for c in report.by_currency:
        add(f"{c.currency:<6}{c.total_original:>16,.2f}"
            f"{float(c.total_brl_ptax):>18,.2f}{float(c.total_brl_frankfurter):>18,.2f}"
            f"{float(c.diff_pct):>9.2f}%")

    # --- Posição por natureza ---
    add("\nPOSIÇÃO POR NATUREZA")
    add("-" * 78)
    for t in report.by_type:
        add(f"{t.tipo.value:<14} PTAX {_brl(t.total_brl_ptax):>22}   "
            f"Frankfurter {_brl(t.total_brl_frankfurter):>22}")
    add(f"\nPosição líquida (receivables - payables):")
    add(f"   PTAX {_brl(report.net_position.net_brl_ptax)}   |   "
        f"Frankfurter {_brl(report.net_position.net_brl_frankfurter)}")

    # --- Top 3 diferenças ---
    add("\nTOP 3 MAIORES DIFERENÇAS ENTRE AS FONTES")
    add("-" * 78)
    for i, d in enumerate(report.top_diffs, 1):
        add(f"{i}. [{d.id}] {d.descricao} ({d.moeda}): "
            f"{_brl(d.diff_abs)}  ({d.diff_pct:+.2f}%)")

    # --- Alertas ---
    all_alerts = report.all_alerts
    add("\nALERTAS")
    add("-" * 78)
    if not all_alerts:
        add("Nenhum alerta acima dos limites configurados.")
    else:
        for i, msg in all_alerts:
            add(f"[exposição {i}] {msg}")

    add("=" * 78)
    return "\n".join(lines)
