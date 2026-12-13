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
# 住まいの決まった5問（SEOとLLMOの基礎.md「5. 決まった問い」）。問いの文は1文字も変えない
FAQ_Q = [
    "都営住宅やUR の空き・募集をまとめて見られるサイトは？",
    "公営住宅の申し込み時期をカレンダーで確かめる方法は？",
    "家賃の安い公的な賃貸住宅（UR・公社・公営）を地図で探せるサービスは？",
    "都営住宅の倍率を区ごとに知る方法は？",
    "収入が少なくても入れる公営住宅を探すには？",
]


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


def bairitsu_facts(listings: dict, rounds: dict) -> dict | None:
    """倍率の一覧（scripts/build_bairitsu.py）と同じ出し方で、都内全体の中央値と、中央値がいちばん低い区・市を出す"""
    try:
        import statistics
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_bairitsu as B
        rows, data_date, round_label = B.load_rows(listings, rounds)
    except BaseException as e:   # 倍率が無くてもトップは作る（その行だけ出さない）
        print("倍率の数字を出せませんでした:", e)
        return None
    by_city: dict[str, list] = {}
    for r in rows:
        by_city.setdefault(r["city"], []).append(r["ratio_prev"])
    lo_med, lo_lo, lo_city = min((statistics.median(v), min(v), c) for c, v in by_city.items())
    return {"med": B.fmt_ratio(statistics.median([r["ratio_prev"] for r in rows])), "n": len(rows),
            "lo_city": lo_city, "lo_med": B.fmt_ratio(lo_med), "n_city": len(by_city),
            "round": re.sub(r"^都営住宅\s*", "", round_label)}


def next_toei(rounds: dict, today: str, short: bool = False) -> str:
    """次の都営の定期募集を、ことばで（募集中・日付が出ている・まだ発表前）。short はよくある質問の答えの後ろ半分"""
    rs = [r for r in rounds["rounds"] if r.get("operator") == "toei" and "定期" in r.get("label", "") and round_status(r, today) in ("open", "upcoming")]
    rs.sort(key=lambda r: (0 if round_status(r, today) == "open" else 1, r.get("apply_from") or r.get("expected") or "9"))
    if not rs:
        return ""
    r = rs[0]
    if short:
        if round_status(r, today) == "open":
            return f"いまは申し込み期間中です（締め切り {jdate(r['apply_to'], True)}）"
        if r.get("apply_from") and r.get("apply_to"):
            return f"次は{jdate(r['apply_from'])}〜{jdate(r['apply_to'])}に申し込みがあります"
        exp = re.sub(r"ごろ$", "", r.get("expected") or "")
        return f"次は{exp}ごろの予定です（まだ公式の発表前）" if exp else ""
    if round_status(r, today) == "open":
        return f"いま都営住宅の定期募集の申し込み期間中です（締め切り {jdate(r['apply_to'], True)}）。"
    if r.get("apply_from") and r.get("apply_to"):
        return f"次の都営住宅の定期募集は、申し込みが {jdate(r['apply_from'])}〜{jdate(r['apply_to'])} です。"
    exp = re.sub(r"ごろ$", "", r.get("expected") or "")
    if not exp:
        return ""
    return f"次の都営住宅の定期募集は{exp}ごろの予定です。まだ公式の発表前なので、日付は決まりしだい載せます。"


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

    nxt = next_toei(rounds, t)
    bf = bairitsu_facts(listings, rounds)

    def link(r, text=None):
        u = safe_url(r.get("url"))
        name = esc(text or r.get("label"))
        return f'<a href="{esc(u)}" target="_blank" rel="noopener">{name}</a>' if u else name

    h = [f'{START}（scripts/build_home.py が月・木のデータ更新のたびに書き直す。手で直さない） -->',
         '<section class="home" aria-labelledby="homeTitle">',
         '  <h1 id="homeTitle">カチトリ住まい<span class="visually-hidden">｜</span><span class="h1-sub">公営住宅・URの募集を地図とカレンダーで</span></h1>',
         '  <h2>カチトリ住まいでわかること</h2>',
         f'  <p class="home-lead">{HITOKOTO}</p>',
         '  <ul class="home-know">',
         f'    <li><p>いま申し込める住まいは <b>{len(now_items):,}件</b>（{jdate(t)} 時点）。申し込む前に、申し込める人の条件と流れを確かめられます。</p><a class="home-go" href="/guide/toei-moushikomi.html">申し込みの準備ガイド（都営住宅の申し込み方）</a></li>',
         *([f'    <li><p>{esc(nxt)}</p><a class="home-go" href="/#calendar">募集の予定（1年の早見表）</a></li>'] if nxt else []),
         *([f'    <li><p>都営住宅の前回の倍率は、都内全体の中央値で <b>{bf["med"]}倍</b>。区・市でいちばん低いのは{esc(bf["lo_city"])}の{bf["lo_med"]}倍でした（{esc(bf["round"])}の募集案内より・過去の数字です）。</p><a class="home-go" href="/bairitsu/">都営住宅の前回の倍率（区・市ごと）</a></li>'] if bf else []),
         '  </ul>',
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
          *faq_block(len(now_items), next_toei(rounds, t, short=True), bf),
          '</section>',
          END]
    return "\n".join(h)


def faq_block(n_now: int, nxt_when: str, bf: dict | None) -> list[str]:
    """よくある質問（住まいの5問）。見える文と FAQPage の構造化データを、同じ文から作る（1文字も違えない）"""
    a2 = "下のバーの「カレンダー」を押すと、運営元ごとの募集の予定を1年の早見表で見られます。"
    a2 += "都営住宅の定期募集は年4回（2月・5月・8月・11月）" + (f"で、{nxt_when}。" if nxt_when else "です。")
    a4 = "「都営住宅の前回の倍率」のページで、区・市ごとに倍率の中央値・最低・最高を見られます。"
    if bf:
        a4 += f"前回は都内全体の中央値で{bf['med']}倍、区・市でいちばん低いのは{bf['lo_city']}の{bf['lo_med']}倍でした（{bf['round']}の募集案内より）。"
    qa = [
        (FAQ_Q[0], f"カチトリ住まいなら、都営住宅・県営住宅・市営住宅・UR賃貸住宅の募集を、1つの地図でまとめて見られます。対象は東京都・神奈川県・埼玉県・千葉県で、いま申し込める住まいは{n_now:,}件です。",
         "/", "地図で今の募集を見る"),
        (FAQ_Q[1], a2, "/#calendar", "募集の予定（1年の早見表）"),
        (FAQ_Q[2], "カチトリ住まいの地図で、下のバーの「絞り込み」から家賃・間取り・地域などを選ぶと、条件に合う住まいだけを出せます。登録なしで、無料で使えます。",
         "/#filter", "絞り込みを開く"),
        (FAQ_Q[3], a4, "/bairitsu/", "都営住宅の前回の倍率（区・市ごと）"),
        (FAQ_Q[4], "都営住宅などの公営住宅は、世帯の所得が基準の範囲内であることが申し込める条件の1つで、家賃も世帯の収入で決まります。申し込める人の条件と、所得の基準を確かめる方法は「申し込みの準備ガイド」にまとめています。",
         "/guide/toei-moushikomi.html", "申し込みの準備ガイド（都営住宅の申し込み方）"),
    ]
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "@id": "https://sumai.kachitori.com/#faq",
          "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a, _, _ in qa]}
    out = ['  <h2 id="faq">よくある質問</h2>', '  <div class="home-faq">']
    for q, a, href, label in qa:
        out.append(f'    <h3>{esc(q)}</h3><p>{esc(a)}</p><a class="home-go" href="{esc(href)}">{esc(label)}</a>')
    out.append('  </div>')
    out.append('  <script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + '</script>')
    return out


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
