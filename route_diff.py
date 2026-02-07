from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from io_utils import coerce_numeric, read_table


REQUIRED_ROUTE_COLUMNS = {
    "advertiserId",
    "date_jst",
    "publisherChannelId",
    "impression",
    "click",
}


@dataclass(frozen=True)
class RouteTotals:
    imp: float
    click: float


def _validate_columns(df: pd.DataFrame, *, where: str) -> None:
    missing = sorted(REQUIRED_ROUTE_COLUMNS - set(df.columns))
    if missing:
        raise ValueError(f"{where}: 必須カラムが不足しています: {', '.join(missing)}")


def _parse_date(series: pd.Series) -> pd.Series:
    # 代表的な形式を吸収（YYYY/MM/DD など）
    return pd.to_datetime(series, errors="coerce")


def load_route_df(path: Path, *, account_id: str) -> pd.DataFrame:
    # publisherChannelId 等の 18桁IDが float 化（指数表記/桁落ち）するとマスタ突合が壊れるため文字列で読む
    df = read_table(path, dtype=str)
    _validate_columns(df, where=str(path))

    df = df.copy()
    df["advertiserId"] = df["advertiserId"].astype(str)
    df = df[df["advertiserId"] == str(account_id)].copy()

    df["date_jst"] = _parse_date(df["date_jst"])
    df = df[df["date_jst"].notna()].copy()

    df["impression"] = coerce_numeric(df["impression"])
    df["click"] = coerce_numeric(df["click"])

    df["publisherChannelId"] = df["publisherChannelId"].astype(str)

    return df[["advertiserId", "date_jst", "publisherChannelId", "impression", "click"]]


def aggregate_route_by_period(
    df: pd.DataFrame,
    *,
    start: str,
    end: str,
) -> pd.DataFrame:
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end)
    if pd.isna(start_ts) or pd.isna(end_ts):
        raise ValueError("期間の指定は YYYY-MM-DD 形式で入力してください。")

    period_df = df[(df["date_jst"] >= start_ts) & (df["date_jst"] < end_ts)].copy()
    if period_df.empty:
        return pd.DataFrame(columns=["publisherChannelId", "imp", "click"])

    g = (
        period_df.groupby("publisherChannelId", as_index=False)[["impression", "click"]]
        .sum()
        .rename(columns={"impression": "imp"})
    )
    return g


def build_route_comparison(prev_agg: pd.DataFrame, post_agg: pd.DataFrame) -> pd.DataFrame:
    prev = prev_agg.rename(columns={"imp": "imp_prev", "click": "click_prev"})
    post = post_agg.rename(columns={"imp": "imp_post", "click": "click_post"})
    merged = prev.merge(post, on="publisherChannelId", how="outer").fillna(0)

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
    if metric == "imp":
        key = "imp_diff"
    elif metric == "click":
        key = "click_diff"
    else:
        raise ValueError("metric must be 'imp' or 'click'")

    out = df.copy()
    out["_abs"] = out[key].abs()
    out = out.sort_values(["_abs", "publisherChannelId"], ascending=[False, True]).head(n).drop(columns=["_abs"])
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
    out = out.sort_values([key, "publisherChannelId"], ascending=[False, True]).head(n)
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
    out = out.sort_values([key, "publisherChannelId"], ascending=[True, True]).head(n)
    return out


def route_totals_from_raw(df: pd.DataFrame, *, start: str, end: str) -> RouteTotals:
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end)
    period_df = df[(df["date_jst"] >= start_ts) & (df["date_jst"] < end_ts)]
    if period_df.empty:
        return RouteTotals(imp=0.0, click=0.0)
    return RouteTotals(imp=float(period_df["impression"].sum()), click=float(period_df["click"].sum()))


def load_route_master(path: Path) -> pd.DataFrame:
    """
    経路マスタを読み込み、publisherChannelId / publisher_channel_name / traffic_source を持つDFを返す。
    """
    # 18桁IDが float 化すると桁落ちして復元不能になるため、文字列で読む
    df = read_table(path, dtype=str)
    df = df.copy()

    if "publisher_channel_id" in df.columns and "publisherChannelId" not in df.columns:
        df = df.rename(columns={"publisher_channel_id": "publisherChannelId"})

    required = {"publisherChannelId", "publisher_channel_name", "traffic_source"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"経路マスタ: 必須カラムが不足しています: {', '.join(missing)}")

    df["publisherChannelId"] = df["publisherChannelId"].astype(str)
    return df[["publisherChannelId", "publisher_channel_name", "traffic_source"]].drop_duplicates()


def join_route_master(route_compare: pd.DataFrame, route_master: pd.DataFrame) -> pd.DataFrame:
    merged = route_compare.merge(route_master, on="publisherChannelId", how="left")
    merged["publisher_channel_name"] = merged["publisher_channel_name"].fillna("不明")
    merged["traffic_source"] = merged["traffic_source"].fillna("不明")
    return merged

