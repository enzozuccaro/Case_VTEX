"""
Lançador DESKTOP — abre o dashboard numa janela nativa, sem navegador.

Usa o pacote `streamlit-desktop-app`, que sobe o Streamlit internamente e o
exibe dentro de uma janela `pywebview` (o usuário não vê servidor nem browser).
É o mesmo `app.py` de sempre — nada muda no core.

Rodar em desenvolvimento (pelo venv):
    venv/Scripts/python.exe desktop.py

Empacotar num .exe de dois cliques:
    venv/Scripts/streamlit-desktop-app.exe build app.py --name ConsolidacaoCambial ^
        --pyinstaller-options --add-data "data;data"
"""

from __future__ import annotations

import os
from pathlib import Path

from streamlit_desktop_app import start_desktop_app

APP = str(Path(__file__).resolve().parent / "app.py")

# Marca que o app está rodando na JANELA NATIVA (embedded). O app.py lê esta
# variável para mostrar só as ações que funcionam aqui (ex.: salvar em disco em
# vez de download do navegador, que a WebView2 não suporta). O env é herdado
# pelo processo do Streamlit iniciado internamente.
os.environ["FX_EMBEDDED"] = "1"

if __name__ == "__main__":
    start_desktop_app(
        APP,
        title="Consolidação Cambial — Tesouraria",
        width=1280,
        height=860,
        options={
            "server.headless": "true",
            "browser.gatherUsageStats": "false",
        },
    )
