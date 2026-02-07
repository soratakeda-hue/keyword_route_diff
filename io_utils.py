from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

import pandas as pd


@dataclass(frozen=True)
class ReadResult:
    df: pd.DataFrame
    source_path: Path


def coerce_numeric(series: pd.Series) -> pd.Series:
    s = series.astype(str)
    s = (
        s.str.replace(",", "", regex=False)
        .str.replace("¥", "", regex=False)
        .str.replace("%", "", regex=False)
        .str.replace("−", "-", regex=False)
        .str.strip()
    )
    s = s.replace({"": "0", "-": "0", "nan": "0", "None": "0"})
    return pd.to_numeric(s, errors="coerce").fillna(0)


def read_table(path: Path, *, encoding: str = "utf-8-sig", dtype=None) -> pd.DataFrame:
    """
    CSV/XLSX を DataFrame に読み込む。CSV は UTF-8-SIG を優先し、失敗時に cp932 を試す。
    """
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        # dtype は pandas のバージョン差があるため、指定時のみ渡す
        if dtype is None:
            return pd.read_excel(path, engine="openpyxl")
        return pd.read_excel(path, engine="openpyxl", dtype=dtype)

    if suffix == ".csv":
        try:
            return pd.read_csv(path, encoding=encoding, thousands=",", dtype=dtype)
        except UnicodeDecodeError:
            # ありがちな Windows エンコーディング
            return pd.read_csv(path, encoding="cp932", thousands=",", dtype=dtype)

    raise ValueError(f"Unsupported file type: {path}")


def list_data_files(dir_path: Path, allowed_suffixes: Optional[set[str]] = None) -> list[Path]:
    if not dir_path.exists() or not dir_path.is_dir():
        return []
    if allowed_suffixes is None:
        allowed_suffixes = {".csv", ".xlsx", ".xls"}
    files = [
        p
        for p in dir_path.iterdir()
        if p.is_file()
        and not p.name.startswith(".")
        and p.suffix.lower() in allowed_suffixes
    ]
    files.sort(key=lambda p: p.name)
    return files

