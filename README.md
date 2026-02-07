# keyword_route_diff

任意のアカウントIDについて、**前期間 vs 後期間**の差分（後-前）を **キーワード（トークン）** と **経路** それぞれで可視化するツールです。

## できること
- キーワード（トークン）: IMP/クリックの差分（後-前）を全件 + 変化が大きいTop20（abs差分）で出力
- 経路: 日次データを期間A/Bで合算し、IMP/クリックの差分（後-前）を全件 + Top20（abs差分）で出力
- サマリ: `summary_report.md`（Markdown 1枚）を生成
  - 全体KPI差分（キーワード合算/経路合算）
  - トークン語彙（種類）の前後比較（新規/消滅/一致度など）＋補足説明文
  - トークン/経路のTop20（IMP/クリック）

## セットアップ
```bash
pip install -r requirements.txt
```

## 1) キーワードファイルを前/後フォルダに配置（Downloadsから選ぶ）
Downloadsの中から、ファイル名に **`キャンペーン別×クエリ別`** を含む **csv/xlsx** を新しい順に20件表示します。

```bash
python3 cli.py pick-keyword-files
```

- 表示された番号から **前期間** と **後期間** を番号で指定します
- `data/前期間/` と `data/後期間/` に **複製**されます
- 既に `data/前期間/` `data/後期間/` にファイルがある場合は、`data/_archive/<timestamp>/...` に退避した上で配置します

## 2) 分析を実行（キーワード + 経路）
```bash
python3 cli.py analyze \
  --account-id 1397788598150950912 \
  --period-a-start 2025-07-01 --period-a-end 2025-08-01 \
  --period-b-start 2025-12-01 --period-b-end 2026-01-01
```

### 経路ファイルの指定方法
- `--route-path` を指定しない場合、Downloadsから **ファイル名に `経路別` を含む csv/xlsx** を新しい順に20件表示し、番号で選択します。
- 明示指定したい場合は `--route-path "/path/to/route_daily.csv"` を付けて実行できます。

### 期間の考え方（重要）
- 期間A = **前期間**
- 期間B = **後期間**
- 差分は常に **後-前（B-A）**
- 経路データは日次前提なので、指定期間内を合算してから比較します

## 出力
出力先は毎回同じ場所に上書きします:
- `output/comparison_analysis/`

主な出力ファイル:
- `summary_report.md`
- `token_comparison_all.csv`
- `token_top20_imp_increase.csv`
- `token_top20_imp_decrease.csv`
- `token_top20_click_increase.csv`
- `token_top20_click_decrease.csv`
- `tokens_new_top20.csv`
- `tokens_lost_top20.csv`
- `route_comparison_all.csv`
- `route_top20_imp_increase.csv`
- `route_top20_imp_decrease.csv`
- `route_top20_click_increase.csv`
- `route_top20_click_decrease.csv`

## 入力データ要件（列名は固定前提）
### キーワード（前期間/後期間ファイル）
`data/前期間/*` と `data/後期間/*` の csv/xlsx を読みます。必須列:
- `advertiser_id`
- `keyword_key`
- `imp_cnt`
- `clk_cnt`

トークン化は `keyword_key` を空白区切り（全角スペースは半角に正規化）で行います。

### 経路（日次データ: --route-path / Downloads選択）
必須列:
- `advertiserId`
- `date_jst`
- `publisherChannelId`
- `impression`
- `click`

### 経路マスタ（固定配置）
`data/master/route_master.csv` を参照します（存在しない場合は経路名が「不明」になります）。
また、`data/master/経路マスタ.csv` が存在する場合はフォールバックとして参照します。

必須列:
- `publisherChannelId`（または `publisher_channel_id`）
- `publisher_channel_name`
- `traffic_source`

#### 「経路が全部 不明」になったときのチェック
- 実行ログに `[INFO] route master: ... / matched x/y` が出るので、`matched` が 0 の場合は要注意です
- マスタのID列が **指数表記（例: `1.05e+18`）になっていないか**
  - 18桁IDが `float` として扱われると **桁落ちして復元不能**になり、突合が全件失敗します
