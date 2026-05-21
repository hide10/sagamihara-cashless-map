# Sagamihara Cashless Stores Map Data

相模原市キャッシュレスキャンペーン対象店舗を取得し、Google My Mapsに取り込めるCSVへ分割します。

## 生成方法

```bash
python3 scrape_stores.py
```

## 出力

- `data/stores_all.csv`: 全項目入りCSV
- `data/stores_all.json`: 後工程の座標付け用JSON
- `data/validation_report.json`: 件数・重複検証レポート
- `mymaps/layer_01_chuo_1.csv`
- `mymaps/layer_02_chuo_2.csv`
- `mymaps/layer_03_minami_1.csv`
- `mymaps/layer_04_minami_2.csv`
- `mymaps/layer_05_midori.csv`

## My Mapsへの取り込み

1. Google My Mapsで新しい地図を作る。
2. 各 `mymaps/layer_*.csv` を別レイヤーとしてインポートする。
3. 位置情報の列は `Address` を選ぶ。
4. マーカータイトルの列は `Name` を選ぶ。

My Mapsは1レイヤー2,000件までの制限があるため、中央区と南区は2ファイルに分割しています。

## Leaflet版の地図

町名単位の代表点を地図に置き、店舗リストをフィルタできます。店舗ごとの正確なピンではなく、各店舗の `Address` に含まれる町名の代表地点にまとまります。

```bash
python3 geocode_addresses.py
python3 build_leaflet_map.py
cd site
python3 -m http.server 8787 --bind 127.0.0.1
```

ブラウザで `http://127.0.0.1:8787/` を開きます。

店舗ごとの移動はリスト内の `Google Maps` リンクから、店名と住所をGoogle Maps検索に渡します。
