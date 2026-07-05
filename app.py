"""
Interface gráfica (dashboard) — Streamlit, aplicação de DUAS PÁGINAS.

  Página 1 — Exposições:  editor em tela cheia (adicionar/editar/remover linhas,
                          salvar no arquivo, recarregar).
  Página 2 — Dashboard:   consolidação, KPIs, gráficos, top 3 e alertas.

O estado (as exposições editadas + parâmetros) é compartilhado entre as páginas
via st.session_state. Nenhuma regra de negócio vive aqui — tudo chama o mesmo
`ConsolidationEngine` do core (fxcore).

TEMA: usamos o mecanismo NATIVO do Streamlit (menu de configurações, canto
superior direito → Settings → Appearance). É o único jeito confiável de trocar
o tema (inclusive as tabelas) sem bug de atraso. O tema inicial vem de
.streamlit/config.toml (escuro VTEX).

Rodar:  venv/Scripts/python.exe -m streamlit run app.py   (ou "Abrir Dashboard.bat")
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from cli import build_engine
from fxcore import load_exposures
from fxcore.config import Config
from fxcore.models import Exposure, ExposureType
from fxcore.money import dec
from fxcore.reporting import report_to_dict
from runtime_paths import BASE, DEFAULT_INPUT, OUTPUT_DIR

VTEX_PINK = "#F71963"                       # Rebel Pink (cor oficial da marca)
LOGO_PATH = BASE / "assets" / "vtex_logo.svg"
_ICON = str(LOGO_PATH) if LOGO_PATH.exists() else None

# Modo de execução: True quando aberto pela janela nativa (desktop.py), False no
# navegador (`streamlit run`). Definido por desktop.py via variável de ambiente.
# Usado para exibir a exportação certa: salvar em disco (embedded, download não
# funciona) vs. download do navegador.
EMBEDDED = os.environ.get("FX_EMBEDDED") == "1"

st.set_page_config(page_title="VTEX Tesouraria — Consolidação Cambial",
                   page_icon=_ICON, layout="wide")

TIPOS = ["payable", "receivable", "intercompany"]

# Paletas de tema (Rebel Pink em ambas).
THEMES = {
    "escuro": {"base": "dark", "primaryColor": VTEX_PINK,
               "backgroundColor": "#12181F", "secondaryBackgroundColor": "#1C2530",
               "textColor": "#F4F5F8"},
    "claro": {"base": "light", "primaryColor": VTEX_PINK,
              "backgroundColor": "#FFFFFF", "secondaryBackgroundColor": "#F4F5F8",
              "textColor": "#141B22"},
}


def apply_theme(name: str) -> None:
    """Aplica as cores do tema via config interno do Streamlit."""
    for key, value in THEMES.get(name, THEMES["escuro"]).items():
        try:
            st._config.set_option(f"theme.{key}", value)
        except Exception:  # noqa: BLE001
            pass


def current_theme() -> str:
    """Tema atual, lido do query param da URL (sobrevive ao reload da página)."""
    value = st.query_params.get("theme", "escuro")
    return value if value in THEMES else "escuro"


def switch_theme(new_theme: str) -> None:
    """Troca o tema forçando um RELOAD real do navegador.

    Por quê reload e não st.rerun(): o Streamlit só envia o tema ao frontend ao
    abrir uma NOVA SESSÃO (reload de página), nunca num rerun comum. Então:
      1) gravamos o tema no query param (persiste na URL através do reload);
      2) aplicamos no config do processo (a nova sessão lê daqui);
      3) recarregamos a página via JS.
    Durante o reload a interface inteira fica travada — o usuário não consegue
    alternar de novo até concluir. É o comportamento de "trava" desejado.
    """
    st.query_params["theme"] = new_theme
    apply_theme(new_theme)
    components.html(
        "<script>window.parent.document.location.reload()</script>",
        height=0, width=0,
    )
    st.stop()


# --------------------------------------------------------------------------- #
# Estilo (cara de app; tipografia da marca; sem emojis)
# --------------------------------------------------------------------------- #
def inject_css() -> None:
    st.markdown(
        f"""
        <style>
          @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
          html, body, .stApp, [class*="css"], button, input, textarea, select {{
              font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, Arial, sans-serif !important;
          }}

          /* Esconde o botão de Deploy, rodapé/decoração e os ícones de âncora
             (o "link" que aparece ao passar o mouse nos títulos — inútil aqui). */
          [data-testid="stAppDeployButton"], footer, [data-testid="stDecoration"],
          [data-testid="stHeaderActionElements"], .stMarkdown a.anchor-link,
          h1 > a, h2 > a, h3 > a {{
              display: none !important;
          }}
          /* Garante o controle de reabrir a barra lateral sempre visível. */
          [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] {{
              display: flex !important; visibility: visible !important; opacity: 1 !important;
              z-index: 1000001 !important;
          }}
          [data-testid="stHeader"] {{ background: transparent !important; }}

          .block-container {{ padding-top: 2rem; padding-bottom: 3rem; max-width: 1400px; }}

          h1 {{ font-weight: 800 !important; letter-spacing: -.5px; }}
          h1::after {{
              content: ""; display: block; width: 64px; height: 5px;
              background: {VTEX_PINK}; border-radius: 3px; margin-top: 10px;
          }}
          h2, h3 {{ margin-top: .4rem; font-weight: 700 !important; }}

          /* KPIs — fundo translúcido neutro (visível no claro e no escuro),
             texto herda a cor do tema. */
          [data-testid="stMetric"] {{
              background: rgba(130,130,150,0.12);
              border: 1px solid rgba(247,25,99,0.30);
              border-radius: 14px; padding: 14px 16px;
              overflow: hidden;                     /* nada escapa do cartão */
          }}
          [data-testid="stMetricLabel"] {{
              opacity: .75; font-size: .8rem;
              white-space: normal !important;       /* rótulo pode quebrar linha */
          }}
          /* Valor RESPONSIVO: escala com a largura da janela (clamp) e QUEBRA
             em vez de ser cortado. Ao redimensionar a janela, reajusta sozinho. */
          [data-testid="stMetricValue"] {{
              font-weight: 700;
              font-size: clamp(0.95rem, 1.7vw, 1.7rem) !important;
              line-height: 1.15;
              white-space: normal !important;
              overflow-wrap: anywhere;
              overflow: visible !important;
              text-overflow: clip !important;
          }}
          [data-testid="stMetricValue"] > div {{
              white-space: normal !important;
              overflow: visible !important;
              text-overflow: clip !important;
          }}

          .stTabs [aria-selected="true"] {{ color: {VTEX_PINK} !important; }}

          /* ---- KPIs próprios (HTML), 100% responsivos ----
             Cada cartão é um "container"; a fonte escala com a LARGURA DO CARTÃO
             (unidade cqw), não com a janela inteira. Assim, ao encolher a janela,
             os cartões encolhem e a fonte encolhe junto, mantendo o número numa
             ÚNICA LINHA dentro do box (sem quebrar, sem cortar). */
          .kpi-row {{
              display: grid; grid-template-columns: repeat(4, 1fr);
              gap: 12px; margin: 4px 0 8px 0;
          }}
          .kpi {{
              background: rgba(130,130,150,0.12);
              border: 1px solid rgba(247,25,99,0.30);
              border-radius: 14px; padding: 12px 14px; min-width: 0;
              container-type: inline-size;          /* habilita unidades cqw */
              overflow: hidden;
          }}
          .kpi-label {{
              opacity:.75; margin-bottom:6px;
              font-size: clamp(0.75rem, 5cqw, 0.85rem);
              white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
          }}
          .kpi-value {{
              font-weight:700; line-height:1.15;
              /* piso confortável e escala com a largura do cartão */
              font-size: clamp(1.1rem, 10.5cqw, 1.9rem);
              white-space: nowrap;                      /* nunca quebra em 2 linhas */
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- #
# Conversões arquivo/DataFrame <-> exposições
# --------------------------------------------------------------------------- #
def load_exposures_df(path: str) -> pd.DataFrame:
    exps = load_exposures(path)
    rows = [{
        "id": e.id, "tipo": e.tipo.value, "moeda": e.moeda,
        "valor": float(e.valor), "vencimento": e.vencimento, "descricao": e.descricao,
    } for e in exps]
    return pd.DataFrame(rows, columns=["id", "tipo", "moeda", "valor", "vencimento", "descricao"])


def _to_date(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if hasattr(v, "date"):
        return v.date()
    return date.fromisoformat(str(v))


def dataframe_to_exposures(df: pd.DataFrame) -> tuple[list[Exposure], list[str]]:
    exps: list[Exposure] = []
    problems: list[str] = []
    seen_ids: set[int] = set()          # para detectar IDs duplicados
    for i, row in df.reset_index(drop=True).iterrows():
        linha = i + 1
        try:
            moeda = str(row.get("moeda") or "").strip().upper()
            valor = row.get("valor")
            venc = _to_date(row.get("vencimento"))
            tipo_raw = str(row.get("tipo") or "").strip().lower()
            if not moeda or pd.isna(valor) or venc is None or not tipo_raw:
                problems.append(f"Linha {linha}: incompleta")
                continue
            tipo = ExposureType(tipo_raw)
            rid = int(row["id"]) if not pd.isna(row.get("id")) else linha
            # ID duplicado: mantém o PRIMEIRO, descarta os demais (com aviso).
            if rid in seen_ids:
                problems.append(f"ID {rid} duplicado (linha {linha}) — mantido o "
                                f"primeiro; este foi descartado.")
                continue
            seen_ids.add(rid)
            exps.append(Exposure(id=rid, tipo=tipo, moeda=moeda, valor=dec(str(valor)),
                                 vencimento=venc, descricao=str(row.get("descricao") or "")))
        except (ValueError, TypeError) as exc:
            problems.append(f"Linha {linha}: {exc}")
    return exps, problems


def save_exposures_to_file(df: pd.DataFrame, path: str) -> None:
    exps, _ = dataframe_to_exposures(df)
    data = {"exposures": [{
        "id": e.id, "tipo": e.tipo.value, "moeda": e.moeda, "valor": float(e.valor),
        "vencimento": e.vencimento.isoformat(), "descricao": e.descricao,
    } for e in exps]}
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Motor
# --------------------------------------------------------------------------- #
def run_from_exposures(exposures, ref_iso, live, alert_pct, alert_abs) -> dict:
    config = Config()
    config.alert_pct_threshold = dec(str(alert_pct))
    config.alert_abs_threshold = dec(str(alert_abs))
    engine = build_engine(config, live=live)
    reference_date = date.fromisoformat(ref_iso) if ref_iso else None
    report = engine.run(exposures, reference_date=reference_date)
    engine._cache.save()
    return report_to_dict(report)


def signature(exposures, ref_iso, live, pct, abs_) -> tuple:
    key = tuple((e.id, e.tipo.value, e.moeda, str(e.valor), e.vencimento.isoformat())
                for e in exposures)
    return (key, ref_iso, bool(live), str(pct), str(abs_))


@st.cache_data(ttl=3600, show_spinner=False)
def default_valuation_date() -> date:
    """Descobre a última data com cotação PUBLICADA (para ser o default limpo).

    A cotação de "hoje" costuma não existir ainda (a PTAX de fechamento sai só no
    fim do dia). Consultamos o USD na PTAX pedindo "hoje"; o cliente já retrocede
    para o último dia útil disponível e devolve essa data efetiva — que usamos
    como default, evitando abrir o painel "todo em fallback". Em cache (1h).
    """
    try:
        from fxcore.clients import HttpTransport, PtaxClient
        q = PtaxClient(HttpTransport(timeout=15, retries=2)).get_quote("USD", date.today())
        return q.effective_date
    except Exception:  # noqa: BLE001 — offline/erro: cai para hoje
        return date.today()


# --------------------------------------------------------------------------- #
# Apresentação
# --------------------------------------------------------------------------- #
_DASH = "—"


def _brl(v) -> str:
    if v is None:
        return _DASH
    s = f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {s}"


def _num(v, casas=2) -> str:
    """Número em formato pt-BR (milhar com ponto, decimal com vírgula) ou '—'."""
    if v is None:
        return _DASH
    s = f"{v:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return s


def _rate(v) -> str:
    return _DASH if v is None else f"{v:.6f}".replace(".", ",")


def _pct(v) -> str:
    return _DASH if v is None else f"{v:+.2f}%".replace(".", ",")


def exposures_result_dataframe(report: dict, valuation_iso: str) -> pd.DataFrame:
    """Monta a tabela de resultado já com TODAS as células como texto formatado.

    Formatar aqui (em vez de depender do na_rep do Styler) garante que qualquer
    valor ausente vira '—' — nunca sobra um 'None' na tabela.
    """
    valuation = date.fromisoformat(valuation_iso)
    rows = []
    for e in report["exposures"]:
        ptax = e.get("ptax") or {}
        frank = e.get("frankfurter") or {}
        status = "alerta" if e.get("alerts") else ("erro" if e.get("errors") else "ok")
        detalhe = " | ".join(e.get("errors", []) + e.get("alerts", []))
        venc = date.fromisoformat(e["vencimento"])
        situacao = "vencida" if venc < valuation else "a vencer"
        rows.append({
            "status": status, "id": e["id"], "tipo": e["tipo"], "moeda": e["moeda"],
            "valor": _num(e["valor_original"]),
            "vencimento": e["vencimento"], "situacao": situacao,
            # PTAX: taxa + tipo + BRL
            "taxa_ptax": _rate(ptax.get("rate")), "tipo_ptax": ptax.get("rate_type") or _DASH,
            "brl_ptax": _brl(ptax.get("brl_value")),
            # Frankfurter: taxa + tipo (sempre mid) + BRL
            "taxa_frank": _rate(frank.get("rate")), "tipo_frank": frank.get("rate_type") or _DASH,
            "brl_frankfurter": _brl(frank.get("brl_value")),
            "diff_abs": _brl(e.get("diff_abs")), "diff_pct": _pct(e.get("diff_pct")),
            "detalhe": detalhe or _DASH,
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# Estado compartilhado + barra lateral
# --------------------------------------------------------------------------- #
def ensure_state(input_path: str, force_reload: bool = False) -> None:
    if "loaded_df" not in st.session_state or force_reload:
        st.session_state.loaded_df = load_exposures_df(input_path)
        st.session_state.working_df = st.session_state.loaded_df.copy()
        st.session_state.file_mtime = os.path.getmtime(input_path)
        st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


def global_sidebar() -> dict:
    st.sidebar.markdown("### Parâmetros de análise")
    input_path = st.sidebar.text_input("Arquivo de exposições", value=str(DEFAULT_INPUT), key="opt_input")

    # Data de VALORAÇÃO: marca TODAS as exposições nesta data. Default = hoje
    # (último dia útil disponível via fallback). O usuário pode escolher qualquer data.
    ref_date = st.sidebar.date_input(
        "Data de valoração", value=default_valuation_date(), key="opt_date",
        min_value=date(2015, 1, 1), max_value=date.today(),  # evita ano inválido / futuro
        format="YYYY-MM-DD",
        help="Marca todas as exposições nesta data. Padrão: último dia útil com cotação "
             "publicada. Se escolher um fim de semana/feriado, usa o último dia útil "
             "disponível. Não permite datas futuras (não há cotação).")
    ref_iso = ref_date.isoformat()

    st.sidebar.markdown("**Limites de alerta**")
    pct = st.sidebar.number_input("Desvio %", value=1.5, step=0.1, min_value=0.0, key="opt_pct")
    abs_ = st.sidebar.number_input("Desvio BRL", value=10000.0, step=500.0, min_value=0.0, key="opt_abs")

    # Modo live: ignora o cache na LEITURA e busca sempre fresco nas duas APIs
    # (PTAX + Frankfurter). O resultado ainda é gravado no cache ao final, então
    # a demo volta a ficar rápida/offline assim que o modo é desligado de novo.
    # Mesmo mecanismo do `cli.py --live` (fxcore/cache.py: CachingProvider).
    live = st.sidebar.checkbox(
        "Modo live (ignorar cache)", value=False, key="opt_live",
        help="Ao marcar, cada exposição busca a cotação direto nas APIs do BCB e "
             "da Frankfurter, sem usar o cache local. Mais lento (várias chamadas "
             "HTTP reais), mas prova o consumo ao vivo das duas fontes.")

    # Seletor de tema — discreto, no rodapé da barra lateral.
    st.sidebar.divider()
    atual = current_theme()
    escolha = st.sidebar.radio("Tema", ["Escuro", "Claro"], horizontal=True,
                               index=0 if atual == "escuro" else 1, key="theme_widget")
    selecionado = "escuro" if escolha == "Escuro" else "claro"
    # Só recarrega se realmente mudou (evita loop de reload).
    if selecionado != atual:
        switch_theme(selecionado)

    return {"input_path": input_path, "ref_iso": ref_iso, "live": live,
            "pct": pct, "abs": abs_}


def compute_report(params: dict) -> tuple[dict | None, list[str]]:
    df = st.session_state.get("working_df")
    if df is None:
        return None, []
    exposures, problems = dataframe_to_exposures(df)
    if not exposures:
        return None, problems
    sig = signature(exposures, params["ref_iso"], params["live"], params["pct"], params["abs"])
    if sig != st.session_state.get("last_sig"):
        st.session_state.report = run_from_exposures(
            exposures, params["ref_iso"], params["live"], params["pct"], params["abs"])
        st.session_state.last_sig = sig
    return st.session_state.get("report"), problems


# =========================================================================== #
# PÁGINA 1 — EXPOSIÇÕES (editor)
# =========================================================================== #
def page_exposicoes() -> None:
    params = st.session_state["params"]
    ensure_state(params["input_path"])

    st.title("Exposições")
    st.caption("Edite as células, use o botão + para adicionar e a lixeira para remover linhas. "
               "Depois clique em Salvar para gravar no arquivo.")

    try:
        if os.path.getmtime(params["input_path"]) != st.session_state.get("file_mtime"):
            st.warning("O arquivo foi alterado por fora. Use Recarregar para trazer a nova versão.")
    except OSError:
        pass

    a1, a2, a3 = st.columns([1, 1, 4])
    if a1.button("Salvar", icon=":material/save:", width="stretch", type="primary"):
        save_exposures_to_file(st.session_state.working_df, params["input_path"])
        ensure_state(params["input_path"], force_reload=True)
        st.toast("Exposições salvas em data/exposures.json")
    if a2.button("Recarregar", icon=":material/refresh:", width="stretch"):
        ensure_state(params["input_path"], force_reload=True)
        st.rerun()

    edited = st.data_editor(
        st.session_state.loaded_df,
        num_rows="dynamic", width="stretch",
        key=f"editor_{st.session_state.editor_version}",
        column_config={
            "id": st.column_config.NumberColumn("ID", width="small", step=1, format="%d"),
            "tipo": st.column_config.SelectboxColumn("Tipo", options=TIPOS, required=True, width="medium"),
            "moeda": st.column_config.TextColumn("Moeda", width="small",
                                                 help="Código ISO: USD, EUR, GBP, CAD, JPY, CHF..."),
            "valor": st.column_config.NumberColumn("Valor (moeda estrangeira)", min_value=0.0, format="%.2f"),
            "vencimento": st.column_config.DateColumn("Vencimento", format="YYYY-MM-DD"),
            "descricao": st.column_config.TextColumn("Descrição", width="large"),
        },
    )
    st.session_state.working_df = edited

    exposures, problems = dataframe_to_exposures(edited)
    notional = defaultdict(lambda: Decimal("0"))
    for e in exposures:
        notional[e.moeda] += e.valor
    resumo = " · ".join(f"{m} {v:,.0f}" for m, v in sorted(notional.items()))

    s1, s2 = st.columns([1, 3])
    s1.metric("Exposições válidas", len(exposures))
    s2.caption(f"**Notional por moeda (não convertido):** {resumo or '—'}")

    # Problemas de ID duplicado são graves -> aviso destacado; incompletas -> caption.
    dups = [p for p in problems if "duplicado" in p]
    outros = [p for p in problems if "duplicado" not in p]
    if dups:
        st.warning("**IDs duplicados detectados** (mantido o primeiro de cada; os demais "
                   "serão removidos ao salvar):\n\n- " + "\n- ".join(dups))
    if outros:
        st.caption("Linhas ignoradas até completar: " + " · ".join(outros))

    st.info("Vá para a página Dashboard (menu à esquerda) para ver a consolidação em BRL.")


# =========================================================================== #
# PÁGINA 2 — DASHBOARD (resultados)
# =========================================================================== #
def page_dashboard() -> None:
    params = st.session_state["params"]
    ensure_state(params["input_path"])

    st.title("Dashboard de Consolidação")
    st.caption("PTAX (Banco Central do Brasil) × Frankfurter (referência do BCE) — valores em BRL.")

    try:
        with st.spinner("Buscando cotações e consolidando..."):
            report, problems = compute_report(params)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Não foi possível consolidar: {exc}")
        with st.expander("Detalhes técnicos do erro (para depuração)", expanded=True):
            st.exception(exc)
        st.stop()

    if report is None:
        st.info("Nenhuma exposição válida ainda. Vá para Exposições e cadastre pelo menos uma.")
        st.stop()

    meta, net = report["metadata"], report["net_position"]
    valuation_iso = meta["reference_date"]

    st.info(f"Exposições valoradas em **{valuation_iso}** (data de valoração). "
            f"Se a data cair em fim de semana/feriado, cada fonte usa o último dia útil "
            f"disponível — indicado por linha na tabela.")

    if params["live"]:
        st.warning(f"🔴 **Modo live** — cotações buscadas agora mesmo nas APIs do BCB e da "
                   f"Frankfurter (sem cache). Gerado às {meta['generated_at'][-8:]}.")

    # KPIs como bloco HTML próprio: um grid que REFLUI (4 → 2 colunas em janela
    # estreita) e fonte em vw. Assim reajusta ao redimensionar, não só em tela cheia.
    kpis = [
        ("Líquida — PTAX", _brl(net["net_brl_ptax"]),
         "Posição líquida = receivables − payables. Negativo = líquido a pagar em ME."),
        ("Líquida — Frankfurter", _brl(net["net_brl_frankfurter"]),
         "Mesma posição líquida, valorada pela Frankfurter."),
        ("Dif. entre fontes", _brl(net["net_brl_frankfurter"] - net["net_brl_ptax"]),
         "Frankfurter − PTAX na posição líquida."),
        ("Alertas", str(len(report["alerts"])),
         "Posições com desvio acima dos limites configurados."),
    ]
    cards = "".join(
        f'<div class="kpi" title="{h}">'
        f'<div class="kpi-label">{lbl}</div>'
        f'<div class="kpi-value">{val}</div></div>'
        for lbl, val, h in kpis
    )
    st.markdown(f'<div class="kpi-row">{cards}</div>', unsafe_allow_html=True)

    st.divider()
    aba_exp, aba_cons, aba_top, aba_audit, aba_dec = st.tabs(
        ["Por exposição", "Consolidação", "Top 3 & Alertas", "Auditoria", "Decisões"])

    with aba_exp:
        com_erro = [e for e in report["exposures"] if e.get("errors")]
        if com_erro:
            n = len(com_erro)
            titulo = (f"1 exposição com erro — clique para ver o motivo" if n == 1
                      else f"{n} exposições com erro — clique para ver o motivo")
            with st.expander(titulo, expanded=True):
                for e in com_erro:
                    for msg in e["errors"]:
                        st.error(f"**Exposição {e['id']} ({e['moeda']} — {e['descricao']})**  →  {msg}")

        df = exposures_result_dataframe(report, valuation_iso)

        def _hl(row):
            if row["status"] == "alerta":
                return ["background-color: #ffe08a; color: #1a1a1a"] * len(row)
            if row["status"] == "erro":
                return ["background-color: #f5b5b5; color: #1a1a1a"] * len(row)
            return [""] * len(row)

        # As células já vêm formatadas como texto (sem None); aplicamos só o realce.
        st.dataframe(
            df.style.apply(_hl, axis=1),
            width="stretch", hide_index=True,
            column_order=["status", "id", "tipo", "moeda", "valor",
                          "vencimento", "situacao",
                          "taxa_ptax", "tipo_ptax", "brl_ptax",
                          "taxa_frank", "tipo_frank", "brl_frankfurter",
                          "diff_abs", "diff_pct", "detalhe"],
            column_config={
                "status": st.column_config.Column(
                    "Status", help="ok · alerta (desvio acima do limite) · erro (fonte "
                                   "indisponível). O motivo está na coluna Detalhe e no bloco acima."),
                "vencimento": st.column_config.Column(
                    "vencimento", help="Data em que o compromisso vence (fluxo de caixa)."),
                "situacao": st.column_config.Column(
                    "situação", help="'vencida' = o vencimento é anterior à data de valoração; "
                                     "'a vencer' = ainda no futuro."),
                "taxa_ptax": st.column_config.Column("taxa PTAX", help="Taxa PTAX aplicada (BRL por unidade da moeda)."),
                "tipo_ptax": st.column_config.Column("tipo (PTAX)", help="compra / venda / mid, conforme a natureza."),
                "brl_ptax": st.column_config.Column("BRL (PTAX)"),
                "taxa_frank": st.column_config.Column("taxa Frankf.", help="Taxa Frankfurter aplicada (BRL por unidade)."),
                "tipo_frank": st.column_config.Column("tipo (Frankf.)", help="Sempre 'mid': a Frankfurter é mid-market (sem compra/venda)."),
                "brl_frankfurter": st.column_config.Column("BRL (Frankf.)"),
                "diff_abs": st.column_config.Column(
                    "dif. abs (Frankf.−PTAX)",
                    help="Diferença absoluta em BRL = Frankfurter − PTAX."),
                "diff_pct": st.column_config.Column(
                    "dif. % (vs PTAX)",
                    help="Desvio percentual tomando a PTAX como referência: "
                         "(Frankfurter − PTAX) / PTAX × 100. A PTAX é a taxa oficial do "
                         "Banco Central, por isso é a base de comparação."),
                "detalhe": st.column_config.Column(
                    "Detalhe", width="large",
                    help="Motivo do erro ou do alerta. Passe o mouse na célula para ler completo."),
            },
        )
        st.caption("Referência do desvio: **PTAX** (taxa oficial do Banco Central). "
                   "A dif. % mede quanto a Frankfurter se afasta da PTAX. "
                   "A Frankfurter é sempre 'mid' (mid-market) — parte do desvio é o próprio spread da PTAX. "
                   "Âmbar = alerta · Vermelho = fonte indisponível.")

    with aba_cons:
        ca, cb = st.columns(2)
        with ca:
            st.subheader("Por moeda")
            cur = pd.DataFrame(report["by_currency"])
            if not cur.empty:
                st.dataframe(cur.style.format({
                    "total_original": "{:,.2f}", "total_brl_ptax": "R$ {:,.2f}",
                    "total_brl_frankfurter": "R$ {:,.2f}", "diff_abs": "R$ {:,.2f}", "diff_pct": "{:+.2f}%",
                }), width="stretch", hide_index=True)
                st.subheader("Desvio % por moeda")
                st.bar_chart(cur.set_index("currency")[["diff_pct"]].rename(columns={"diff_pct": "desvio %"}))
        with cb:
            st.subheader("Por natureza")
            typ = pd.DataFrame(report["by_type"])
            if not typ.empty:
                st.dataframe(typ.style.format({
                    "total_brl_ptax": "R$ {:,.2f}", "total_brl_frankfurter": "R$ {:,.2f}",
                }), width="stretch", hide_index=True)
            st.subheader("Posição líquida de caixa")
            st.metric("PTAX", _brl(net["net_brl_ptax"]))
            st.metric("Frankfurter", _brl(net["net_brl_frankfurter"]))

    with aba_top:
        st.subheader("Top 3 maiores diferenças entre as fontes")
        if report["top_diffs"]:
            st.dataframe(pd.DataFrame(report["top_diffs"]).style.format(
                {"diff_abs": "R$ {:,.2f}", "diff_pct": "{:+.2f}%"}), width="stretch", hide_index=True)
        else:
            st.write("Sem posições comparáveis.")
        st.subheader("Alertas")
        if report["alerts"]:
            for a in report["alerts"]:
                st.warning(f"**Exposição {a['id']}** — {a['message']}")
        else:
            st.success("Nenhum alerta acima dos limites configurados.")

    with aba_audit:
        # Rastreabilidade (regra 12): uma linha por CONVERSÃO (exposição × fonte),
        # registrando fonte, data solicitada, DATA EFETIVA, fallback, tipo de taxa,
        # taxa e boletim. É a trilha que uma auditoria usa para reproduzir o valor.
        st.subheader("Rastreabilidade das conversões")
        audit = []
        for e in report["exposures"]:
            for chave, nome in (("ptax", "PTAX"), ("frankfurter", "Frankfurter")):
                c = e.get(chave)
                if not c:
                    continue
                audit.append({
                    "id": e["id"], "moeda": e["moeda"], "fonte": nome,
                    "data solicitada": c["requested_date"],
                    "data efetiva": c["effective_date"],
                    "fallback": "sim" if c["fallback_applied"] else "não",
                    "tipo taxa": c["rate_type"],
                    "taxa": _rate(c["rate"]),
                    "boletim": c.get("bulletin") or _DASH,
                })
        if audit:
            st.dataframe(pd.DataFrame(audit), width="stretch", hide_index=True,
                         column_config={
                             "data solicitada": st.column_config.Column(
                                 help="Data pedida (a data de valoração)."),
                             "data efetiva": st.column_config.Column(
                                 help="Data cuja cotação foi REALMENTE usada. Difere da "
                                      "solicitada quando houve fallback."),
                             "fallback": st.column_config.Column(
                                 help="'sim' = usou o último dia útil anterior por falta de "
                                      "cotação na data pedida."),
                             "tipo taxa": st.column_config.Column(
                                 help="compra / venda / mid efetivamente aplicado."),
                             "boletim": st.column_config.Column(
                                 help="Boletim/origem da cotação (ex.: Fechamento PTAX; "
                                      "ECB reference 16h CET)."),
                         })
            st.caption("Cada linha é uma conversão — o registro que uma auditoria usa para "
                       "reproduzir o valor: **fonte + data efetiva + tipo de taxa + taxa + "
                       "boletim**. Os mesmos campos vão no JSON exportado.")
        else:
            st.caption("Sem conversões para auditar (nenhuma fonte respondeu).")

    with aba_dec:
        st.markdown(
            """
### Decisões financeiras

| Natureza | Taxa | Por quê |
|---|---|---|
| **payable** | `cotacaoVenda` | Para pagar, compra-se a moeda do banco (que a vende mais caro). Conservador na **saída**. |
| **receivable** | `cotacaoCompra` | Ao receber, vende-se ao banco (que a compra mais barato). Não superestima a **entrada**. |
| **intercompany** | `mid` | Transferência interna, sem spread → ponto médio. |

**PTAX × Frankfurter não são equivalentes:** a Frankfurter é *mid-market* (sem
compra/venda); parte do desvio é o próprio spread, somado às diferenças de
mercado (BR × BCE) e de horário (fechamento BR × 16h CET).
            """
        )
        with st.expander("Configuração desta execução (rastreabilidade)"):
            st.json(meta["config"])

    st.sidebar.divider()
    st.sidebar.markdown("**Exportar consolidação**")
    json_str = json.dumps(report, indent=2, ensure_ascii=False)

    if EMBEDDED:
        # Janela nativa: o download do navegador não funciona -> salvar em disco.
        if st.sidebar.button("Salvar consolidação (output/)", icon=":material/save:", width="stretch"):
            out_path = OUTPUT_DIR / f"consolidation_{valuation_iso}.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json_str, encoding="utf-8")
            st.sidebar.success(f"Salvo em:\n\n`{out_path}`")
    else:
        # Navegador: download nativo funciona normalmente.
        st.sidebar.download_button(
            "Baixar consolidação (JSON)", icon=":material/download:",
            data=json_str, file_name=f"consolidacao_{valuation_iso}.json",
            mime="application/json", width="stretch")


# =========================================================================== #
# ENTRADA — navegação entre as duas páginas
# =========================================================================== #
# Aplica o tema logo no início da sessão, a partir do query param da URL.
# Numa nova sessão (após o reload disparado por switch_theme), é aqui que o tema
# novo entra em vigor.
apply_theme(current_theme())

inject_css()

if LOGO_PATH.exists():
    st.logo(str(LOGO_PATH), size="large", link="https://vtex.com")

nav = st.navigation([
    st.Page(page_exposicoes, title="Exposições", icon=":material/edit_note:", default=True),
    st.Page(page_dashboard, title="Dashboard", icon=":material/monitoring:"),
])

st.session_state["params"] = global_sidebar()

# A troca de tema é resolvida pelo callback _on_theme_change (um único ciclo),
# então aqui não há rerun manual — o que elimina a corrida do clique rápido.
nav.run()
