"""
Resolução de caminhos que funciona tanto rodando pelo Python quanto dentro de um
`.exe` empacotado (PyInstaller).

O problema: quando o app vira `.exe`, o código é extraído para uma pasta temporária
somente-leitura (`sys._MEIPASS`). Escrever `output/` lá falha, e ler `data/` de
`__file__` aponta para dentro do bundle. Aqui separamos:

  - BASE      -> recursos somente-leitura embutidos (o `data/` empacotado).
  - WRITABLE  -> pasta onde PODEMOS escrever (ao lado do `.exe`, ou a raiz do
                 projeto quando rodando pelo Python).

Regras de entrada/saída:
  - DEFAULT_INPUT: se existir um `data/exposures.json` AO LADO do executável, usa
    ele (o usuário pode trocar a massa de dados sem recompilar); senão, usa o
    embutido no bundle.
  - OUTPUT_DIR / CACHE_FILE: sempre na pasta gravável.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _is_frozen() -> bool:
    """True quando rodando dentro de um executável PyInstaller."""
    return getattr(sys, "frozen", False)


def _bundle_dir() -> Path:
    """Pasta dos recursos somente-leitura (dentro do bundle, se congelado)."""
    if _is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def _writable_dir() -> Path:
    """Pasta onde é seguro escrever."""
    if _is_frozen():
        return Path(sys.executable).resolve().parent  # ao lado do .exe
    return Path(__file__).resolve().parent             # raiz do projeto


BASE = _bundle_dir()
WRITABLE = _writable_dir()


def _default_input() -> Path:
    externo = WRITABLE / "data" / "exposures.json"
    if externo.exists():
        return externo
    return BASE / "data" / "exposures.json"


DEFAULT_INPUT = _default_input()
OUTPUT_DIR = WRITABLE / "output"
CACHE_FILE = OUTPUT_DIR / "quote_cache.json"
