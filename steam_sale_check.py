#!/usr/bin/env python3
"""Steamセール価格チェッカー

Steamストアの公開API（appdetails）で、指定したゲームの現在の円価格と
割引率を取得して表示する。APIキー不要。

使い方:
  python3 steam_sale_check.py                 # watchlist.txt の全件をチェック
  python3 steam_sale_check.py 5279840 2379780 # App IDを直接指定
  python3 steam_sale_check.py --sale-only     # セール中のものだけ表示
"""
import argparse
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_WATCHLIST = os.path.join(HERE, "watchlist.txt")


def load_watchlist(path):
    ids = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            ids.append(line.split()[0])
    return ids


def fetch_app(appid):
    url = (f"https://store.steampowered.com/api/appdetails?appids={appid}"
           "&cc=jp&l=japanese&filters=basic,price_overview")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    entry = data.get(str(appid), {})
    if not entry.get("success"):
        return None
    return entry["data"]


def fmt_yen(v):
    # Steam APIの価格は最小単位（円の1/100）で返るので100で割る
    return f"¥{v // 100:,}"


def main():
    ap = argparse.ArgumentParser(description="Steamセール価格チェック")
    ap.add_argument("appids", nargs="*", help="App ID（省略時は watchlist.txt を使用）")
    ap.add_argument("--sale-only", action="store_true", help="セール中のみ表示")
    ap.add_argument("--watchlist", default=DEFAULT_WATCHLIST)
    args = ap.parse_args()

    appids = args.appids or load_watchlist(args.watchlist)
    print(f"{len(appids)}件をチェックします…\n")
    sale_count = 0
    for appid in appids:
        try:
            d = fetch_app(appid)
        except Exception as e:
            print(f"[{appid}] 取得失敗: {e}")
            continue
        if d is None:
            print(f"[{appid}] データなし（配信終了など）")
            continue
        name = d.get("name", appid)
        if d.get("is_free"):
            line = f"{name}: 無料"
            on_sale = False
        else:
            p = d.get("price_overview")
            if not p:
                line = f"{name}: 価格情報なし"
                on_sale = False
            else:
                disc = p.get("discount_percent", 0)
                on_sale = disc > 0
                if on_sale:
                    line = (f"{name}: {fmt_yen(p['final'])} "
                            f"（{disc}%オフ、通常 {fmt_yen(p['initial'])}）")
                else:
                    line = f"{name}: {fmt_yen(p['final'])}"
        if on_sale:
            sale_count += 1
        if args.sale_only and not on_sale:
            continue
        print(("★ セール中 " if on_sale else "  ") + line)
        time.sleep(0.4)  # ストアAPIへの負荷を抑える
    print(f"\nセール中: {sale_count}件 / {len(appids)}件")


if __name__ == "__main__":
    main()
