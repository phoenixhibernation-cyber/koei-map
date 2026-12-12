#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「前回の倍率」の静的ページを data/listings.json から作る（手書きの数字は入れない）。

使い方: python3 scripts/build_bairitsu.py
出るもの:
  bairitsu/index.html            都営・区市ごとの倍率一覧（当たりやすい順・高い順）と倍率の読み方
  bairitsu/<区市のローマ字>.html  区市ごとのページ（倍率のある団地が MIN_ROWS 件以上の区市だけ）
  sitemap.xml                    / と guide/*.html と bairitsu/*.html を載せ直す
数字の出どころは data/listings.json の ratio_prev（都営の募集案内に載っている「前回募集倍率」）。
データが更新されたら（月・木の自動更新のあと）このスクリプトを再実行する（build_all.py の最後で自動で呼ばれる）。
募集が終わると listings.json から都営の行が消えるので、倍率のある行は data/bairitsu_rows.json に控えておき、
listings.json に無いときは控えでページを作る（ページが消えないように）。
区・市ごとのページには、その区・市だけの事実（いま申し込める募集・倍率が低かった区分と間取り・近くの区・市）を足す（2026-12-08）。
sitemap.xml の lastmod は、ページの中身が変わったときだけ今日にする（変わらなければ前の日付のまま。版の ?v= だけの違いは数えない）。
23区のページには、倍率の表のあとに「区営・区立住宅」の欄を出す（2026-12-12）。中身は data/kuei.json（区の公式ページで確かめた呼び名・リンク・募集の時期と出どころ）。
"""
from __future__ import annotations
import json, html, pathlib, statistics, datetime, re, glob, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "bairitsu"
SITE = "https://sumai.kachitori.com"
MIN_ROWS = 5          # 区市ページを作る最少件数（少なすぎる区市は一覧の表にだけ出す）
TOP_N = 20            # 都内全体の「低い団地」「高い団地」の件数
GA_ID = "G-RQX3SMF3CR"
SNAP = ROOT / "data" / "bairitsu_rows.json"
SNAP_KEEP = ["name", "city", "category", "persons", "layout", "area_text", "rent_min", "units", "ratio_prev", "official_url", "round_id"]

# 近くの区・市（倍率ページのある区・市だけ。隣り合う区・市を先に、足りなければ近い区・市）。「近くの区・市の倍率」のリンクに使う
NEAR = {
    "足立区": ["葛飾区", "荒川区", "北区", "板橋区"], "荒川区": ["足立区", "北区", "墨田区", "葛飾区"],
    "江戸川区": ["葛飾区", "江東区", "墨田区", "足立区"], "葛飾区": ["足立区", "江戸川区", "墨田区", "荒川区"],
    "墨田区": ["江東区", "葛飾区", "荒川区", "江戸川区"], "江東区": ["墨田区", "江戸川区", "港区", "品川区"],
    "港区": ["品川区", "新宿区", "江東区", "大田区"], "品川区": ["大田区", "港区", "世田谷区", "江東区"],
    "大田区": ["品川区", "世田谷区", "港区"], "世田谷区": ["大田区", "杉並区", "調布市", "三鷹市", "品川区"],
    "新宿区": ["港区", "杉並区", "練馬区", "板橋区"], "杉並区": ["世田谷区", "練馬区", "三鷹市", "武蔵野市", "新宿区"],
    "練馬区": ["板橋区", "杉並区", "武蔵野市", "西東京市", "北区"], "板橋区": ["北区", "練馬区", "足立区", "新宿区"],
    "北区": ["板橋区", "足立区", "荒川区", "練馬区"],
    "八王子市": ["日野市", "町田市", "多摩市", "昭島市"], "立川市": ["昭島市", "日野市", "国立市", "国分寺市", "小平市"],
    "武蔵野市": ["三鷹市", "練馬区", "杉並区", "西東京市"], "三鷹市": ["武蔵野市", "調布市", "府中市", "世田谷区", "杉並区"],
    "府中市": ["調布市", "国分寺市", "国立市", "多摩市", "稲城市"], "昭島市": ["立川市", "日野市", "八王子市"],
    "調布市": ["府中市", "三鷹市", "世田谷区", "稲城市"], "町田市": ["八王子市", "多摩市", "稲城市"],
    "小平市": ["国分寺市", "立川市", "東村山市", "西東京市"], "日野市": ["八王子市", "立川市", "昭島市", "国立市", "多摩市"],
    "東村山市": ["小平市", "清瀬市", "東久留米市"], "国分寺市": ["小平市", "立川市", "国立市", "府中市"],
    "国立市": ["立川市", "国分寺市", "府中市", "日野市"], "清瀬市": ["東村山市", "東久留米市", "西東京市"],
    "東久留米市": ["清瀬市", "東村山市", "西東京市", "小平市", "練馬区"], "多摩市": ["八王子市", "日野市", "府中市", "稲城市", "町田市"],
    "稲城市": ["府中市", "調布市", "多摩市", "町田市"], "西東京市": ["練馬区", "武蔵野市", "小平市", "東久留米市"],
}

# 東京都の区市町村 → URL に使うローマ字
ROMAJI = {
    "千代田区": "chiyoda", "中央区": "chuo", "港区": "minato", "新宿区": "shinjuku", "文京区": "bunkyo", "台東区": "taito",
    "墨田区": "sumida", "江東区": "koto", "品川区": "shinagawa", "目黒区": "meguro", "大田区": "ota", "世田谷区": "setagaya",
    "渋谷区": "shibuya", "中野区": "nakano", "杉並区": "suginami", "豊島区": "toshima", "北区": "kita", "荒川区": "arakawa",
    "板橋区": "itabashi", "練馬区": "nerima", "足立区": "adachi", "葛飾区": "katsushika", "江戸川区": "edogawa",
    "八王子市": "hachioji", "立川市": "tachikawa", "武蔵野市": "musashino", "三鷹市": "mitaka", "青梅市": "ome", "府中市": "fuchu",
    "昭島市": "akishima", "調布市": "chofu", "町田市": "machida", "小金井市": "koganei", "小平市": "kodaira", "日野市": "hino",
    "東村山市": "higashimurayama", "国分寺市": "kokubunji", "国立市": "kunitachi", "福生市": "fussa", "狛江市": "komae",
    "東大和市": "higashiyamato", "清瀬市": "kiyose", "東久留米市": "higashikurume", "武蔵村山市": "musashimurayama",
    "多摩市": "tama", "稲城市": "inagi", "羽村市": "hamura", "あきる野市": "akiruno", "西東京市": "nishitokyo",
    "瑞穂町": "mizuho", "日の出町": "hinode", "檜原村": "hinohara", "奥多摩町": "okutama",
}

esc = html.escape


def fmt_ratio(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v)}"


def pill(v: float) -> str:
    cls = "r1" if v <= 3 else "r2" if v <= 10 else "r3"
    return f'<span class="ratio-pill {cls}">{fmt_ratio(v)}倍</span>'


def yen(n) -> str:
    return "—" if n is None else f"{n:,}"


def head(title: str, desc: str, path: str, extra_ld: str = "") -> str:
    url = SITE + path
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<script>/* 旧URL（github.io の写し）から同じページの新しいURLへ */if(/github\\.io$/.test(location.hostname))location.replace("https://sumai.kachitori.com"+location.pathname.replace(/^\\/koei-map/,"")+location.search+location.hash);</script>
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:site_name" content="カチトリ住まい">
<meta property="og:locale" content="ja_JP">
<meta name="theme-color" content="#ffffff">
<!-- Google アナリティクス（カチトリ住まい {GA_ID}）。window.gtag は画面のスクリプトより先に作る -->
<script>window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments);}};gtag('js',new Date());gtag('config','{GA_ID}');</script>
<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23234e8c'/%3E%3Cpath d='M16 7l-9 7.5V25h6.5v-6h5v6H25V14.5z' fill='white'/%3E%3C/svg%3E">
<link rel="stylesheet" href="/css/app.css?v={VER}">
<link rel="stylesheet" href="/css/article.css?v={VER}">
{extra_ld}</head>
<body class="article">
<div class="wrap">
  <header class="site-head">
    <a class="brand" href="/"><i aria-hidden="true"></i>カチトリ住まい</a>
    <a class="to-map" href="/">地図で募集を見る ›</a>
  </header>
"""


FOOT = """
  <footer class="site-foot">
    <p>カチトリ住まいは、都営・県営・市営・公社・UR の募集を地図とカレンダーでまとめて探せる非公式のサービスです。運営：カチトリ（<a href="https://kachitori.com/" target="_blank" rel="noopener">カチトリの履歴書</a>と同じ運営）<br>
    <a href="https://kachitori.com/company" target="_blank" rel="noopener">運営者情報</a>　<a href="https://kachitori.com/privacypolicy" target="_blank" rel="noopener">プライバシーポリシー</a>　<a href="https://kachitori.com/contact" target="_blank" rel="noopener">お問い合わせ</a></p>
  </footer>
</div>
<script src="/js/cards.js?v={VER}"></script>
</body>
</html>
"""


def cards_block(city: str) -> str:
    return f"""
    <section class="pick-sec">
      <p class="cards-h">落選したら、今すぐ入れる家<span class="pr">PR</span></p>
      <div class="cards pick-cards" data-kinds="ur,rent" data-pref="東京都" data-city="{esc(city)}"></div>
      <p class="hint">この枠には広告（PR）を含みます。リンク先で申し込みがあると、このサービスに紹介料が入ることがあります。UR のカードは UR都市機構の公式サイトへのリンクで、広告ではありません。</p>
    </section>"""


def line_block() -> str:
    # 2026-11-21 下書き：LINE の友だち追加をやめ、次の募集の時期の案内に置きかえた（本人「LINE はトゥーマッチ」）
    return '<p class="hint next-round">都営住宅の次の定期募集は、例年どおりなら2月上旬ごろです（日付は東京都の発表待ち）。始まる時期は<a href="/">地図</a>の「カレンダー」で確かめられます。</p>'


def sources_block(official_urls: list[str], data_date: str, round_label: str) -> str:
    lis = "".join(f'<li>東京都住宅供給公社「{esc(round_label)}」 <a href="{esc(u)}" target="_blank" rel="noopener">{esc(u)}</a></li>' for u in official_urls)
    return f"""
    <section class="sources">
      <h2>出どころ</h2>
      <ul>{lis}
        <li>倍率の数字は、上の募集の募集案内に載っている各住宅の「前回募集倍率」を、カチトリ住まいが読み取ったものです（データ {esc(data_date)} 時点）。読み取りの誤りがあるかもしれません。申し込む前に募集案内の原本で確かめてください。</li>
      </ul>
    </section>"""


def reading_block() -> str:
    return """
    <h2>倍率の読み方（3つだけ）</h2>
    <ol>
      <li><b>倍率＝申し込んだ人の数÷募集した戸数</b>。10倍なら、1戸に10人が申し込んだということです。1倍以下なら、申し込んだ人がほぼ全員当たった回です。</li>
      <li><b>「前回」の数字です</b>。同じ団地でも、募集のたびに倍率は変わります。次の募集で同じになるとは限りません。予想ではなく、過去の事実として見てください。</li>
      <li><b>同じ区でも団地で差が大きい</b>。区の中央値だけで決めず、団地ごとの表を見てください。</li>
    </ol>"""


def load_rows(data: dict, rounds: dict):
    """都営の倍率のある行・データの日付・募集の名前。listings.json に無ければ控え（data/bairitsu_rows.json）から。"""
    snap = json.loads(SNAP.read_text(encoding="utf-8")) if SNAP.exists() else {}
    cur = [r for r in data["items"] if r.get("operator") == "toei" and isinstance(r.get("ratio_prev"), (int, float)) and r["ratio_prev"] > 0]
    if cur:
        ids = sorted({r["round_id"] for r in cur})
        label = "・".join(rd["label"] for rd in rounds["rounds"] if rd["id"] in ids) or "都営住宅 定期募集"
        ent = {"data_date": data.get("generated_at") or datetime.date.today().isoformat(), "round_label": label,
               "rows": [{k: r.get(k) for k in SNAP_KEEP} for r in cur]}
        old = snap.get("toei", {})
        if old.get("rows") != ent["rows"] or old.get("round_label") != label:
            snap["toei"] = ent
            SNAP.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
        else:
            ent = old   # 中身が同じなら日付も前のまま
    elif "toei" in snap:
        ent = snap["toei"]
        print(f"toei: listings.json に倍率が無いので控え（{ent['data_date']} 時点・{len(ent['rows'])}件）で作る")
    else:
        sys.exit("都営の倍率が listings.json にも控えにもありません")
    return ent["rows"], ent["data_date"], ent["round_label"]


def jdate(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d.year}年{d.month}月{d.day}日"


def now_block(city: str, data: dict, rounds: dict, today: str) -> str:
    """その区・市で今申し込める募集（listings.json と rounds.json から。月・木の自動更新で作り直す）。"""
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_home import round_status
    ops = rounds["operators"]
    lis = []
    toei_open = False
    for rd in rounds["rounds"]:
        st = round_status(rd, today)
        if st not in ("open", "anytime"):
            continue
        n = sum(1 for it in data["items"] if it.get("round_id") == rd["id"] and it.get("pref") == "東京都" and it.get("city") == city)
        if not n:
            continue
        toei_open = toei_open or rd["operator"] == "toei"
        if st == "anytime":
            when = "先着順・いつでも申し込めます"
            if rd["operator"] == "ur":
                when += "（空き部屋の有無は UR の公式サイトで確かめます）"
        else:
            when = f"申し込みは {jdate(rd['apply_from'])}〜{jdate(rd['apply_to'])}"
        unit = "団地" if rd["operator"] == "ur" else "件"
        lis.append(f'<li><b>{esc(ops.get(rd["operator"], {}).get("long", rd["label"]).replace("（1都3県）", ""))}</b>：{esc(city)}に{n}{unit}。{esc(when)}。</li>')
    if not toei_open:
        nxt = [rd for rd in rounds["rounds"] if rd["operator"] == "toei" and round_status(rd, today) == "upcoming"]
        nxt.sort(key=lambda rd: rd.get("apply_from") or rd.get("expected") or "9")
        if nxt and nxt[0].get("apply_from"):
            tail = f"次の定期募集の申し込みは {jdate(nxt[0]['apply_from'])}〜{jdate(nxt[0]['apply_to'])} です。"
        elif nxt:
            tail = f"次の定期募集は{esc(nxt[0].get('expected') or '')}ごろの見込みです（例年の時期から。日付は東京都の発表待ち）。"
        else:
            tail = "次の定期募集は例年2月・5月・8月・11月の上旬ごろです（日付は東京都の発表待ち）。"
        lis.insert(0, f'<li><b>都営住宅</b>：いまは募集がありません。{tail}</li>')
    return f"""
    <section class="city-now">
      <h2>{esc(city)}でいま申し込める募集</h2>
      <ul>{"".join(lis)}</ul>
      <p class="hint">カチトリ住まいのデータ（{esc(data.get("generated_at") or today)} 時点・月曜と木曜の朝に更新）より。区営・市営の住宅など、このサイトで扱っていない募集は入っていません。</p>
    </section>"""


def low_sentence(city: str, rs: list) -> str:
    """その区・市で前回の倍率がいちばん低かった区分と間取りを、表から言い切る1文。"""
    def lowest(key):
        g: dict[str, list] = {}
        for r in rs:
            k = (r.get(key) or "").replace("住宅", "")
            if k:
                g.setdefault(k, []).append(r["ratio_prev"])
        if not g:
            return None, 0
        med, _, k, n = min((statistics.median(v), -len(v), k, len(v)) for k, v in g.items())
        num = f"{n}件・中央値 {fmt_ratio(med)}倍" if n > 1 else f"1件・{fmt_ratio(med)}倍"
        return f"「{esc(k)}」（{num}）", len(g)
    cat, ncat = lowest("category")
    lay, _ = lowest("layout")
    if not lay:
        return ""
    if ncat > 1:
        return f'<p class="city-low">{esc(city)}で前回の倍率がいちばん低かったのは、区分では{cat}、間取りでは{lay}でした。</p>'
    allcat = f"（区分はすべて{cat.split('（')[0]}）" if cat else ""
    return f'<p class="city-low">{esc(city)}で前回の倍率がいちばん低かった間取りは、{lay}でした{allcat}。</p>'


def kuei_block(city: str, kuei: dict) -> str:
    """その区が自分で募集する住宅（区営・区立など）の欄。data/kuei.json に無い区は出さない（推測で書かない）。"""
    k = kuei.get(city)
    if not k:
        return ""
    when = f'<p>募集の時期（区の案内より）：{esc(k["when"])}。</p>' if k.get("when") else ""
    links = "".join(f'<li><a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l["label"])}</a></li>' for l in k["links"])
    return f"""
    <section class="city-kuei">
      <h2>{esc(k["heading"])}</h2>
      <p>{esc(city)}が自分で募集する住宅は、<b>{esc(k["kinds"])}</b>です。</p>
      {when}
      <ul class="kuei-links">{links}</ul>
      <p class="hint">区営・区立の倍率は区の発表を見てください。このサイトの倍率は都営住宅のものです。</p>
    </section>"""


def near_block(city: str, stats_by_city: dict) -> str:
    links = []
    for c in NEAR.get(city, []):
        s = stats_by_city.get(c)
        if s and s["page"]:
            links.append(f'<a href="/bairitsu/{s["slug"]}.html">{esc(c)}（中央値 {fmt_ratio(s["med"])}倍）</a>')
    if not links:
        return ""
    return f"""
    <h2>近くの区・市の倍率</h2>
    <div class="chip-row">{"".join(links)}</div>"""


def build():
    data = json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8"))
    rounds = json.loads((ROOT / "data" / "rounds.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "data" / "site.json").read_text(encoding="utf-8"))
    kuei_path = ROOT / "data" / "kuei.json"
    kuei = json.loads(kuei_path.read_text(encoding="utf-8"))["wards"] if kuei_path.exists() else {}
    global VER
    VER = re.sub(r"[^0-9a-z]", "", site.get("version", ""))   # 2026-11-14b → 20261114b（index.html の ?v= と同じ）
    rows, data_date, round_label = load_rows(data, rounds)
    official_urls = sorted({r["official_url"] for r in rows if r.get("official_url")})
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).date().isoformat()
    if "--today" in sys.argv:
        today = sys.argv[sys.argv.index("--today") + 1]
    written: dict[str, str] = {}   # 書き出すページ（パス → 中身）。前と同じなら lastmod を変えない

    by_city: dict[str, list] = {}
    for r in rows:
        by_city.setdefault(r["city"], []).append(r)
    stats = []
    for city, rs in by_city.items():
        vals = [r["ratio_prev"] for r in rs]
        stats.append(dict(city=city, n=len(rs), med=statistics.median(vals), lo=min(vals), hi=max(vals),
                          slug=ROMAJI.get(city), page=(len(rs) >= MIN_ROWS and city in ROMAJI)))
    missing = [s["city"] for s in stats if s["slug"] is None]
    if missing:
        print("ローマ字が未登録（ページを作らず一覧だけ）:", missing)
    asc = sorted(stats, key=lambda s: (s["med"], s["lo"]))
    desc = sorted(stats, key=lambda s: (-s["med"], -s["hi"]))
    all_vals = [r["ratio_prev"] for r in rows]
    overall_med = statistics.median(all_vals)

    stats_by_city = {s["city"]: s for s in stats}

    def city_link(s):
        return f'<a href="/bairitsu/{s["slug"]}.html">{esc(s["city"])}</a>' if s["page"] else esc(s["city"])

    def city_table(order, me=None):
        trs = []
        for s in order:
            trs.append(f'<tr{" class=me" if s["city"] == me else ""}><td class="wrap">{city_link(s)}</td><td class="num">{s["n"]}</td><td class="num">{pill(s["med"])}</td><td class="num">{fmt_ratio(s["lo"])}倍</td><td class="num">{fmt_ratio(s["hi"])}倍</td></tr>')
        return f"""<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>区・市</th><th class="num">件数</th><th class="num">倍率の中央値</th><th class="num">最低</th><th class="num">最高</th></tr></thead>
      <tbody>{"".join(trs)}</tbody></table></div>"""

    def listing_table(rs, with_city=False):
        trs = []
        for r in rs:
            name = esc(r["name"]) + (f'<br><small style="color:var(--ink-3)">{esc(r["city"])}</small>' if with_city else "")
            cat = esc((r.get("category") or "").replace("住宅", ""))
            trs.append(f'<tr><td class="wrap">{name}</td><td class="wrap"><small>{cat}</small></td><td class="wrap">{esc(r.get("layout") or "—")}{(" " + esc(r["area_text"]) + "㎡") if r.get("area_text") else ""}</td><td class="num">¥{yen(r.get("rent_min"))}〜</td><td class="num">{r["units"] if r.get("units") is not None else "—"}</td><td class="num">{pill(r["ratio_prev"])}</td></tr>')
        return f"""<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th>団地</th><th>区分</th><th>間取り・広さ</th><th class="num">家賃（月）</th><th class="num">戸数</th><th class="num">前回の倍率</th></tr></thead>
      <tbody>{"".join(trs)}</tbody></table></div>"""

    chip_row = '<div class="chip-row">' + "".join(f'<a href="/bairitsu/{s["slug"]}.html">{esc(s["city"])}</a>' for s in sorted(stats, key=lambda s: -s["n"]) if s["page"]) + "</div>"

    # ---- 一覧ページ ----
    # 題・紹介文・冒頭2文は数字で言い切る（2026-12-10：「都営住宅 倍率」で表示はあるのに押されないため）。数字は全部データから出す
    lo_c, hi_c = asc[0], desc[0]
    med_txt = fmt_ratio(overall_med)
    title = f"都営住宅の倍率｜都内の中央値{med_txt}倍・最低は{lo_c['city']}{fmt_ratio(lo_c['med'])}倍"
    desc_txt = (f"都営住宅の前回の倍率は、都内全体の中央値で{med_txt}倍（{len(rows)}件）。区・市でいちばん低いのは{lo_c['city']}の{fmt_ratio(lo_c['med'])}倍、"
                f"高いのは{hi_c['city']}の{fmt_ratio(hi_c['med'])}倍。{len(stats)}の区・市を倍率の低い順に並べ、団地ごとの表と倍率の読み方も載せました（{round_label}の募集案内より）。")
    lead1 = f"<b>都営住宅の前回の倍率は、都内全体の中央値で{med_txt}倍です。</b>区・市で見ると、いちばん低いのは{esc(lo_c['city'])}の{fmt_ratio(lo_c['med'])}倍（{lo_c['n']}件）、いちばん高いのは{esc(hi_c['city'])}の{fmt_ratio(hi_c['med'])}倍（{hi_c['n']}件）でした。"
    lead2 = f"数字は、{esc(round_label)}の募集案内に載っている各団地の「前回の倍率」{len(rows)}件をまとめたものです。同じ区・市でも団地で差が大きいので、下の表で団地ごとに見てください。"
    n_pages = sum(1 for s_ in stats if s_["page"])
    faq = [
        ("都営住宅の倍率はどのくらいですか？",
         f"前回の倍率は、都内全体の中央値で{med_txt}倍です（{round_label}の募集案内に載っている{len(rows)}件）。区・市で見ると、いちばん低いのは{lo_c['city']}の{fmt_ratio(lo_c['med'])}倍、いちばん高いのは{hi_c['city']}の{fmt_ratio(hi_c['med'])}倍でした。"),
        ("倍率はどう読めばいいですか？",
         "倍率＝申し込んだ人の数÷募集した戸数です。10倍なら、1戸に10人が申し込んだということです。1倍以下なら、申し込んだ人がほぼ全員当たった回です。"),
        ("前回の倍率は、次の募集でも同じですか？",
         "同じになるとは限りません。同じ団地でも、募集のたびに倍率は変わります。このページの数字は予想ではなく、過去の事実です。"),
        ("区ごとの倍率は、どこで見られますか？",
         f"このページの「区・市ごとの倍率（低い順）」の表で、{len(stats)}の区・市の中央値・最低・最高を見られます。倍率のある団地が{MIN_ROWS}件以上の{n_pages}の区・市は、名前を押すと団地ごとの表に進めます。"),
    ]
    faq_html = "\n".join(f"      <details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in faq)
    low = sorted(rows, key=lambda r: (r["ratio_prev"], -(r.get("units") or 0)))[:TOP_N]
    high = sorted(rows, key=lambda r: (-r["ratio_prev"], -(r.get("units") or 0)))[:TOP_N]
    ld_dataset = {"@context": "https://schema.org", "@type": "Dataset", "name": "都営住宅の前回の倍率（区・市ごと・団地ごと）", "description": desc_txt,
                  "url": SITE + "/bairitsu/", "inLanguage": "ja", "dateModified": data_date, "spatialCoverage": {"@type": "Place", "name": "東京都"},
                  "variableMeasured": "前回募集倍率", "creator": {"@type": "Organization", "name": "カチトリ住まい", "url": SITE},
                  "isBasedOn": [{"@type": "CreativeWork", "name": f"{round_label}の募集案内", "url": u,
                                 "publisher": {"@type": "Organization", "name": "東京都住宅供給公社"}} for u in official_urls]}
    ld_crumb = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "カチトリ住まい", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": "前回の倍率", "item": SITE + "/bairitsu/"}]}
    ld_faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    ld = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in (ld_dataset, ld_crumb, ld_faq))
    h = head(title, desc_txt, "/bairitsu/", ld)
    h += f"""  <p class="crumb"><a href="/">カチトリ住まい</a> › 前回の倍率</p>
  <p class="pr-note">※このページにはプロモーション（広告）が含まれます</p>
  <div class="sheet">
    <h1><span style="display:inline-block">都営住宅の前回の倍率</span><span style="display:inline-block">｜区・市ごとの一覧</span></h1>
    <p class="meta">データ {esc(data_date)} 時点 ／ 出どころ：{esc(round_label)}の募集案内（ページ末尾）</p>
    <div class="lead">
      <p>{lead1}</p>
      <p>{lead2}</p>
    </div>
    <div class="map-cta">
      <a class="btn" href="/">地図で今の募集を見る</a>
      <a class="btn ghost" href="/#calendar">カレンダーを見る</a>
      <a class="btn ghost" href="/guide/toei-moushikomi.html">申し込みガイド</a>
    </div>
    <ul class="summary">
      <li>倍率が低い区・市から順に並べた表（中央値）。区・市の名前を押すと、団地ごとの表に進めます</li>
      <li>都内全体で倍率が低かった団地・高かった団地、それぞれ{TOP_N}件</li>
      <li>数字は「前回」の結果。次の募集で同じになるとは限りません</li>
    </ul>

    <h2>区・市ごとの倍率（低い順）</h2>
    <p>中央値は「真ん中の団地の倍率」です。極端に高い団地が1つあっても引っ張られません。</p>
    {city_table(asc)}
    <p class="hint">件数は、倍率の数字がある団地（住戸区分）の数です。倍率の無い団地（前回募集が無かったなど）は数えていません。</p>

    <h2>倍率が高い区・市（上位10）</h2>
    {city_table(desc[:10])}

    <h2>都内で倍率が低かった団地（{TOP_N}件）</h2>
    <p>当たりやすかった団地です。駅からの距離や築年と合わせて見てください。</p>
    {listing_table(low, with_city=True)}

    <h2>都内で倍率が高かった団地（{TOP_N}件）</h2>
    {listing_table(high, with_city=True)}
    {reading_block()}
    {cards_block("")}
    {line_block()}

    <h2>区・市ごとのページ</h2>
    {chip_row}
    <p class="hint">倍率のある団地が{MIN_ROWS}件以上の区・市だけページがあります。ほかの区・市は上の表で見てください。</p>

    <h2>よくある質問</h2>
    <div class="faq">
{faq_html}
    </div>
    <div class="map-cta">
      <a class="btn" href="/">地図で今の募集を見る</a>
      <a class="btn ghost" href="/guide/toei-moushikomi.html">申し込み方（はじめての人向け）</a>
    </div>
    {sources_block(official_urls, data_date, round_label)}
  </div>
"""
    h += FOOT.replace("{VER}", VER)
    written["/bairitsu/"] = h

    # ---- 区・市ごとのページ ----
    made = []
    for s in asc:
        if not s["page"]:
            continue
        city = s["city"]
        rs = sorted(by_city[city], key=lambda r: (r["ratio_prev"], -(r.get("units") or 0)))
        rank = asc.index(s) + 1
        near_names = [c for c in NEAR.get(city, []) if stats_by_city.get(c, {}).get("page")]
        title = f"{city}の都営住宅の倍率｜前回の中央値{fmt_ratio(s['med'])}倍・{s['n']}件を低い順に（最低{fmt_ratio(s['lo'])}倍）"
        desc_txt = (f"{city}の都営住宅、前回の倍率は{s['n']}件で中央値{fmt_ratio(s['med'])}倍（{len(stats)}の区・市で低い方から{asc.index(s) + 1}番目）。"
                    f"最低は{rs[0]['name']}の{fmt_ratio(rs[0]['ratio_prev'])}倍。いま申し込める募集と、{'・'.join(near_names[:2])}など近くの倍率も。")
        if city in kuei:
            desc_txt += "区営・区立住宅は区の案内へのリンクつき。"
        path = f"/bairitsu/{s['slug']}.html"
        ld = json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": title, "description": desc_txt, "url": SITE + path,
                         "dateModified": data_date, "creator": {"@type": "Organization", "name": "カチトリ住まい"}, "isBasedOn": official_urls}, ensure_ascii=False)
        ones = sum(1 for r in rs if r["ratio_prev"] <= 1)
        under3 = sum(1 for r in rs if r["ratio_prev"] <= 3)
        h = head(title, desc_txt, path, f'<script type="application/ld+json">{ld}</script>\n')
        h += f"""  <p class="crumb"><a href="/">カチトリ住まい</a> › <a href="/bairitsu/">前回の倍率</a> › {esc(city)}</p>
  <p class="pr-note">※このページにはプロモーション（広告）が含まれます</p>
  <div class="sheet">
    <h1>{esc(city)}の都営住宅 前回の倍率｜団地ごとの一覧</h1>
    <p class="meta">データ {esc(data_date)} 時点 ／ 出どころ：{esc(round_label)}の募集案内（ページ末尾）</p>
    <div class="lead">
      <p>{esc(city)}の都営住宅で、倍率の数字がある団地（住戸区分）は <b>{s['n']}件</b>。倍率の中央値は <b>{fmt_ratio(s['med'])}倍</b>（最低 {fmt_ratio(s['lo'])}倍 〜 最高 {fmt_ratio(s['hi'])}倍）。倍率の数字がある{len(stats)}の区・市の中で、中央値が低い方から <b>{rank}番目</b>です。</p>
      <p>{s['n']}件のうち、1倍以下（申し込んだ人がほぼ当たった）は {ones}件、3倍以下は {under3}件でした。</p>
    </div>
    <div class="map-cta">
      <a class="btn" href="/#city={esc(city)}">地図で{esc(city)}の今の募集を見る</a>
      <a class="btn ghost" href="/guide/toei-moushikomi.html">申し込み方（はじめての人向け）</a>
    </div>

    <h2>{esc(city)}の団地ごとの前回の倍率（低い順）</h2>
    {listing_table(rs)}
    <p class="hint">家賃は一番安い額です（世帯の収入で変わります）。戸数は今回の募集戸数、倍率は前回の募集のものです。</p>
    {low_sentence(city, rs)}{kuei_block(city, kuei)}
    {now_block(city, data, rounds, today)}
    {reading_block()}
    {cards_block(city)}
    {line_block()}
    {near_block(city, stats_by_city)}

    <h2>ほかの区・市と比べる</h2>
    {city_table(asc, me=city)}
    <div class="map-cta">
      <a class="btn" href="/#city={esc(city)}">地図で{esc(city)}の今の募集を見る</a>
      <a class="btn ghost" href="/bairitsu/">区・市ごとの一覧に戻る</a>
    </div>
    {sources_block(official_urls, data_date, round_label)}
  </div>
"""
        h += FOOT.replace("{VER}", VER)
        written[path] = h
        made.append(path)

    # ---- ページを書き出す（中身が変わったページだけ lastmod を今日に） ----
    OUT.mkdir(exist_ok=True)
    def file_of(path):
        return OUT / ("index.html" if path == "/bairitsu/" else path.rsplit("/", 1)[1])
    keep = {file_of(p) for p in written}
    for old in OUT.glob("*.html"):
        if old not in keep:
            old.unlink()
    changed = set()
    # 版の ?v= と、github.io の写しから飛ばす1行（2026-12-12 足した・中身ではない）は、中身の違いに数えない
    no_ver = lambda t: re.sub(r"<script>/\* 旧URL（github\.io の写し）.*?</script>\n", "", re.sub(r"\?v=[0-9a-z]+", "", t))
    for path, body in written.items():
        f = file_of(path)
        old_body = f.read_text(encoding="utf-8") if f.exists() else None
        if old_body != body:
            f.write_text(body, encoding="utf-8")
            if old_body is None or no_ver(old_body) != no_ver(body):
                changed.add(path)   # 版の ?v= だけが違うときは lastmod を変えない
    sm_path = ROOT / "sitemap.xml"
    prev_lm = dict(re.findall(r"<loc>" + re.escape(SITE) + r"([^<]*)</loc>\s*<lastmod>([^<]*)</lastmod>", sm_path.read_text(encoding="utf-8"))) if sm_path.exists() else {}
    lm = lambda p: today if (p in changed or p not in prev_lm) else prev_lm[p]

    # ---- sitemap.xml ----
    urls = [("/", prev_lm.get("/", today), "daily")]
    for p in sorted(glob.glob(str(ROOT / "guide" / "*.html"))):
        g = "/guide/" + pathlib.Path(p).name
        urls.append((g, prev_lm.get(g, today), "monthly"))
    urls.append(("/bairitsu/", lm("/bairitsu/"), "weekly"))
    urls += [(p, lm(p), "weekly") for p in made]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, freq in urls:
        sm.append(f"  <url>\n    <loc>{SITE}{esc(loc)}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>{freq}</changefreq>\n  </url>")
    sm.append("</urlset>\n")
    (ROOT / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")

    print(f"都営の倍率 {len(rows)}件（{data_date} 時点）／区・市 {len(stats)}（ページを作った {len(made)}・中身が変わった {len(changed)}）／全体の中央値 {fmt_ratio(overall_med)}倍")
    print("sitemap.xml:", len(urls), "URL")


if __name__ == "__main__":
    build()
