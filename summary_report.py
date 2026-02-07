from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional, Sequence

import math
import pandas as pd

from keyword_tokens import KeywordTotals, TokenVocabStats
from route_diff import RouteTotals


def _fmt_int(x: float) -> str:
    try:
        return f"{int(round(float(x))):,}"
    except Exception:
        return "0"


def _fmt_pct(x: float, digits: int = 2) -> str:
    if x is None:
        return ""
    try:
        if math.isnan(float(x)):
            return ""
        return f"{float(x):.{digits}f}%"
    except Exception:
        return ""


def _fmt_ratio_0_1(x: float, digits: int = 2) -> str:
    if x is None:
        return ""
    try:
        if math.isnan(float(x)):
            return ""
        return f"{float(x):.{digits}f}"
    except Exception:
        return ""


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    line1 = "| " + " | ".join(headers) + " |"
    line2 = "| " + " | ".join(["---"] * len(headers)) + " |"
    lines = [line1, line2]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(lines)


def _df_to_md_topn(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    rename: Optional[dict[str, str]] = None,
    n: int = 20,
) -> str:
    rename = rename or {}
    view = df.copy()
    view = view.head(n)

    headers = [rename.get(c, c) for c in columns]
    rows: list[list[str]] = []
    for _, row in view.iterrows():
        out_row: list[str] = []
        for c in columns:
            v = row.get(c)
            if c.endswith("_change_pct"):
                out_row.append(_fmt_pct(v))
            elif c in {"imp_prev", "imp_post", "imp_diff", "click_prev", "click_post", "click_diff"}:
                out_row.append(_fmt_int(v))
            else:
                out_row.append("" if v is None else str(v))
        rows.append(out_row)
    return _md_table(headers, rows)


def build_summary_markdown(
    *,
    account_id: str,
    keyword_prev_files: Sequence[Path],
    keyword_post_files: Sequence[Path],
    route_path: Path,
    period_a_start: str,
    period_a_end: str,
    period_b_start: str,
    period_b_end: str,
    route_master_path: Path,
    keyword_totals_prev: KeywordTotals,
    keyword_totals_post: KeywordTotals,
    route_totals_prev: RouteTotals,
    route_totals_post: RouteTotals,
    token_vocab: TokenVocabStats,
    token_imp_increase_top: pd.DataFrame,
    token_imp_decrease_top: pd.DataFrame,
    token_click_increase_top: pd.DataFrame,
    token_click_decrease_top: pd.DataFrame,
    tokens_new_top: pd.DataFrame,
    tokens_lost_top: pd.DataFrame,
    route_imp_increase_top: pd.DataFrame,
    route_imp_decrease_top: pd.DataFrame,
    route_click_increase_top: pd.DataFrame,
    route_click_decrease_top: pd.DataFrame,
    output_dir: Path,
    output_files: Sequence[Path],
) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # KPI差分（後-前）
    kw_imp_diff = keyword_totals_post.imp - keyword_totals_prev.imp
    kw_click_diff = keyword_totals_post.click - keyword_totals_prev.click
    kw_imp_pct = (kw_imp_diff / keyword_totals_prev.imp * 100.0) if keyword_totals_prev.imp > 0 else float("nan")
    kw_click_pct = (kw_click_diff / keyword_totals_prev.click * 100.0) if keyword_totals_prev.click > 0 else float("nan")

    rt_imp_diff = route_totals_post.imp - route_totals_prev.imp
    rt_click_diff = route_totals_post.click - route_totals_prev.click
    rt_imp_pct = (rt_imp_diff / route_totals_prev.imp * 100.0) if route_totals_prev.imp > 0 else float("nan")
    rt_click_pct = (rt_click_diff / route_totals_prev.click * 100.0) if route_totals_prev.click > 0 else float("nan")

    # 語彙補足
    vocab_comment = f"新規トークン {token_vocab.new:,} / 消えたトークン {token_vocab.lost:,}。"
    if token_vocab.new > token_vocab.lost:
        vocab_comment += " 新規が多く、語彙が広がった傾向です。"
    elif token_vocab.new < token_vocab.lost:
        vocab_comment += " 消滅が多く、語彙が縮んだ傾向です。"
    else:
        vocab_comment += " 新規と消滅が同程度です。"

    lines: list[str] = []
    lines.append("# 期間差分サマリ（トークン×経路）")
    lines.append("")
    lines.append(f"生成日時: {now}")
    lines.append("")

    lines.append("## 実行条件")
    lines.append(f"- 対象アカウントID: {account_id}")
    lines.append(f"- キーワード（前期間）: {', '.join(str(p) for p in keyword_prev_files)}")
    lines.append(f"- キーワード（後期間）: {', '.join(str(p) for p in keyword_post_files)}")
    lines.append(f"- 経路データ: {route_path}")
    lines.append(f"- 期間A（前）: {period_a_start} <= date_jst < {period_a_end}")
    lines.append(f"- 期間B（後）: {period_b_start} <= date_jst < {period_b_end}")
    lines.append(f"- 経路マスタ: {route_master_path}")
    lines.append("")
    lines.append("---")
    lines.append("")

    lines.append("## 1. 全体KPI差分（合算）")
    lines.append("### 1-1. キーワード（トークン化前の合算）")
    lines.append(
        _md_table(
            ["指標", "前期間", "後期間", "差分（後-前）", "変化率"],
            [
                ["IMP", _fmt_int(keyword_totals_prev.imp), _fmt_int(keyword_totals_post.imp), _fmt_int(kw_imp_diff), _fmt_pct(kw_imp_pct)],
                ["クリック", _fmt_int(keyword_totals_prev.click), _fmt_int(keyword_totals_post.click), _fmt_int(kw_click_diff), _fmt_pct(kw_click_pct)],
            ],
        )
    )
    lines.append("")

    lines.append("### 1-2. 経路（日次を期間内合算）")
    lines.append(
        _md_table(
            ["指標", "前期間", "後期間", "差分（後-前）", "変化率"],
            [
                ["IMP", _fmt_int(route_totals_prev.imp), _fmt_int(route_totals_post.imp), _fmt_int(rt_imp_diff), _fmt_pct(rt_imp_pct)],
                ["クリック", _fmt_int(route_totals_prev.click), _fmt_int(route_totals_post.click), _fmt_int(rt_click_diff), _fmt_pct(rt_click_pct)],
            ],
        )
    )
    lines.append("")
    lines.append("> 補足: キーワード合計と経路合計が大きく乖離する場合、集計母集団（対象配信面や除外条件など）が異なる可能性があります。")
    lines.append("")

    lines.append("---")
    lines.append("")

    lines.append("## 2. トークン語彙の前後比較（種類の変化）")
    lines.append(
        _md_table(
            ["指標", "値"],
            [
                ["ユニークトークン数（前）", f"{token_vocab.unique_prev:,}"],
                ["ユニークトークン数（後）", f"{token_vocab.unique_post:,}"],
                ["差分（後-前）", f"{token_vocab.unique_diff:+,}"],
                ["共通トークン数", f"{token_vocab.common:,}"],
                ["消えたトークン数（前にあって後にない）", f"{token_vocab.lost:,}"],
                ["新規トークン数（後にあって前にない）", f"{token_vocab.new:,}"],
                ["前後の語彙一致度（全体基準）", _fmt_ratio_0_1(token_vocab.jaccard)],
                ["前語彙の残り具合（前基準）", _fmt_ratio_0_1(token_vocab.retention)],
            ],
        )
    )
    lines.append("")
    lines.append("- 前後の語彙一致度（全体基準）補足: この値は「前後を合わせた全語彙（前∪後）」を分母にしています。後期間で新規トークンが大きく増えると、前のトークンが多く残っていても値は下がります（=語彙が広がった可能性）。")
    lines.append("- 前語彙の残り具合（前基準）補足: この値は「前期間の語彙（前）」を分母にしています。前期間にあったトークンのうち、後期間にも残った割合を表します。後期間にどれだけ新規が増えたか（語彙の拡張）は反映されにくいです。")
    lines.append(f"- 自動コメント: {vocab_comment}")
    lines.append("")

    lines.append("---")
    lines.append("")

    lines.append("## 3. トークン差分 Top20（増加/減少）")
    lines.append("### 3-1. IMP増加 Top20")
    lines.append(
        _df_to_md_topn(
            token_imp_increase_top,
            columns=[
                "token",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
                "click_prev", "click_post", "click_diff", "click_change_pct",
            ],
            rename={
                "token": "トークン",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("### 3-2. IMP減少 Top20")
    lines.append(
        _df_to_md_topn(
            token_imp_decrease_top,
            columns=[
                "token",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
                "click_prev", "click_post", "click_diff", "click_change_pct",
            ],
            rename={
                "token": "トークン",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("### 3-3. クリック増加 Top20")
    lines.append(
        _df_to_md_topn(
            token_click_increase_top,
            columns=[
                "token",
                "click_prev", "click_post", "click_diff", "click_change_pct",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
            ],
            rename={
                "token": "トークン",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("### 3-4. クリック減少 Top20")
    lines.append(
        _df_to_md_topn(
            token_click_decrease_top,
            columns=[
                "token",
                "click_prev", "click_post", "click_diff", "click_change_pct",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
            ],
            rename={
                "token": "トークン",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("---")
    lines.append("")

    lines.append("## 4. 新規/消滅トークン Top20")
    lines.append("### 4-1. 新規トークン Top20（IMP_後 降順）")
    lines.append(
        _df_to_md_topn(
            tokens_new_top,
            columns=["token", "imp_prev", "imp_post", "click_prev", "click_post"],
            rename={"token": "トークン", "imp_prev": "IMP_前", "imp_post": "IMP_後", "click_prev": "クリック_前", "click_post": "クリック_後"},
            n=20,
        )
    )
    lines.append("")
    lines.append("### 4-2. 消滅トークン Top20（IMP_前 降順）")
    lines.append(
        _df_to_md_topn(
            tokens_lost_top,
            columns=["token", "imp_prev", "imp_post", "click_prev", "click_post"],
            rename={"token": "トークン", "imp_prev": "IMP_前", "imp_post": "IMP_後", "click_prev": "クリック_前", "click_post": "クリック_後"},
            n=20,
        )
    )
    lines.append("")

    lines.append("---")
    lines.append("")

    lines.append("## 5. 経路差分 Top20（増加/減少）")
    lines.append("### 5-1. IMP増加 Top20")
    lines.append(
        _df_to_md_topn(
            route_imp_increase_top,
            columns=[
                "publisher_channel_name",
                "traffic_source",
                "publisherChannelId",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
                "click_prev", "click_post", "click_diff", "click_change_pct",
            ],
            rename={
                "publisher_channel_name": "経路名",
                "traffic_source": "traffic_source",
                "publisherChannelId": "publisherChannelId",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("### 5-2. IMP減少 Top20")
    lines.append(
        _df_to_md_topn(
            route_imp_decrease_top,
            columns=[
                "publisher_channel_name",
                "traffic_source",
                "publisherChannelId",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
                "click_prev", "click_post", "click_diff", "click_change_pct",
            ],
            rename={
                "publisher_channel_name": "経路名",
                "traffic_source": "traffic_source",
                "publisherChannelId": "publisherChannelId",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("### 5-3. クリック増加 Top20")
    lines.append(
        _df_to_md_topn(
            route_click_increase_top,
            columns=[
                "publisher_channel_name",
                "traffic_source",
                "publisherChannelId",
                "click_prev", "click_post", "click_diff", "click_change_pct",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
            ],
            rename={
                "publisher_channel_name": "経路名",
                "traffic_source": "traffic_source",
                "publisherChannelId": "publisherChannelId",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("### 5-4. クリック減少 Top20")
    lines.append(
        _df_to_md_topn(
            route_click_decrease_top,
            columns=[
                "publisher_channel_name",
                "traffic_source",
                "publisherChannelId",
                "click_prev", "click_post", "click_diff", "click_change_pct",
                "imp_prev", "imp_post", "imp_diff", "imp_change_pct",
            ],
            rename={
                "publisher_channel_name": "経路名",
                "traffic_source": "traffic_source",
                "publisherChannelId": "publisherChannelId",
                "click_prev": "クリック_前",
                "click_post": "クリック_後",
                "click_diff": "差分",
                "click_change_pct": "変化率",
                "imp_prev": "IMP_前",
                "imp_post": "IMP_後",
                "imp_diff": "差分",
                "imp_change_pct": "変化率",
            },
            n=20,
        )
    )
    lines.append("")

    lines.append("---")
    lines.append("")

    lines.append("## 出力ファイル")
    for p in output_files:
        # output_dir配下は相対パスで表示
        try:
            rel = p.relative_to(output_dir.parent.parent)
            lines.append(f"- `{rel}`")
        except Exception:
            lines.append(f"- `{p}`")

    lines.append("")
    return "\n".join(lines)

