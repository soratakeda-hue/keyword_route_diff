#!/bin/zsh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== 変化丸裸ツール（トークン×経路）==="
echo ""

echo "1) キーワード前後ファイルを選択します（Downloadsから候補20件）"
python3 "./cli.py" pick-keyword-files

echo ""
echo "2) 分析を実行します"
echo "アカウントID:"
read ACCOUNT_ID

echo "経路データCSVのフルパス（空欄ならDownloadsから選択）:"
read ROUTE_PATH

echo "期間A（前） start (YYYY-MM-DD):"
read A_START
echo "期間A（前） end   (YYYY-MM-DD) ※翌日を指定する半開区間:"
read A_END

echo "期間B（後） start (YYYY-MM-DD):"
read B_START
echo "期間B（後） end   (YYYY-MM-DD) ※翌日を指定する半開区間:"
read B_END

if [[ -n "${ROUTE_PATH}" ]]; then
  python3 "./cli.py" analyze \
    --account-id "$ACCOUNT_ID" \
    --route-path "$ROUTE_PATH" \
    --period-a-start "$A_START" --period-a-end "$A_END" \
    --period-b-start "$B_START" --period-b-end "$B_END"
else
  python3 "./cli.py" analyze \
    --account-id "$ACCOUNT_ID" \
    --period-a-start "$A_START" --period-a-end "$A_END" \
    --period-b-start "$B_START" --period-b-end "$B_END"
fi

echo ""
echo "出力先: $SCRIPT_DIR/output/comparison_analysis"
echo "サマリ: $SCRIPT_DIR/output/comparison_analysis/summary_report.md"
echo ""
echo "Enterで閉じます。"
read

