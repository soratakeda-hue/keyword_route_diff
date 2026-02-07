from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

from io_utils import coerce_numeric, list_data_files, read_table


REQUIRED_KEYWORD_COLUMNS = {"advertiser_id", "keyword_key", "imp_cnt", "clk_cnt"}


@dataclass(frozen=True)
class KeywordPeriodInput:
    label: str  # "前期間" / "後期間"
    files: list[Path]


@dataclass(frozen=True)
class KeywordTotals:
    imp: float
    click: float


@dataclass(frozen=True)
class TokenVocabStats:
    unique_prev: int
    unique_post: int
    unique_diff: int
    common: int
    lost: int
    new: int
    jaccard: float  # 前後の語彙一致度（全体基準）
    retention: float  # 前語彙の残り具合（前基準）


def _validate_columns(df: pd.DataFrame, *, where: str) -> None:
    missing = sorted(REQUIRED_KEYWORD_COLUMNS - set(df.columns))
    if missing:
        raise ValueError(f"{where}: 必須カラムが不足しています: {', '.join(missing)}")


def _normalize_keyword(s: pd.Series) -> pd.Series:
    # 全角スペースを半角に寄せ、前後をtrim
    return s.astype(str).str.replace("　", " ", regex=False).str.strip()


def load_keyword_period_df(files: Sequence[Path], *, account_id: str) -> pd.DataFrame:
    """
    キーワードファイル群を読み込んで結合し、対象アカウントでフィルタし、数値カラムを整形する。
    """
    frames: list[pd.DataFrame] = []
    for f in files:
        df = read_table(f)
        _validate_columns(df, where=str(f))
        frames.append(df)

    if not frames:
        return pd.DataFrame(columns=list(REQUIRED_KEYWORD_COLUMNS))

    merged = pd.concat(frames, ignore_index=True)

    # 型ゆれを吸収（文字列比較）
    merged["advertiser_id"] = merged["advertiser_id"].astype(str)
    filtered = merged[merged["advertiser_id"] == str(account_id)].copy()

    filtered["keyword_key"] = _normalize_keyword(filtered["keyword_key"])
    filtered["imp"] = coerce_numeric(filtered["imp_cnt"])
    filtered["click"] = coerce_numeric(filtered["clk_cnt"])

    return filtered[["advertiser_id", "keyword_key", "imp", "click"]]


def tokenize_keywords(df: pd.DataFrame) -> pd.DataFrame:
    """
    keyword_key を空白区切りでトークン化し、token単位に展開する。
    出力: token, imp, click（各行が1 token）
    """
    if df.empty:
        return pd.DataFrame(columns=["token", "imp", "click"])

    # splitは空白（連続空白も）で分割
    tokens = df["keyword_key"].astype(str).str.split()
    exploded = df[["imp", "click"]].copy()
    exploded["token"] = tokens
    exploded = exploded.explode("token", ignore_index=True)

    exploded["token"] = exploded["token"].astype(str).str.strip()
    exploded = exploded[exploded["token"] != ""].copy()

    return exploded[["token", "imp", "click"]]


def aggregate_by_token(token_rows: pd.DataFrame) -> pd.DataFrame:
    if token_rows.empty:
        return pd.DataFrame(columns=["token", "imp", "click"])

    g = (
        token_rows.groupby("token", as_index=False)[["imp", "click"]]
        .sum()
    )
    return g


def build_token_comparison(prev_agg: pd.DataFrame, post_agg: pd.DataFrame) -> pd.DataFrame:
    """
    prev/post を outer join して差分・変化率を算出。
    """
    prev = prev_agg.rename(columns={"imp": "imp_prev", "click": "click_prev"})
    post = post_agg.rename(columns={"imp": "imp_post", "click": "click_post"})

    merged = prev.merge(post, on="token", how="outer").fillna(0)
    merged["imp_diff"] = merged["imp_post"] - merged["imp_prev"]
    merged["click_diff"] = merged["click_post"] - merged["click_prev"]

    merged["imp_change_pct"] = np.where(
        merged["imp_prev"] > 0,
        (merged["imp_diff"] / merged["imp_prev"]) * 100.0,
        np.nan,
    )
    merged["click_change_pct"] = np.where(
        merged["click_prev"] > 0,
        (merged["click_diff"] / merged["click_prev"]) * 100.0,
        np.nan,
    )

    return merged


def top_abs_diff(df: pd.DataFrame, *, metric: str, n: int = 20) -> pd.DataFrame:
    """
    metric: "imp" or "click"
    """
    if metric == "imp":
        key = "imp_diff"
    elif metric == "click":
        key = "click_diff"
    else:
        raise ValueError("metric must be 'imp' or 'click'")

    out = df.copy()
    out["_abs"] = out[key].abs()
    out = out.sort_values(["_abs", "token"], ascending=[False, True]).head(n).drop(columns=["_abs"])
    return out


def top_increase(df: pd.DataFrame, *, metric: str, n: int = 20) -> pd.DataFrame:
    """
    増加量TopN（後-前が大きい順）。
    """
    if metric == "imp":
        key = "imp_diff"
    elif metric == "click":
        key = "click_diff"
    else:
        raise ValueError("metric must be 'imp' or 'click'")

    out = df[df[key] > 0].copy()
    out = out.sort_values([key, "token"], ascending=[False, True]).head(n)
    return out


def top_decrease(df: pd.DataFrame, *, metric: str, n: int = 20) -> pd.DataFrame:
    """
    減少量TopN（後-前が小さい順＝よりマイナスが大きい順）。
    """
    if metric == "imp":
        key = "imp_diff"
    elif metric == "click":
        key = "click_diff"
    else:
        raise ValueError("metric must be 'imp' or 'click'")

    out = df[df[key] < 0].copy()
    out = out.sort_values([key, "token"], ascending=[True, True]).head(n)
    return out


def tokens_new_top(df: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    # 新規: 前=0、後>0（IMP 기준）
    out = df[(df["imp_prev"] == 0) & (df["imp_post"] > 0)].copy()
    out = out.sort_values(["imp_post", "token"], ascending=[False, True]).head(n)
    return out


def tokens_lost_top(df: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    # 消滅: 前>0、後=0（IMP 기준）
    out = df[(df["imp_prev"] > 0) & (df["imp_post"] == 0)].copy()
    out = out.sort_values(["imp_prev", "token"], ascending=[False, True]).head(n)
    return out


def vocab_stats(df_compare: pd.DataFrame) -> TokenVocabStats:
    # “存在”は imp または click が正のもの
    prev_tokens = set(df_compare[(df_compare["imp_prev"] > 0) | (df_compare["click_prev"] > 0)]["token"].astype(str))
    post_tokens = set(df_compare[(df_compare["imp_post"] > 0) | (df_compare["click_post"] > 0)]["token"].astype(str))

    inter = prev_tokens & post_tokens
    union = prev_tokens | post_tokens

    unique_prev = len(prev_tokens)
    unique_post = len(post_tokens)
    common = len(inter)
    lost = len(prev_tokens - post_tokens)
    new = len(post_tokens - prev_tokens)
    unique_diff = unique_post - unique_prev

    jaccard = (common / len(union)) if union else float("nan")
    retention = (common / unique_prev) if unique_prev > 0 else float("nan")

    return TokenVocabStats(
        unique_prev=unique_prev,
        unique_post=unique_post,
        unique_diff=unique_diff,
        common=common,
        lost=lost,
        new=new,
        jaccard=jaccard,
        retention=retention,
    )


def keyword_totals_from_raw(df: pd.DataFrame) -> KeywordTotals:
    if df.empty:
        return KeywordTotals(imp=0.0, click=0.0)
    return KeywordTotals(imp=float(df["imp"].sum()), click=float(df["click"].sum()))


def load_period_files(data_dir: Path, *, period_dir_name: str) -> list[Path]:
    return list_data_files(data_dir / period_dir_name, allowed_suffixes={".csv", ".xlsx", ".xls"})

