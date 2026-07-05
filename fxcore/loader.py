"""
Carregamento das exposições a partir de arquivo local (JSON ou CSV).

O enunciado permite JSON ou CSV; suportamos os dois. Convertemos `valor` para
Decimal via string (nunca via float) para preservar a exatidão monetária desde
a entrada.
"""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

from .models import Exposure, ExposureType
from .money import dec


def load_exposures(path: Path | str) -> list[Exposure]:
    """Lê exposições de um arquivo .json ou .csv e devolve objetos Exposure."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        rows = _read_csv(path)
    else:
        rows = _read_json(path)
    return [_row_to_exposure(row) for row in rows]


def _read_json(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Aceita tanto uma lista direta quanto {"exposures": [...]}.
    if isinstance(data, dict):
        data = data.get("exposures", [])
    return data


def _read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _row_to_exposure(row: dict) -> Exposure:
    """Converte um dicionário cru numa Exposure tipada e validada."""
    return Exposure(
        id=int(row["id"]),
        tipo=ExposureType(str(row["tipo"]).strip().lower()),
        moeda=str(row["moeda"]).strip().upper(),
        valor=dec(str(row["valor"])),          # string -> Decimal exato
        vencimento=date.fromisoformat(str(row["vencimento"]).strip()),
        descricao=str(row.get("descricao", row.get("descrição", ""))).strip(),
    )
