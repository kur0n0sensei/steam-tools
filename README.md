# steam-tools

Steamのゲーム価格チェック用ツール集（Claude Codeで作成）。

- `steam_deals.py` — watchlist.txtのゲームの現在価格を取得し、price_history.jsonに記録。セール開始・値下がり・セール終了・値上がりを検出して表示する
- `steam_sale_check.py` — watchlistの現在価格と割引率を一覧表示する
- `steam_library.py` — 保存済みライブラリ一覧を分析する
- `watchlist.txt` — チェック対象のゲーム（app IDとタイトル）
- `price_history.json` — 価格の記録（steam_deals.pyが自動で追記）
