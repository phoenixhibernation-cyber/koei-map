#!/usr/bin/env python3
"""トップ（index.html）の「JS が無くても読める中身」を、今のデータから書き直す。

使い方:
  python3 scripts/build_home.py               # 今日（日本時間）で作る
  python3 scripts/build_home.py --today 2026-12-05

- index.html の <!-- home:start --> 〜 <!-- home:end --> の間だけを書き換える（ほかは触らない）
- 中身：h1・ひとこと・よく使うページへのリンク・いまの募集の数（都県ごと・運営元ごと）・締め切りが近い募集・
  先着順の募集・これからの募集・運営元ごとの募集の時期
- sitemap.xml のトップ（/）の lastmod を、中身が変わったときだけ今日にする
- 月・木の自動更新（scripts/build_all.py の最後）で毎回呼ばれる。手で直した中身は次の更新で消えるので、直すならこのファイルを直す
"""
from __future__ import annotations
import argparse, datetime, html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
SITEMAP = ROOT / "sitemap.xml"
START = "<!-- home:start"
END = "<!-- home:end -->"
PREFS = ["東京都", "神奈川県", "埼玉県", "千葉県"]
KINDS = ["都営", "県営", "市営", "公社", "UR"]
# 正しい表記のひとこと（SEOとLLMOの基礎.md「3. 正しい表記」）。1文字も変えない
HITOKOTO = "都営・県営・市営・公社・URの募集を、地図とカレンダーでまとめて探せる無料のサイトです。いまは東京都・神奈川県・埼玉県・千葉県が対象です。"
WD = "月火水木金土日"


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def jdate(iso: str, wd: bool = False) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d.month}月{d.day}日" + (f"（{WD[d.weekday()]}）" if wd else "")


def safe_url(u: str) -> str:
    return u if re.match(r"^https?://", u or "") else ""


def today_jst() -> datetime.date:
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).date()


def round_status(r: dict, today: str) -> str:
    """js/app.js の roundStatus と同じ決め方"""
    if r.get("anytime"):
        return "anytime"
    if r.get("apply_from") and r.get("apply_to"):
        if today < r["apply_from"]:
            return "upcoming"
        if today <= r["apply_to"]:
            return "open"
        return "closed"
    return "upcoming"


def build_section(listings: dict, rounds: dict, today: datetime.date) -> str:
    t = today.isoformat()
    ops = rounds["operators"]
    rs = rounds["rounds"]
    rby = {r["id"]: r for r in rs}
    items = listings["items"]

    # いま申し込める住まい（地図の「今申し込める」と同じ数え方）
    def is_now(it):
        r = rby.get(it.get("round_id"))
        return round_status(r, t) in ("open", "anytime") if r else True
    now_items = [it for it in items if is_now(it)]
    by_pref = {p: 0 for p in PREFS}
    by_op: dict[str, int] = {}
    for it in now_items:
        if it.get("pref") in by_pref:
            by_pref[it["pref"]] += 1
        by_op[it["operator"]] = by_op.get(it["operator"], 0) + 1
    op_order = sorted(ops, key=lambda k: (KINDS.index(ops[k]["label"]) if ops[k]["label"] in KINDS else 9, PREFS.index(ops[k]["pref"]) if ops[k].get("pref") in PREFS else 9))
    count_of = lambda rid: sum(1 for it in items if it.get("round_id") == rid)

    is_range = lambda r: bool(re.search(r"随時|常時", r.get("label", "")))
    open_fixed = sorted([r for r in rs if round_status(r, t) == "open" and not is_range(r)], key=lambda r: r["apply_to"])
    anytime = [r for r in rs if round_status(r, t) == "anytime" or (is_range(r) and round_status(r, t) == "open")]
    upcoming = [r for r in rs if round_status(r, t) == "upcoming" and not r.get("anytime")]
    def when_key(r):
        if r.get("apply_from"):
            return r["apply_from"]
        m = re.search(r"(\d{4})年(\d{1,2})月", r.get("expected") or r.get("label") or "")
        if m:
            return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-99"
        m = re.search(r"例年(\d{1,2})月", r.get("expected") or "")
        if m:  # 年が無いときは、今日より後で一番近いその月
            mo = int(m.group(1)); y = today.year + (1 if mo < today.month else 0)
            return f"{y:04d}-{mo:02d}-99"
        return "9999"
    upcoming.sort(key=lambda r: (when_key(r), r.get("label", "")))

    def link(r, text=None):
        u = safe_url(r.get("url"))
        name = esc(text or r.get("label"))
        return f'<a href="{esc(u)}" target="_blank" rel="noopener">{name}</a>' if u else name

    h = [f'{START}（scripts/build_home.py が月・木のデータ更新のたびに書き直す。手で直さない） -->',
         '<section class="home" aria-labelledby="homeTitle">',
         '  <h1 id="homeTitle">カチトリ住まい<span class="visually-hidden">｜</span><span class="h1-sub">公営住宅・URの募集を地図とカレンダーで</span></h1>',
         f'  <p class="home-lead">{HITOKOTO}</p>',
         '  <nav class="home-links" aria-label="よく使うページ">',
         '    <a href="/#calendar">募集の予定（1年の早見表）</a>',
         '    <a href="/guide/toei-moushikomi.html">申し込みの準備ガイド（都営住宅の申し込み方）</a>',
         '    <a href="/bairitsu/">都営住宅の前回の倍率（区・市ごと）</a>',
         '  </nav>',
         f'  <h2>いまの募集のまとめ（{jdate(t)} 時点）</h2>',
         f'  <p>今申し込める住まいは <b>{len(now_items):,}件</b> です。都県ごとの数は次のとおりです。</p>',
         '  <table class="home-tbl"><thead><tr><th>都県</th><th class="num">今申し込める</th></tr></thead><tbody>']
    h += [f'    <tr><td>{esc(p)}</td><td class="num">{by_pref[p]:,}件</td></tr>' for p in PREFS]
    h += ['  </tbody></table>',
          '  <table class="home-tbl"><thead><tr><th>運営元</th><th class="num">今申し込める</th></tr></thead><tbody>']
    h += [f'    <tr><td>{esc(ops[k]["long"])}</td><td class="num">{by_op.get(k, 0):,}件</td></tr>' for k in op_order]
    h += ['  </tbody></table>',
          '  <p class="hint">0件の運営元は、いま募集をしていない時期です。次の時期は下の「運営元ごとの募集の時期」で見られます。</p>',
          '  <h2>締め切りが近い募集</h2>']
    if open_fixed:
        h.append('  <ul class="home-rounds">')
        for r in open_fixed[:6]:
            n = count_of(r["id"])
            h.append(f'    <li>{link(r)}<span>締め切り {jdate(r["apply_to"], True)}{f"・{n}件" if n else ""}</span></li>')
        h.append('  </ul>')
    else:
        h.append('  <p>いま、締め切りのある募集はありません。先着順の募集と、これからの募集を見てください。</p>')
    if anytime:
        h += ['  <h2>先着順で申し込める募集</h2>', '  <ul class="home-rounds">']
        for r in anytime:
            to = f'受付 {jdate(r["apply_to"])}まで' if r.get("apply_to") and not r.get("anytime") else "いつでも"
            h.append(f'    <li>{link(r)}<span>{to}</span></li>')
        h.append('  </ul>')
    if upcoming:
        h += ['  <h2>これからの募集</h2>', '  <ul class="home-rounds">']
        for r in upcoming[:6]:
            when = f'申込 {jdate(r["apply_from"])}〜{jdate(r["apply_to"])}' if r.get("apply_from") and r.get("apply_to") else f'予定 {r.get("expected") or "公式の発表待ち"}'
            h.append(f'    <li>{link(r)}<span>{esc(when)}</span></li>')
        h.append('  </ul>')
    h += ['  <h2>運営元ごとの募集の時期</h2>',
          '  <p>定期の募集は、運営元ごとに毎年だいたい同じ月にあります。日にちは回ごとに変わるので、公式ページで確かめてください。</p>',
          '  <div class="home-tbl-wrap"><table class="home-tbl"><thead><tr><th>運営元</th><th>定期の募集</th><th>先着順</th></tr></thead><tbody>']
    for k in op_order:
        o = ops[k]; s = o.get("schedule") or {}
        months = "・".join(f"{m}月" for m in s.get("months") or [])
        fixed = (esc(months) + (f'<small>{esc(s["days"])}</small>' if s.get("days") else "")) if months else "なし"
        any_ = s.get("anytime_note") or ("あり" if s.get("anytime") else "なし")
        u = safe_url(o.get("url"))
        name = f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(o["long"])}</a>' if u else esc(o["long"])
        h.append(f'    <tr><td>{name}</td><td>{fixed}</td><td>{esc(any_)}</td></tr>')
    h += ['  </tbody></table></div>',
          f'  <p class="hint">出どころ：各運営元の公式ページ（運営元の名前のリンク先）。月曜と木曜の朝に自動で読み取って、このまとめも作り直しています（最終更新 {jdate(listings.get("generated_at") or t)}）。申し込みは、それぞれの公式ページで行ってください。</p>',
          '</section>',
          END]
    return "\n".join(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default="")
    a = ap.parse_args()
    today = datetime.date.fromisoformat(a.today) if a.today else today_jst()
    listings = json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8"))
    rounds = json.loads((ROOT / "data" / "rounds.json").read_text(encoding="utf-8"))
    sec = build_section(listings, rounds, today)

    src = INDEX.read_text(encoding="utf-8")
    i, j = src.find(START), src.find(END)
    if i < 0 or j < 0 or j < i:
        sys.exit("index.html に home:start / home:end の印がありません")
    # 印の前の字下げをそろえる
    line_start = src.rfind("\n", 0, i) + 1
    indent = src[line_start:i]
    new = src[:i] + sec.replace("\n", "\n" + indent) + src[j + len(END):]
    if new == src:
        print("トップの中身：変わりなし")
        return
    INDEX.write_text(new, encoding="utf-8")
    print("トップの中身を書き直しました")
    # sitemap の / の lastmod を今日に
    if SITEMAP.exists():
        sm = SITEMAP.read_text(encoding="utf-8")
        sm2 = re.sub(r"(<loc>https://sumai\.kachitori\.com/</loc>\s*<lastmod>)[^<]*(</lastmod>)", rf"\g<1>{today.isoformat()}\g<2>", sm, count=1)
        if sm2 != sm:
            SITEMAP.write_text(sm2, encoding="utf-8")
            print("sitemap.xml の / の lastmod:", today.isoformat())


if __name__ == "__main__":
    main()
