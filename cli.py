#!/usr/bin/env python3
"""
keyword_route_diff - キーワード（トークン）×経路 の期間差分ツール

サブコマンド:
- pick-keyword-files:
    Downloads から候補を20件表示し、番号指定で「前期間」「後期間」に複製配置する
- analyze:
    前/後キーワードファイル（data/前期間, data/後期間）と、
    経路日次データ（--route-path）から、IMP/クリックの差分を出力する
"""

from __future__ import annotations

import argparse
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = PROJECT_DIR / "data"
DEFAULT_OUTPUT_DIR = PROJECT_DIR / "output" / "comparison_analysis"

DOWNLOADS_DIR = Path.home() / "Downloads"
KEYWORD_FILENAME_CONTAINS = "キャンペーン別×クエリ別"
KEYWORD_ALLOWED_SUFFIXES = {".csv", ".xlsx"}

ROUTE_FILENAME_CONTAINS = "経路別"
ROUTE_ALLOWED_SUFFIXES = {".csv", ".xlsx"}

def _norm(s: str) -> str:
    """
    macOSのファイル名で起きやすい「合成/分解文字」の揺れを吸収するための正規化。
    例: 'キャンペーン' と 'キャンペーン'（分解文字）を同一視する。
    """
    return unicodedata.normalize("NFKC", str(s))


@dataclass(frozen=True)
class CandidateFile:
    path: Path
    mtime: datetime
    size_bytes: int


def _format_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    kb = n / 1024
    if kb < 1024:
        return f"{kb:.1f} KB"
    mb = kb / 1024
    if mb < 1024:
        return f"{mb:.2f} MB"
    gb = mb / 1024
    return f"{gb:.2f} GB"


def _list_keyword_candidates(limit: int = 20) -> List[CandidateFile]:
    if not DOWNLOADS_DIR.exists():
        return []

    candidates: List[CandidateFile] = []
    contains_norm = _norm(KEYWORD_FILENAME_CONTAINS)
    for p in DOWNLOADS_DIR.iterdir():
        if not p.is_file():
            continue
        if p.suffix.lower() not in KEYWORD_ALLOWED_SUFFIXES:
            continue
        if contains_norm not in _norm(p.name):
            continue
        if p.name.startswith("."):
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        candidates.append(CandidateFile(path=p, mtime=datetime.fromtimestamp(st.st_mtime), size_bytes=st.st_size))

    candidates.sort(key=lambda x: x.mtime, reverse=True)
    return candidates[:limit]

def _list_route_candidates(limit: int = 20) -> List[CandidateFile]:
    if not DOWNLOADS_DIR.exists():
        return []

    candidates: List[CandidateFile] = []
    contains_norm = _norm(ROUTE_FILENAME_CONTAINS)
    for p in DOWNLOADS_DIR.iterdir():
        if not p.is_file():
            continue
        if p.suffix.lower() not in ROUTE_ALLOWED_SUFFIXES:
            continue
        if contains_norm not in _norm(p.name):
            continue
        if p.name.startswith("."):
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        candidates.append(CandidateFile(path=p, mtime=datetime.fromtimestamp(st.st_mtime), size_bytes=st.st_size))

    candidates.sort(key=lambda x: x.mtime, reverse=True)
    return candidates[:limit]


def _print_candidates(candidates: Sequence[CandidateFile], *, filename_contains: str) -> None:
    if not candidates:
        print("候補ファイルが見つかりませんでした。")
        print(f"- 対象フォルダ: {DOWNLOADS_DIR}")
        print(f"- 条件: ファイル名に「{filename_contains}」を含む .csv / .xlsx")
        return

    print("候補ファイル（更新が新しい順）:")
    for i, c in enumerate(candidates, start=1):
        print(
            f"{i:>2}. {c.path.name}\n"
            f"    更新: {c.mtime.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"    サイズ: {_format_bytes(c.size_bytes)}"
        )


def _prompt_index(prompt: str, n: int) -> int:
    while True:
        s = input(prompt).strip()
        if not s:
            print("番号を入力してください。")
            continue
        if not s.isdigit():
            print("番号は数字で入力してください。")
            continue
        idx = int(s)
        if not (1 <= idx <= n):
            print(f"1〜{n} の範囲で指定してください。")
            continue
        return idx


def _iter_non_dot_files(dir_path: Path) -> List[Path]:
    if not dir_path.exists():
        return []
    if not dir_path.is_dir():
        return []
    return [p for p in dir_path.iterdir() if p.is_file() and not p.name.startswith(".")]


def _archive_existing_period_dir(data_dir: Path, period_dir_name: str, archive_root: Path) -> None:
    """
    data/<period_dir_name>/ 配下に既存ファイルがある場合、data/_archive/<timestamp>/<period_dir_name>/ に退避する
    """
    src_dir = data_dir / period_dir_name
    files = _iter_non_dot_files(src_dir)
    if not files:
        return

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst_dir = archive_root / ts / period_dir_name
    dst_dir.mkdir(parents=True, exist_ok=True)

    for f in files:
        # 退避先で同名が衝突しないようにする
        dst = dst_dir / f.name
        if dst.exists():
            stem = dst.stem
            suffix = dst.suffix
            for n in range(2, 1000):
                cand = dst_dir / f"{stem}_{n}{suffix}"
                if not cand.exists():
                    dst = cand
                    break
        shutil.move(str(f), str(dst))

    print(f"[ARCHIVE] {src_dir} の既存ファイルを退避しました → {dst_dir}")


def _copy_into_period_dir(src_file: Path, data_dir: Path, period_dir_name: str) -> Path:
    dst_dir = data_dir / period_dir_name
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src_file.name

    # 複製配置（同名があれば _2, _3...）
    if dst.exists():
        stem = dst.stem
        suffix = dst.suffix
        for n in range(2, 1000):
            cand = dst_dir / f"{stem}_{n}{suffix}"
            if not cand.exists():
                dst = cand
                break

    shutil.copy2(str(src_file), str(dst))
    return dst


def cmd_pick_keyword_files(args: argparse.Namespace) -> int:
    data_dir: Path = args.data_dir
    archive_root: Path = data_dir / "_archive"
    archive_root.mkdir(parents=True, exist_ok=True)

    candidates = _list_keyword_candidates(limit=args.limit)
    _print_candidates(candidates, filename_contains=KEYWORD_FILENAME_CONTAINS)
    if not candidates:
        return 2

    n = len(candidates)
    print("")
    print("前期間・後期間に使うファイルを、上の番号から指定してください。")
    prev_i = _prompt_index("前期間の番号: ", n)
    post_i = _prompt_index("後期間の番号: ", n)

    prev_file = candidates[prev_i - 1].path
    post_file = candidates[post_i - 1].path

    # 既存データを退避してから複製配置
    _archive_existing_period_dir(data_dir, "前期間", archive_root)
    _archive_existing_period_dir(data_dir, "後期間", archive_root)

    prev_dst = _copy_into_period_dir(prev_file, data_dir, "前期間")
    post_dst = _copy_into_period_dir(post_file, data_dir, "後期間")

    print("[OK] キーワードファイルを配置しました。")
    print(f"  前期間: {prev_dst}")
    print(f"  後期間: {post_dst}")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from keyword_tokens import (
        aggregate_by_token,
        build_token_comparison,
        keyword_totals_from_raw,
        load_keyword_period_df,
        load_period_files,
        tokenize_keywords,
        tokens_lost_top,
        tokens_new_top,
        top_decrease as token_top_decrease,
        top_increase as token_top_increase,
        vocab_stats,
    )
    from route_diff import (
        aggregate_route_by_period,
        build_route_comparison,
        join_route_master,
        load_route_df,
        load_route_master,
        route_totals_from_raw,
        top_decrease as route_top_decrease,
        top_increase as route_top_increase,
    )
    from summary_report import build_summary_markdown

    data_dir: Path = args.data_dir
    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    account_id = str(args.account_id)
    route_path: Optional[Path] = args.route_path

    # 期間A=前、期間B=後（差分は 後-前）
    period_a_start = args.period_a_start
    period_a_end = args.period_a_end
    period_b_start = args.period_b_start
    period_b_end = args.period_b_end

    # ---------- keyword: load ----------
    keyword_prev_files = load_period_files(data_dir, period_dir_name="前期間")
    keyword_post_files = load_period_files(data_dir, period_dir_name="後期間")
    if not keyword_prev_files:
        raise ValueError(f"前期間のキーワードファイルが見つかりません: {data_dir / '前期間'}")
    if not keyword_post_files:
        raise ValueError(f"後期間のキーワードファイルが見つかりません: {data_dir / '後期間'}")

    kw_prev_raw = load_keyword_period_df(keyword_prev_files, account_id=account_id)
    kw_post_raw = load_keyword_period_df(keyword_post_files, account_id=account_id)

    kw_totals_prev = keyword_totals_from_raw(kw_prev_raw)
    kw_totals_post = keyword_totals_from_raw(kw_post_raw)

    kw_prev_tokens = aggregate_by_token(tokenize_keywords(kw_prev_raw))
    kw_post_tokens = aggregate_by_token(tokenize_keywords(kw_post_raw))
    token_compare_all = build_token_comparison(kw_prev_tokens, kw_post_tokens)

    token_top20_imp_increase = token_top_increase(token_compare_all, metric="imp", n=20)
    token_top20_imp_decrease = token_top_decrease(token_compare_all, metric="imp", n=20)
    token_top20_click_increase = token_top_increase(token_compare_all, metric="click", n=20)
    token_top20_click_decrease = token_top_decrease(token_compare_all, metric="click", n=20)

    tokens_new = tokens_new_top(token_compare_all, n=20)
    tokens_lost = tokens_lost_top(token_compare_all, n=20)

    vocab = vocab_stats(token_compare_all)

    # ---------- route: load ----------
    if route_path is None:
        candidates = _list_route_candidates(limit=20)
        _print_candidates(candidates, filename_contains=ROUTE_FILENAME_CONTAINS)
        if not candidates:
            raise ValueError("経路ファイル候補が見つからないため、--route-path を指定してください。")
        print("")
        i = _prompt_index("経路ファイルの番号: ", len(candidates))
        route_path = candidates[i - 1].path

    if not route_path.exists():
        raise FileNotFoundError(f"--route-path が見つかりません: {route_path}")

    route_raw = load_route_df(route_path, account_id=account_id)
    route_prev_agg = aggregate_route_by_period(route_raw, start=period_a_start, end=period_a_end).rename(columns={"imp": "imp", "click": "click"})
    route_post_agg = aggregate_route_by_period(route_raw, start=period_b_start, end=period_b_end).rename(columns={"imp": "imp", "click": "click"})

    route_totals_prev = route_totals_from_raw(route_raw, start=period_a_start, end=period_a_end)
    route_totals_post = route_totals_from_raw(route_raw, start=period_b_start, end=period_b_end)

    route_compare_all = build_route_comparison(route_prev_agg, route_post_agg)

    # route master join
    # - ファイル名揺れ（route_master.csv / 経路マスタ.csv）を吸収
    # - 結合のマッチ件数をログ出力（マッチ0は桁落ち等の不具合に気づけるよう警告）
    route_master_candidates = [
        data_dir / "master" / "route_master.csv",
        data_dir / "master" / "経路マスタ.csv",
    ]
    route_master_path = next((p for p in route_master_candidates if p.exists()), route_master_candidates[0])
    if route_master_path.exists():
        route_master = load_route_master(route_master_path)
        route_compare_all = join_route_master(route_compare_all, route_master)
        matched = int((route_compare_all["publisher_channel_name"] != "不明").sum())
        total = int(len(route_compare_all))
        print(f"[INFO] route master: {route_master_path} / matched {matched}/{total}")
        if total > 0 and matched == 0:
            print(
                "[WARN] route master join matched 0 rows. "
                "ID列がfloat化（指数表記/桁落ち）していないか、data-dir参照先が正しいか確認してください。"
            )
    else:
        # マスタ無しでも動かす（サマリにはパスを出す）
        route_compare_all["publisher_channel_name"] = "不明"
        route_compare_all["traffic_source"] = "不明"
        print(f"[WARN] route master not found. looked for: {', '.join(str(p) for p in route_master_candidates)}")

    route_top20_imp_increase = route_top_increase(route_compare_all, metric="imp", n=20)
    route_top20_imp_decrease = route_top_decrease(route_compare_all, metric="imp", n=20)
    route_top20_click_increase = route_top_increase(route_compare_all, metric="click", n=20)
    route_top20_click_decrease = route_top_decrease(route_compare_all, metric="click", n=20)

    # ---------- write outputs (overwrite) ----------
    out_token_all = output_dir / "token_comparison_all.csv"
    out_token_top_imp_increase = output_dir / "token_top20_imp_increase.csv"
    out_token_top_imp_decrease = output_dir / "token_top20_imp_decrease.csv"
    out_token_top_click_increase = output_dir / "token_top20_click_increase.csv"
    out_token_top_click_decrease = output_dir / "token_top20_click_decrease.csv"
    out_tokens_new = output_dir / "tokens_new_top20.csv"
    out_tokens_lost = output_dir / "tokens_lost_top20.csv"

    out_route_all = output_dir / "route_comparison_all.csv"
    out_route_top_imp_increase = output_dir / "route_top20_imp_increase.csv"
    out_route_top_imp_decrease = output_dir / "route_top20_imp_decrease.csv"
    out_route_top_click_increase = output_dir / "route_top20_click_increase.csv"
    out_route_top_click_decrease = output_dir / "route_top20_click_decrease.csv"

    token_compare_all.to_csv(out_token_all, index=False, encoding="utf-8-sig")
    token_top20_imp_increase.to_csv(out_token_top_imp_increase, index=False, encoding="utf-8-sig")
    token_top20_imp_decrease.to_csv(out_token_top_imp_decrease, index=False, encoding="utf-8-sig")
    token_top20_click_increase.to_csv(out_token_top_click_increase, index=False, encoding="utf-8-sig")
    token_top20_click_decrease.to_csv(out_token_top_click_decrease, index=False, encoding="utf-8-sig")
    tokens_new.to_csv(out_tokens_new, index=False, encoding="utf-8-sig")
    tokens_lost.to_csv(out_tokens_lost, index=False, encoding="utf-8-sig")

    route_compare_all.to_csv(out_route_all, index=False, encoding="utf-8-sig")
    route_top20_imp_increase.to_csv(out_route_top_imp_increase, index=False, encoding="utf-8-sig")
    route_top20_imp_decrease.to_csv(out_route_top_imp_decrease, index=False, encoding="utf-8-sig")
    route_top20_click_increase.to_csv(out_route_top_click_increase, index=False, encoding="utf-8-sig")
    route_top20_click_decrease.to_csv(out_route_top_click_decrease, index=False, encoding="utf-8-sig")

    # ---------- summary markdown ----------
    summary_path = output_dir / "summary_report.md"
    output_files = [
        summary_path,
        out_token_all,
        out_token_top_imp_increase,
        out_token_top_imp_decrease,
        out_token_top_click_increase,
        out_token_top_click_decrease,
        out_tokens_new,
        out_tokens_lost,
        out_route_all,
        out_route_top_imp_increase,
        out_route_top_imp_decrease,
        out_route_top_click_increase,
        out_route_top_click_decrease,
    ]

    md = build_summary_markdown(
        account_id=account_id,
        keyword_prev_files=keyword_prev_files,
        keyword_post_files=keyword_post_files,
        route_path=route_path,
        period_a_start=period_a_start,
        period_a_end=period_a_end,
        period_b_start=period_b_start,
        period_b_end=period_b_end,
        route_master_path=route_master_path,
        keyword_totals_prev=kw_totals_prev,
        keyword_totals_post=kw_totals_post,
        route_totals_prev=route_totals_prev,
        route_totals_post=route_totals_post,
        token_vocab=vocab,
        token_imp_increase_top=token_top20_imp_increase,
        token_imp_decrease_top=token_top20_imp_decrease,
        token_click_increase_top=token_top20_click_increase,
        token_click_decrease_top=token_top20_click_decrease,
        tokens_new_top=tokens_new,
        tokens_lost_top=tokens_lost,
        route_imp_increase_top=route_top20_imp_increase,
        route_imp_decrease_top=route_top20_imp_decrease,
        route_click_increase_top=route_top20_click_increase,
        route_click_decrease_top=route_top20_click_decrease,
        output_dir=output_dir,
        output_files=output_files,
    )
    summary_path.write_text(md, encoding="utf-8")

    print("[OK] 分析が完了しました。")
    print(f"- 出力先: {output_dir}")
    print(f"- サマリ: {summary_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="keyword_route_diff")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pick = sub.add_parser("pick-keyword-files", help="Downloadsから前/後キーワードファイルを選んで配置")
    p_pick.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p_pick.add_argument("--limit", type=int, default=20)
    p_pick.set_defaults(func=cmd_pick_keyword_files)

    p_analyze = sub.add_parser("analyze", help="前/後キーワード + 経路日次から差分を出力")
    p_analyze.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    p_analyze.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    p_analyze.add_argument("--account-id", required=True)
    p_analyze.add_argument("--route-path", type=Path, required=False, default=None)
    p_analyze.add_argument("--period-a-start", required=True)
    p_analyze.add_argument("--period-a-end", required=True)
    p_analyze.add_argument("--period-b-start", required=True)
    p_analyze.add_argument("--period-b-end", required=True)
    p_analyze.set_defaults(func=cmd_analyze)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())

