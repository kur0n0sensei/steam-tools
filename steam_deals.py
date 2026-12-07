#!/usr/bin/env python3
"""Steamセール価格ウォッチャー（履歴つき）

watchlist.txt のゲームについて、Steamストアの公開API（appdetails）から
現在の円価格と割引率を取得し、price_history.json に日時つきスナップショット
として追記保存する。前回のスナップショットと比較して、値下がり・セール開始
などの変化を表示する。APIキー不要・標準ライブラリのみ。

使い方:
  python3 steam_deals.py
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
WATCHLIST = os.path.join(HERE, "watchlist.txt")
HISTORY = os.path.join(HERE, "price_history.json")
API_URL = ("https://store.steampowered.com/api/appdetails?appids={appid}"
           "&cc=jp&l=japanese&filters=basic,price_overview")
REQUEST_INTERVAL = 0.4  # 秒


def load_watchlist(path):
    """[(appid, メモ), ...] を返す。空行と # で始まる行は無視。"""
    items = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(maxsplit=1)
            appid = parts[0]
            if not appid.isdigit():
                print(f"警告: App IDとして解釈できない行をスキップ: {line}", file=sys.stderr)
                continue
            items.append((appid, parts[1] if len(parts) > 1 else ""))
    return items


def fetch_app(appid):
    url = API_URL.format(appid=appid)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    entry = (data or {}).get(str(appid)) or {}
    if not entry.get("success"):
        return None
    return entry.get("data") or {}


def build_record(appid, memo, data):
    """APIレスポンスからスナップショット用の1件分を作る。"""
    rec = {"appid": appid, "memo": memo, "name": memo or appid,
           "status": "ok", "is_free": False,
           "initial": None, "final": None, "discount": 0}
    if data is None:
        rec["status"] = "not_found"  # 地域制限・未発売・ID誤りなど
        return rec
    rec["name"] = data.get("name") or rec["name"]
    rec["is_free"] = bool(data.get("is_free"))
    po = data.get("price_overview")
    if po:
        # 価格は最小単位（円の1/100）で返るので100で割って円にする
        rec["initial"] = po.get("initial", 0) // 100
        rec["final"] = po.get("final", 0) // 100
        rec["discount"] = po.get("discount_percent", 0) or 0
    elif not rec["is_free"]:
        rec["status"] = "no_price"  # 未発売・価格未設定など
    return rec


def load_history(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError) as e:
        # 壊れた履歴を上書きで失わないよう、退避してから新規作成する
        backup = path + ".broken-" + datetime.now().strftime("%Y%m%d%H%M%S")
        os.replace(path, backup)
        print(f"警告: 履歴ファイルを読めなかったため {backup} に退避しました ({e})",
              file=sys.stderr)
        return []


def save_history(path, history):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)  # 書き込み途中で落ちても既存の履歴を壊さない


def yen(v):
    return "-" if v is None else f"¥{v:,}"


def price_label(rec):
    if rec["status"] == "not_found":
        return "取得できず（ストア情報なし）"
    if rec["is_free"] and rec["final"] is None:
        return "無料"
    if rec["final"] is None:
        return "価格未設定"
    if rec["discount"] > 0:
        return f"{yen(rec['final'])}（-{rec['discount']}%／通常 {yen(rec['initial'])}）"
    return yen(rec["final"])


def compare(prev, cur):
    """前回→今回の変化を説明する文字列のリストを返す。"""
    changes = []
    if prev is None:
        return ["新規追加（前回データなし）"]
    pf, cf = prev.get("final"), cur["final"]
    pd, cd = prev.get("discount", 0) or 0, cur["discount"]

    if pd == 0 and cd > 0:
        changes.append(f"🔥 セール開始！ -{cd}%")
    elif pd > 0 and cd == 0:
        changes.append(f"セール終了（-{pd}% → 通常価格）")
    elif pd > 0 and cd > 0 and pd != cd:
        changes.append(f"割引率変更 -{pd}% → -{cd}%")

    if pf is not None and cf is not None and pf != cf:
        diff = cf - pf
        if diff < 0:
            changes.append(f"⬇ 値下がり {yen(pf)} → {yen(cf)}（{yen(-diff)}安）")
        else:
            changes.append(f"⬆ 値上がり {yen(pf)} → {yen(cf)}（{yen(diff)}高）")
    elif pf is None and cf is not None:
        changes.append(f"価格が取得できるようになりました: {yen(cf)}")
    elif pf is not None and cf is None:
        changes.append("価格が取得できなくなりました")
    return changes


def main():
    if not os.path.exists(WATCHLIST):
        sys.exit(f"エラー: {WATCHLIST} が見つかりません")
    items = load_watchlist(WATCHLIST)
    if not items:
        sys.exit("エラー: watchlist.txt にApp IDがありません")

    history = load_history(HISTORY)
    prev_snap = history[-1] if history else None
    prev_by_id = {r["appid"]: r for r in prev_snap["items"]} if prev_snap else {}

    now = datetime.now().astimezone()
    print(f"{len(items)}件の価格を取得します…\n")

    records, errors = [], []
    for i, (appid, memo) in enumerate(items):
        if i > 0:
            time.sleep(REQUEST_INTERVAL)
        try:
            data = fetch_app(appid)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
            errors.append((appid, memo, str(e)))
            print(f"  [{appid}] {memo or ''} … 通信エラー: {e}")
            continue
        rec = build_record(appid, memo, data)
        records.append(rec)
        print(f"  [{appid}] {rec['name']} … {price_label(rec)}")

    if not records:
        sys.exit("\nエラー: 1件も取得できなかったため、履歴は保存しませんでした")

    history.append({"timestamp": now.isoformat(timespec="seconds"), "items": records})
    save_history(HISTORY, history)

    # ---- セール中一覧 ----
    print("\n" + "=" * 60)
    print("■ セール中一覧")
    print("=" * 60)
    on_sale = sorted((r for r in records if r["discount"] > 0),
                     key=lambda r: -r["discount"])
    if on_sale:
        for r in on_sale:
            print(f"  -{r['discount']:>2}%  {yen(r['final']):>9}"
                  f"（通常 {yen(r['initial'])}）  {r['name']}")
    else:
        print("  現在セール中のゲームはありません")

    # ---- 前回からの変化 ----
    print("\n" + "=" * 60)
    if prev_snap:
        print(f"■ 前回からの変化（前回: {prev_snap['timestamp']}）")
    else:
        print("■ 前回からの変化")
    print("=" * 60)
    if not prev_snap:
        print("  初回実行のため比較対象がありません（次回以降に変化を表示します）")
    else:
        any_change = False
        for r in records:
            prev = prev_by_id.get(r["appid"])
            ch = compare(prev, r)
            if ch:
                any_change = True
                print(f"  {r['name']}")
                for c in ch:
                    print(f"      {c}")
        removed = set(prev_by_id) - {r["appid"] for r in records} - {e[0] for e in errors}
        for appid in sorted(removed):
            any_change = True
            print(f"  {prev_by_id[appid].get('name', appid)}")
            print("      ウォッチリストから削除されました")
        if not any_change:
            print("  変化はありません")

    if errors:
        print(f"\n※ {len(errors)}件は通信エラーで取得できませんでした: "
              + ", ".join(a for a, _, _ in errors))
    print(f"\n履歴を保存しました: {HISTORY}（スナップショット {len(history)}件）")


if __name__ == "__main__":
    main()
