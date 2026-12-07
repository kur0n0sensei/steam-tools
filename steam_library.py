#!/usr/bin/env python3
"""Steamライブラリ分析ツール

保存済みのライブラリ一覧（~/workspace/user/steam-library.md、プレイ時間順）を読み込んで、
件数・上位タイトル・時間メモ付きタイトルなどを集計して表示する。

任意: 環境変数 STEAM_API_KEY と STEAM_ID64 があれば Steam Web API から
プレイ時間つきの最新データを取得して分析する（--fetch）。
"""
import argparse
import json
import os
import re
import sys
import urllib.request

DEFAULT_LIBRARY = os.path.expanduser("~/workspace/user/steam-library.md")


def parse_library(path):
    titles = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("- "):
                titles.append(line[2:].strip())
    return titles


def analyze_file(path):
    titles = parse_library(path)
    print(f"所持タイトル数: {len(titles)}")
    print()
    print("■ プレイ時間順 上位20（保存リストの並び順）")
    for i, t in enumerate(titles[:20], 1):
        print(f"{i:>2}. {t}")
    print()
    noted = [(t, re.search(r"（(.+?)）", t).group(1))
             for t in titles if re.search(r"（.+?）", t)]
    if noted:
        print("■ メモ付きタイトル")
        for t, note in noted:
            name = t.split("（")[0]
            print(f"- {name}: {note}")
        print()
    print("■ 最後の5件（プレイ時間 最少側）")
    for t in titles[-5:]:
        print(f"- {t}")


def fetch_api(key, steamid):
    url = ("https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
           f"?key={key}&steamid={steamid}&include_appinfo=1&include_played_free_games=1&format=json")
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.load(r)
    games = data.get("response", {}).get("games", [])
    games.sort(key=lambda g: g.get("playtime_forever", 0), reverse=True)
    total_h = sum(g.get("playtime_forever", 0) for g in games) / 60
    print(f"所持タイトル数: {len(games)}")
    print(f"総プレイ時間: {total_h:,.0f}時間")
    print()
    print("■ プレイ時間 上位20")
    for i, g in enumerate(games[:20], 1):
        h = g.get("playtime_forever", 0) / 60
        print(f"{i:>2}. {g['name']} — {h:,.1f}時間")
    unplayed = [g for g in games if g.get("playtime_forever", 0) == 0]
    print()
    print(f"■ 未プレイ（積みゲー）: {len(unplayed)}件")
    for g in unplayed[:30]:
        print(f"- {g['name']}")


def main():
    ap = argparse.ArgumentParser(description="Steamライブラリ分析")
    ap.add_argument("--file", default=DEFAULT_LIBRARY, help="ライブラリ一覧ファイル")
    ap.add_argument("--fetch", action="store_true", help="Steam Web APIから最新データを取得（STEAM_API_KEY / STEAM_ID64 が必要）")
    args = ap.parse_args()
    if args.fetch:
        key = os.environ.get("STEAM_API_KEY")
        sid = os.environ.get("STEAM_ID64")
        if not key or not sid:
            print("STEAM_API_KEY と STEAM_ID64 を環境変数に設定してください。", file=sys.stderr)
            sys.exit(1)
        fetch_api(key, sid)
    else:
        analyze_file(args.file)


if __name__ == "__main__":
    main()
