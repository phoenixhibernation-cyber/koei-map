#!/usr/bin/env python3
"""IndexNow に、sitemap の全URLと /llms.txt を送る（Bing など IndexNow 対応の検索に「更新した」と知らせる）。

使い方（本番に出たあとに流す）:
  python3 scripts/indexnow.py            # 本番の sitemap.xml を読んで送る
  python3 scripts/indexnow.py --local    # 手元の sitemap.xml を読んで送る
  python3 scripts/indexnow.py --dry-run  # 送らずに、送るURLだけ出す
  python3 scripts/indexnow.py https://sumai.kachitori.com/ ...  # 直したページだけ送る（URLを並べる）

鍵はサイトの直下にある「32桁の16進数.txt」（中身＝ファイル名）。IndexNow の仕組み上、公開される鍵。
返ってきた HTTP の番号を出す（200/202 が受付。422 は鍵やURLの不一致、429 は送りすぎ）。
"""
import argparse, json, pathlib, re, sys, urllib.error, urllib.request
import xml.etree.ElementTree as ET

HOST = "sumai.kachitori.com"
BASE = f"https://{HOST}"
ENDPOINT = "https://api.indexnow.org/indexnow"
ROOT = pathlib.Path(__file__).resolve().parent.parent
EXTRA = [f"{BASE}/llms.txt"]


def find_key():
    keys = [p for p in ROOT.glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", p.stem)]
    if len(keys) != 1:
        sys.exit(f"鍵のファイルが1つに決まりません: {[p.name for p in keys]}")
    k = keys[0]
    if k.read_text(encoding="utf-8").strip() != k.stem:
        sys.exit(f"{k.name} の中身がファイル名と違います")
    return k.stem


def sitemap_urls(local):
    if local:
        data = (ROOT / "sitemap.xml").read_bytes()
    else:
        with urllib.request.urlopen(f"{BASE}/sitemap.xml", timeout=30) as r:
            data = r.read()
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    return [e.text.strip() for e in ET.fromstring(data).findall("s:url/s:loc", ns) if e.text]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("urls", nargs="*", help="送るURL（省略すると sitemap の全URLと /llms.txt）")
    a = ap.parse_args()
    key = find_key()
    urls = []
    for u in (a.urls or sitemap_urls(a.local) + EXTRA):
        if u.startswith(BASE + "/") or u == BASE:
            if u not in urls:
                urls.append(u)
    body = {"host": HOST, "key": key, "keyLocation": f"{BASE}/{key}.txt", "urlList": urls}
    print(f"送るURL: {len(urls)}件")
    if a.dry_run:
        print("\n".join(urls))
        return
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"HTTP {r.status}")
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
