#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「前回の倍率」の静的ページを data/listings.json から作る（手書きの数字は入れない）。

使い方: python3 scripts/build_bairitsu.py
出るもの:
  bairitsu/index.html                     都営・区市ごとの倍率一覧（当たりやすい順・高い順）と倍率の読み方
  bairitsu/<区市のローマ字>.html           都営の区市ごとのページ（倍率のある団地が MIN_ROWS 件以上の区市だけ）
  bairitsu/kanagawa/index.html            神奈川県営住宅の市・区ごとの倍率一覧
  bairitsu/kanagawa/<市区のローマ字>.html  神奈川県営住宅の市・区ごとのページ（同じく MIN_ROWS 件以上だけ）
  sitemap.xml                             / と guide/*.html と bairitsu/ 以下を載せ直す
数字の出どころは data/listings.json の ratio_prev（都営の募集案内の「前回募集倍率」、神奈川県営の募集のしおりの「前回募集時倍率」）。
募集が終わると listings.json からその運営元の行が消えるので、倍率のある行は data/bairitsu_rows.json に控えておき、
listings.json に無いときは控えでページを作る（ページが消えないように）。
データが更新されたら（月・木の自動更新のあと）このスクリプトを再実行する。
"""
from __future__ import annotations
import json, html, pathlib, statistics, datetime, re, glob, decimal

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "bairitsu"
SITE = "https://sumai.kachitori.com"
MIN_ROWS = 5          # 区市ページを作る最少件数（少なすぎる区市は一覧の表にだけ出す）
TOP_N = 20            # 都内全体の「低い団地」「高い団地」の件数
GA_ID = "G-RQX3SMF3CR"
SNAP = ROOT / "data" / "bairitsu_rows.json"
SNAP_KEEP = ["name", "city", "category", "persons", "layout", "area_text", "rent_min", "units", "ratio_prev", "official_url", "round_id"]
# 落選した人向けの「仕事の相談」の入口（カチトリの履歴書。行き先は履歴書の担当の指定 2026-11-29）
JOB_URL = "https://kachitori.com/?utm_source=sumai&utm_medium=referral&utm_campaign=2027-02"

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
# 神奈川県の市・区 → URL に使うローマ字（/bairitsu/kanagawa/<ローマ字>.html）
ROMAJI_KANAGAWA = {
    "横浜市鶴見区": "yokohama-tsurumi", "横浜市神奈川区": "yokohama-kanagawa", "横浜市西区": "yokohama-nishi", "横浜市中区": "yokohama-naka",
    "横浜市南区": "yokohama-minami", "横浜市保土ケ谷区": "yokohama-hodogaya", "横浜市磯子区": "yokohama-isogo", "横浜市金沢区": "yokohama-kanazawa",
    "横浜市港北区": "yokohama-kohoku", "横浜市戸塚区": "yokohama-totsuka", "横浜市港南区": "yokohama-konan", "横浜市旭区": "yokohama-asahi",
    "横浜市緑区": "yokohama-midori", "横浜市瀬谷区": "yokohama-seya", "横浜市栄区": "yokohama-sakae", "横浜市泉区": "yokohama-izumi",
    "横浜市青葉区": "yokohama-aoba", "横浜市都筑区": "yokohama-tsuzuki",
    "川崎市川崎区": "kawasaki-kawasaki", "川崎市幸区": "kawasaki-saiwai", "川崎市中原区": "kawasaki-nakahara", "川崎市高津区": "kawasaki-takatsu",
    "川崎市多摩区": "kawasaki-tama", "川崎市宮前区": "kawasaki-miyamae", "川崎市麻生区": "kawasaki-asao",
    "相模原市緑区": "sagamihara-midori", "相模原市中央区": "sagamihara-chuo", "相模原市南区": "sagamihara-minami",
    "横須賀市": "yokosuka", "平塚市": "hiratsuka", "鎌倉市": "kamakura", "藤沢市": "fujisawa", "小田原市": "odawara", "茅ヶ崎市": "chigasaki",
    "逗子市": "zushi", "三浦市": "miura", "秦野市": "hadano", "厚木市": "atsugi", "大和市": "yamato", "伊勢原市": "isehara", "海老名市": "ebina",
    "座間市": "zama", "南足柄市": "minamiashigara", "綾瀬市": "ayase", "葉山町": "hayama", "寒川町": "samukawa", "大磯町": "oiso",
    "二宮町": "ninomiya", "愛川町": "aikawa", "湯河原町": "yugawara", "真鶴町": "manazuru", "開成町": "kaisei", "大井町": "oi", "松田町": "matsuda",
    "山北町": "yamakita", "中井町": "nakai", "箱根町": "hakone", "清川村": "kiyokawa",
}

# 市区ごとの補足（自分で原本を確かめた数字だけ）。(本文, 出どころの名前, URL)
CITY_NOTES = {
    "調布市": ("調布市に住む人だけが申し込める「地元割当分」の都営住宅は、このページとは別の募集です。令和6年度は、6月が3戸に33件で11.00倍、12月が3戸に56件で18.67倍でした。",
              "調布市 住宅課の資料（地元割当分入居者の募集）", "https://www.city.chofu.lg.jp/documents/15465/0802_jyuutaku.pdf"),
}

# 運営元ごとの言い回しと置き場
GROUPS = {
    "toei": dict(pref="東京都", label="都営住宅", body="都営住宅", unit="区・市", src_org="東京都住宅供給公社", src_doc="募集案内", src_term="前回募集倍率", src_short="都の募集案内", table_note="",
                 base="/bairitsu/", romaji=ROMAJI, extra="", howto=("/guide/toei-moushikomi.html", "申し込み方（はじめての人向け）"), next_note='都営住宅の次の定期募集は、例年どおりなら2月上旬ごろです（日付は東京都の発表待ち）。始まる時期は<a href="/">地図</a>の「カレンダー」で確かめられます。'),
    "kanagawa": dict(pref="神奈川県", label="神奈川県営住宅", body="神奈川の県営住宅", unit="市・区", src_org="神奈川県", src_doc="募集のしおり", src_term="前回募集時の倍率", src_short="県の募集のしおり", table_note="「単身（資格の条件なし）」は、県のしおりで「特定の資格なし」と書かれた単身向けの区分です。3LK・2DKU などは、県のしおりでの間取りの書き方です。「（改善工事済み）」は、しおりで「住戸改善工事済住宅」とある住宅です。くわしくはしおりで確かめてください。",
                     base="/bairitsu/kanagawa/", romaji=ROMAJI_KANAGAWA, next_note='神奈川の県営住宅の定期募集は年2回（5月・11月）です。今の募集と次の時期は<a href="/">地図</a>の「カレンダー」で確かめられます。',
                     extra='<div class="box"><b>抽選のほかに、先着順の募集もあります</b>神奈川の県営住宅には「常時募集」もあります。<br>原則は先着順で、郵送で申し込みます。<br>空きと受付の状況は、<a href="https://www.pref.kanagawa.jp/docs/h5z/cnt/f6022/p28456.html" target="_blank" rel="noopener">県の常時募集のページ</a>で確かめてください。</div>',
                     howto=("https://www.pref.kanagawa.jp/docs/h5z/cnt/f6022/index.html", "申し込み方（県の募集ページ）")),
}

esc = html.escape


def fmt_ratio(v: float) -> str:
    # 小数1けたに四捨五入（2.25 → 2.3。float のまま丸めると 2.2 になるので Decimal で）
    d = decimal.Decimal(str(v)).quantize(decimal.Decimal("0.1"), rounding=decimal.ROUND_HALF_UP)
    return f"{int(d)}" if d == int(d) else f"{d}"


def pill(v: float) -> str:
    cls = "r1" if v <= 3 else "r2" if v <= 10 else "r3"
    return f'<span class="ratio-pill {cls}">{fmt_ratio(v)}倍</span>'


# 神奈川県営の区分は長いので、表では短くする（スマホで団地名の列がつぶれないように）
CAT_SHORT = {"一般世帯向住宅": "一般世帯", "一般単身者向住宅": "単身", "一般単身者向住宅（特定の資格なし）": "単身（資格の条件なし）",
             "子育て世帯向住宅（入居期限付き住宅）": "子育て（入居期限つき）", "高齢単身者向住宅": "高齢の単身"}


def short_cat(c: str) -> str:
    return CAT_SHORT.get(c, c.replace("住宅", ""))


def short_name(n: str) -> str:
    return n.replace("住戸改善工事済住宅", "（改善工事済み）")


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


def cards_block(city: str, pref: str = "東京都") -> str:
    # 家賃の安い賃貸の提携先（クロスワンルーム）は都内の物件なので、東京都のページだけに出す。ほかは UR（広告ではない）だけ
    if pref != "東京都":
        return f"""
    <section class="pick-sec">
      <h3>今すぐ入れる家（UR賃貸）</h3>
      <div class="cards pick-cards" data-kinds="ur" data-pref="{esc(pref)}" data-city="{esc(city)}"></div>
      <p class="hint">UR のカードは UR都市機構の公式サイトへのリンクで、広告ではありません。</p>
    </section>"""
    return f"""
    <section class="pick-sec">
      <h3>今すぐ入れる家<span class="pr">PR</span></h3>
      <div class="cards pick-cards" data-kinds="ur,rent" data-pref="{esc(pref)}" data-city="{esc(city)}"></div>
      <p class="hint">この枠には広告（PR）を含みます。リンク先で申し込みがあると、このサービスに紹介料が入ることがあります。UR のカードは UR都市機構の公式サイトへのリンクで、広告ではありません。</p>
    </section>"""


def job_block(area: str) -> str:
    """落選した人向けの「仕事の相談」の入口。押すと js/cards.js が GA4 の job_consult_click（area＝どのページか）を送る。
    倍率を見るじゃまをしないよう、表と読み方のあと・提携カードの下に1つだけ、控えめなボタンで置く。"""
    href = f"{JOB_URL}&utm_content=bairitsu-{area}"
    return f"""
    <section class="next-step">
      <h3>収入を上げる（履歴書を作る）</h3>
      <p>落選が続くと、待つあいだの家賃が重くなります。収入を上げる道も見ておくと安心です。仕事探しも始めるなら、まずは履歴書から。</p>
      <a class="btn ghost" href="{esc(href)}" target="_blank" rel="noopener" data-consult="{esc(area)}">履歴書を無料で作る（スマホで完成）</a>
      <p class="hint">同じ運営の「カチトリの履歴書」に移ります。登録なしで始められ、できあがった画面に無料の転職の相談先が出ます。</p>
    </section>"""


def next_block(g: dict) -> str:
    # 2026-11-21 下書き：LINE の友だち追加をやめ、次の募集の時期の案内に置きかえた（本人「LINE はトゥーマッチ」）
    return f'<p class="hint next-round">{g["next_note"]}</p>'


def sources_block(g: dict, official_urls: list[str], data_date: str, round_label: str, note=None) -> str:
    lis = (f'<li>{esc(note[1])} <a href="{esc(note[2])}" target="_blank" rel="noopener">{esc(note[2])}</a></li>' if note else "") + "".join(f'<li>{esc(g["src_org"])}「{esc(round_label)}」 <a href="{esc(u)}" target="_blank" rel="noopener">{esc(u)}</a></li>' for u in official_urls)
    return f"""
    <section class="sources">
      <h2>出どころ</h2>
      <ul>{lis}
        <li>倍率は、{esc(g["src_doc"])}にある各住宅の「{esc(g["src_term"])}」を、カチトリ住まいが書き写したものです。データは {esc(data_date)} 時点です。</li>
        <li>書き写しの誤りが残っている場合があります。申し込む前に、{esc(g["src_doc"])}の原本で数字を確かめてください。</li>
      </ul>
    </section>"""


def reading_block(unit: str = "区") -> str:
    return f"""
    <h2>倍率の読み方（3つだけ）</h2>
    <ol>
      <li><b>倍率＝申し込んだ人の数÷募集した戸数</b>。10倍なら、1戸に10人が申し込んだということです。1倍以下なら、申し込んだ人がほぼ全員当たった回です。</li>
      <li><b>「前回」の数字です</b>。同じ団地でも、募集のたびに倍率は変わります。次の募集を当てる数字ではありません。前回の結果として見てください。</li>
      <li><b>同じ{unit}でも、団地によって差が大きいです</b>。{unit}の中央値（真ん中の値）だけで決めず、団地ごとの表を見てください。</li>
    </ol>"""


def load_groups(data: dict, rounds: dict) -> dict:
    """運営元ごとに、倍率のある行・データの日付・募集の名前を返す。listings.json に無ければ控え（data/bairitsu_rows.json）から。"""
    snap = json.loads(SNAP.read_text(encoding="utf-8")) if SNAP.exists() else {}
    changed = False
    out = {}
    for op in GROUPS:
        cur = [r for r in data["items"] if r.get("operator") == op and isinstance(r.get("ratio_prev"), (int, float)) and r["ratio_prev"] > 0]
        if cur:
            ids = sorted({r["round_id"] for r in cur})
            label = "・".join(rd["label"] for rd in rounds["rounds"] if rd["id"] in ids) or f"{GROUPS[op]['label']} 定期募集"
            ent = {"data_date": data.get("generated_at") or datetime.date.today().isoformat(), "round_label": label,
                   "rows": [{k: r.get(k) for k in SNAP_KEEP} for r in cur]}
            if snap.get(op, {}).get("rows") != ent["rows"] or snap.get(op, {}).get("round_label") != label:
                snap[op] = ent
                changed = True
            else:
                ent = snap[op]   # 中身が同じなら日付も前のまま（ページの「時点」を数字が変わった日に合わせる）
        elif op in snap:
            ent = snap[op]
            print(f"{op}: listings.json に倍率が無いので控え（{ent['data_date']} 時点・{len(ent['rows'])}件）で作る")
        else:
            print(f"{op}: 倍率のデータが無い（ページを作らない）")
            continue
        out[op] = ent
    if changed:
        SNAP.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def build():
    data = json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8"))
    rounds = json.loads((ROOT / "data" / "rounds.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "data" / "site.json").read_text(encoding="utf-8"))
    global VER
    VER = re.sub(r"[^0-9a-z]", "", site.get("version", ""))   # 2026-11-14b → 20261114b（index.html の ?v= と同じ）
    today = datetime.date.today().isoformat()
    groups = load_groups(data, rounds)

    OUT.mkdir(exist_ok=True)
    for old in list(OUT.glob("*.html")) + list(OUT.glob("*/*.html")):
        old.unlink()

    def city_link(g, s):
        name = re.sub(r"^(.+?市)(.+区)$", r"\1<wbr>\2", esc(s["city"]))   # 「横浜市／戸塚区」の区切りでだけ折り返す
        return f'<a href="{g["base"]}{s["slug"]}.html">{name}</a>' if s["page"] else name

    def city_table(g, order, me=None):
        trs = []
        for s in order:
            trs.append(f'<tr{" class=me" if s["city"] == me else ""}><td class="wrap city">{city_link(g, s)}</td><td class="num">{s["n"]}{"＊" if s["n"] <= 2 else ""}</td><td class="num">{pill(s["med"])}</td><td class="num">{fmt_ratio(s["lo"])}倍</td><td class="num">{fmt_ratio(s["hi"])}倍</td></tr>')
        return f"""<div class="tbl-wrap"><table class="tbl cmp">
      <thead><tr><th>{g["unit"]}</th><th class="num">件数</th><th class="num">中央値</th><th class="num">最低</th><th class="num">最高</th></tr></thead>
      <tbody>{"".join(trs)}</tbody></table></div>"""

    def listing_table(rs, with_city=False):
        # スマホで倍率が切れないよう、団地｜前回の倍率｜戸数 の3列。区分・間取り・家賃は団地名の下に小さく
        trs = []
        for r in rs:
            sub = [x for x in [r["city"] if with_city else "", short_cat(r.get("category") or ""),
                               ("入居 " + r["persons"]) if r.get("persons") else "",
                               (r.get("layout") or "").strip("・") + ((" " + r["area_text"] + "㎡") if r.get("area_text") else ""),
                               f"家賃 ¥{yen(r.get('rent_min'))}〜"] if x]
            name = f'{esc(short_name(r["name"]))}<br><small class="sub">{esc("・".join(sub))}</small>'
            trs.append(f'<tr><td class="wrap">{name}</td><td class="num">{pill(r["ratio_prev"])}</td><td class="num">{r["units"] if r.get("units") is not None else "—"}</td></tr>')
        return f"""<div class="tbl-wrap"><table class="tbl">
      <thead><tr><th class="wrap">団地<small>（区分・入居人数・間取り・家賃）</small></th><th class="num">前回の<br>倍率</th><th class="num">戸数</th></tr></thead>
      <tbody>{"".join(trs)}</tbody></table></div>"""

    def bars(order, me):
        # 中央値を低い順に縦の棒で並べ、この市区だけ色を変える（20倍で頭打ち）
        top = min(20.0, max(s["med"] for s in order))
        cells = "".join(f'<i class="{"me" if s["city"] == me else ""}" style="height:{max(4, round(min(s["med"], top) / top * 100))}%" title="{esc(s["city"])} {fmt_ratio(s["med"])}倍"></i>' for s in order)
        return f"""<figure class="bars" role="img" aria-label="{len(order)}の地域の倍率の中央値を低い順に並べた棒。{esc(me)}は{next(i for i, s in enumerate(order) if s["city"] == me) + 1}番目">
      <div class="bars-row">{cells}</div>
      <figcaption><span>低い</span><span><b class="key"></b>{esc(me)}</span><span>高い</span></figcaption>
    </figure>"""

    def ld_json(title, desc_txt, path, data_date, official_urls):
        return json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": title, "description": desc_txt, "url": SITE + path,
                           "dateModified": data_date, "creator": {"@type": "Organization", "name": "カチトリ住まい"}, "isBasedOn": official_urls}, ensure_ascii=False)

    # 運営元ごとの集計
    G = {}
    for op, ent in groups.items():
        g = GROUPS[op]
        rows = ent["rows"]
        by_city: dict[str, list] = {}
        for r in rows:
            by_city.setdefault(r["city"], []).append(r)
        stats = []
        for city, rs in by_city.items():
            vals = [r["ratio_prev"] for r in rs]
            stats.append(dict(city=city, n=len(rs), med=statistics.median(vals), lo=min(vals), hi=max(vals),
                              slug=g["romaji"].get(city), page=(len(rs) >= MIN_ROWS and city in g["romaji"])))
        missing = [s["city"] for s in stats if s["slug"] is None]
        if missing:
            print(f"{op}: ローマ字が未登録（ページを作らず一覧だけ）:", missing)
        asc = sorted(stats, key=lambda s: (s["med"], s["lo"]))
        G[op] = dict(g=g, rows=rows, by_city=by_city, stats=stats, asc=asc, desc=sorted(stats, key=lambda s: (-s["med"], -s["hi"])),
                     med=statistics.median([r["ratio_prev"] for r in rows]), data_date=ent["data_date"], round_label=ent["round_label"],
                     official_urls=sorted({r["official_url"] for r in rows if r.get("official_url")}))

    def chip_row(X):
        g = X["g"]
        return '<div class="chip-row">' + "".join(f'<a href="{g["base"]}{s["slug"]}.html">{esc(s["city"])}</a>' for s in sorted(X["stats"], key=lambda s: -s["n"]) if s["page"]) + "</div>"

    def other_group_block(me_op):
        # 一覧ページの下に、ほかの都県の倍率ページへの入口を出す
        parts = []
        for op, X in G.items():
            if op == me_op:
                continue
            g = X["g"]
            parts.append(f"""
    <h2>{esc(g["label"])}の倍率（{esc(g["pref"])}）</h2>
    <p>{esc(g["body"])}も、{esc(g["unit"])}ごとに「前回の倍率」をまとめています（{len(X["rows"])}件・中央値 {fmt_ratio(X["med"])}倍）。</p>
    {chip_row(X)}
    <div class="map-cta"><a class="btn ghost" href="{g["base"]}">{esc(g["label"])}の倍率の一覧を見る</a></div>""")
        return "".join(parts)

    made = []
    for op, X in G.items():
        g, rows, stats, asc, desc = X["g"], X["rows"], X["stats"], X["asc"], X["desc"]
        data_date, round_label, official_urls = X["data_date"], X["round_label"], X["official_urls"]
        outdir = ROOT / g["base"].strip("/")
        # 広告（A8 の提携カード）を出すのは東京都のページだけ。広告の無いページには PR 表記を出さない
        pr_note = '  <p class="pr-note">※このページにはプロモーション（広告）が含まれます</p>\n' if g["pref"] == "東京都" else ""
        outdir.mkdir(parents=True, exist_ok=True)
        idx_area = "index" if op == "toei" else f"{op}-index"

        # ---- 一覧ページ ----
        if op == "toei":
            title = "都営住宅の倍率｜区・市ごとの「前回の倍率」一覧と、当たりやすい団地の見つけ方"
            h1 = "都営住宅の倍率｜区・市ごとの「前回の倍率」一覧"
            desc_txt = f"都営住宅の「前回の倍率」を区・市ごとにまとめました（{round_label}の募集案内より、{len(rows)}件）。倍率の低い順・高い順、団地ごとの一覧、倍率の読み方。地図から今の募集にそのまま進めます。"
            whole = "都内"
        else:
            title = f"{g['label']}の倍率｜{g['unit']}ごとの「前回の倍率」一覧と、当たりやすい団地の見つけ方"
            h1 = f"{g['label']}の倍率｜{g['unit']}ごとの「前回の倍率」一覧"
            desc_txt = f"{g['label']}の「前回の倍率」を{g['unit']}ごとにまとめました（{round_label}の{g['src_doc']}より、{len(rows)}件）。倍率の低い順・高い順、団地ごとの一覧、倍率の読み方。地図から今の募集にそのまま進めます。"
            whole = "県内"
        easy = [s for s in asc if s["n"] >= MIN_ROWS][:3]
        easy_txt = "、".join(f"<b>{esc(s['city'])}</b>（{s['n']}件・中央値{fmt_ratio(s['med'])}倍）" for s in easy)
        cats: dict[str, list] = {}
        for r in rows:
            cats.setdefault(short_cat(r.get("category") or ""), []).append(r["ratio_prev"])
        cat_med = sorted(((c, statistics.median(v)) for c, v in cats.items() if len(v) >= 10 and c), key=lambda x: -x[1])
        cat_txt = (f'<p>区分で見ると、前回の中央値は {"、".join(f"{esc(c)} {fmt_ratio(m)}倍" for c, m in cat_med)}でした（10件以上ある区分だけ）。同じ地域でも、区分によって倍率に差がありました。</p>'
                   if len(cat_med) >= 2 else "")
        desc3 = [s for s in desc if s["n"] >= 3]
        low = sorted(rows, key=lambda r: (r["ratio_prev"], -(r.get("units") or 0)))[:TOP_N]
        high = sorted(rows, key=lambda r: (-r["ratio_prev"], -(r.get("units") or 0)))[:TOP_N]
        crumb_me = "前回の倍率" if op == "toei" else f'<a href="/bairitsu/">前回の倍率</a> › {esc(g["pref"])}'
        h = head(title, desc_txt, g["base"], f'<script type="application/ld+json">{ld_json(title, desc_txt, g["base"], data_date, official_urls)}</script>\n')
        h += f"""  <p class="crumb"><a href="/">カチトリ住まい</a> › {crumb_me}</p>
{pr_note}  <div class="sheet">
    <h1>{esc(h1)}</h1>
    <p class="meta">データ {esc(data_date)} 時点 ／ 出どころ：{esc(round_label)}の{esc(g["src_doc"])}（ページ末尾）</p>
    <div class="lead">
      <p>{esc(g["body"])}の倍率は、団地ごとに大きく違います。前回は、{easy_txt}が、件数も多く当たりやすい地域でした。{whole}全体の中央値（真ん中の値）は <b>{fmt_ratio(X["med"])}倍</b>です。</p>
      <p>このページでは、{esc(g["src_short"])}（{esc(round_label)}）に載っている<b>団地{len(rows)}件の「前回の倍率」</b>を、{esc(g["unit"])}ごとにまとめました。</p>
    </div>
    <ul class="summary">
      <li>倍率が低い{esc(g["unit"])}から順に並べた表。狙い目の{esc(g["unit"])}が上から分かり、名前を押すと団地ごとの表に進めます</li>
      <li>{whole}全体で倍率が低かった団地・高かった団地、それぞれ{TOP_N}件</li>
      <li>数字は「前回」の結果。次の募集で同じになるとは限りません</li>
    </ul>
    <div class="map-cta">
      <a class="btn" href="/">地図で今の募集を見る</a>
      <a class="btn ghost" href="{g["howto"][0]}"{"" if op == "toei" else ' target="_blank" rel="noopener"'}>{g["howto"][1]}</a>
    </div>

    <h2>{esc(g["unit"])}ごとの倍率（低い順）</h2>
    <p>中央値は「真ん中の団地の倍率」です。極端に高い団地が1つあっても引っ張られません。</p>
    {city_table(g, asc)}
    <p class="hint">件数は、倍率の数字がある団地（住戸区分）の数です。倍率の無い団地（前回募集が無かったなど）は数えていません。同じ団地でも、間取りや世帯の区分ごとに1件と数えます。＊印は件数が1〜2件で、目安にしかなりません。</p>

    <h2>倍率が高い{esc(g["unit"])}（件数3件以上・上位10）</h2>
    {city_table(g, desc3[:10])}
    {cat_txt}

    <h2>{whole}で倍率が低かった団地（{TOP_N}件）</h2>
    <p>当たりやすかった団地です。地図で駅からの距離や築年と合わせて見てください。</p>
    {listing_table(low, with_city=True)}
    {f'<p class="hint">{g["table_note"]}</p>' if g["table_note"] else ""}

    <h2>{whole}で倍率が高かった団地（{TOP_N}件）</h2>
    {listing_table(high, with_city=True)}
    {reading_block(g["unit"][0])}
    <h2>落選したときの次の手</h2>
    {g["extra"]}
    {cards_block("", g["pref"])}
    {job_block(idx_area)}
    {next_block(g)}

    <h2>{esc(g["unit"])}ごとのページ</h2>
    {chip_row(X)}
    <p class="hint">倍率のある団地が{MIN_ROWS}件以上の{esc(g["unit"])}だけページがあります。ほかの{esc(g["unit"])}は上の表で見てください。</p>
    {other_group_block(op)}
    <div class="map-cta">
      <a class="btn" href="/">地図で今の募集を見る</a>
      <a class="btn ghost" href="{g["howto"][0]}"{"" if op == "toei" else ' target="_blank" rel="noopener"'}>{g["howto"][1]}</a>
    </div>
    {sources_block(g, official_urls, data_date, round_label)}
  </div>
"""
        h += FOOT.replace("{VER}", VER)
        (outdir / "index.html").write_text(h, encoding="utf-8")
        made.append(g["base"])

        # ---- 市区ごとのページ ----
        for s in asc:
            if not s["page"]:
                continue
            city = s["city"]
            rs = sorted(X["by_city"][city], key=lambda r: (r["ratio_prev"], -(r.get("units") or 0)))
            rank = asc.index(s) + 1
            kind = "都営住宅" if op == "toei" else "県営住宅"
            title = f"{city}の{kind} 前回の倍率｜団地ごとの一覧（低い順）と当たりやすさ"
            desc_txt = f"{city}の{kind}の「前回の倍率」を団地ごとに一覧にしました（{round_label}の{g['src_doc']}より、{s['n']}件）。中央値{fmt_ratio(s['med'])}倍、最低{fmt_ratio(s['lo'])}倍〜最高{fmt_ratio(s['hi'])}倍。地図で{city}の今の募集にそのまま進めます。"
            path = f"{g['base']}{s['slug']}.html"
            ones = sum(1 for r in rs if r["ratio_prev"] <= 1)
            lows = rs[:3]
            lows_li = "".join(f"<li><b>{esc(short_name(r['name']))}</b>（{esc(short_cat(r.get('category') or '').replace('（', '・').replace('）', ''))}）{fmt_ratio(r['ratio_prev'])}倍</li>" for r in lows)
            lowest_txt = "、".join(f"{esc(short_name(r['name']))}（{fmt_ratio(r['ratio_prev'])}倍）" for r in lows)
            faq_next = ("都営住宅の定期募集は例年2月・5月・8月・11月ごろです。次の日付は東京都の発表を待ってください。始まる時期は地図の「カレンダー」で確かめられます。"
                        if op == "toei" else "神奈川の県営住宅の定期募集は年2回（5月・11月）です。ほかに、原則先着順の常時募集もあります。")
            faq = f"""
    <h2>よくある問い</h2>
    <div class="faq">
      <details><summary>{esc(city)}で前回、倍率が低かった団地は？</summary><p>{lowest_txt}でした。団地ごとの表の上から順に、倍率が低い団地です。</p></details>
      <details><summary>次の募集はいつ？</summary><p>{faq_next}</p></details>
      <details><summary>この倍率で、次も当たりやすいと言える？</summary><p>言えません。倍率は前回の結果です。募集のたびに変わります。</p></details>
    </div>"""
            under3 = sum(1 for r in rs if r["ratio_prev"] <= 3)
            fam = [r for r in rs if r.get("persons") and "単身" not in r["persons"]]
            sgl = [r for r in rs if r.get("persons") and "単身" in r["persons"]]
            who = []
            if fam:
                who.append(f"2人以上で申し込める{len(fam)}件のうち、3倍以下は{sum(1 for r in fam if r['ratio_prev'] <= 3)}件です。")
            if sgl:
                who.append(f"1人で申し込める{len(sgl)}件は、" + ("、".join(f"{esc(short_name(r['name']))}（{fmt_ratio(r['ratio_prev'])}倍）" for r in sgl[:4])) + ("など" if len(sgl) > 4 else "") + "です。")
            who_txt = f"<p>{''.join(who)}</p>" if who else ""
            crumb_up = '<a href="/bairitsu/">前回の倍率</a>' if op == "toei" else f'<a href="/bairitsu/">前回の倍率</a> › <a href="{g["base"]}">{esc(g["pref"])}</a>'
            h = head(title, desc_txt, path, f'<script type="application/ld+json">{ld_json(title, desc_txt, path, data_date, official_urls)}</script>\n')
            h += f"""  <p class="crumb"><a href="/">カチトリ住まい</a> › {crumb_up} › {esc(city)}</p>
{pr_note}  <div class="sheet">
    <h1>{esc(city)}の{kind} 前回の倍率｜団地ごとの一覧</h1>
    <p class="meta">データ {esc(data_date)} 時点 ／ 出どころ：{esc(round_label)}の{esc(g["src_doc"])}（ページ末尾）</p>
    <div class="lead">
      <p>{esc(city)}で前回、倍率が最も低かったのは次の{len(lows)}つです。</p>
      <ul class="lows">{lows_li}</ul>
      <p>{s['n']}件のうち {ones}件は1倍以下で、申し込んだ人がほぼ全員当たりました。3倍以下は {under3}件です。</p>
      <p>倍率の数字がある団地（単身・一般世帯などの区分ごと）は <b>{s['n']}件</b>。倍率の中央値（低い順に並べた真ん中の値）は <b>{fmt_ratio(s['med'])}倍</b>で、{len(stats)}の{esc(g["unit"])}の中で低い方から <b>{rank}番目</b>です。</p>
      {f'<p>{esc(CITY_NOTES[city][0])}（<a href="{esc(CITY_NOTES[city][2])}" target="_blank" rel="noopener">{esc(CITY_NOTES[city][1])}</a>）</p>' if city in CITY_NOTES else ""}
    </div>
    <div class="map-cta">
      <a class="btn" href="/?city={esc(city)}">地図で{esc(city)}の今の募集を見る</a>
      <a class="btn ghost" href="{"/guide/toei-moushikomi.html" if op == "toei" else g["base"]}">{"申し込み方（はじめての人向け）" if op == "toei" else esc(g["label"]) + "の倍率の一覧"}</a>
    </div>

    <h2>{esc(city)}の団地ごとの前回の倍率（低い順）</h2>
    {who_txt}
    {listing_table(rs)}
    <p class="hint">家賃は下限の額です（世帯の収入で変わります）。戸数は、{esc(round_label)}の数です。倍率は、その前の募集のものです。「入居 単身」は1人で申し込める住宅です。{g["table_note"]}</p>
    {reading_block(city[-1])}
    {faq}

    <h2>ほかの{esc(g["unit"])}と比べる</h2>
    <p>{esc(city)}（中央値 {fmt_ratio(s['med'])}倍）は、{len(stats)}の{esc(g["unit"])}の中で低い方から{rank}番目です。</p>
    {bars(asc, city)}
    {city_table(g, asc, me=city)}
    <div class="map-cta">
      <a class="btn" href="/?city={esc(city)}">地図で{esc(city)}の今の募集を見る</a>
      <a class="btn ghost" href="{g["base"]}">{esc(g["unit"])}ごとの一覧に戻る</a>
    </div>

    <h2>落選したときの次の手</h2>
    {g["extra"]}
    {cards_block(city, g["pref"])}
    {job_block(s["slug"] if op == "toei" else f"{op}-{s['slug']}")}
    {sources_block(g, official_urls, data_date, round_label, CITY_NOTES.get(city))}
  </div>
"""
            h += FOOT.replace("{VER}", VER)
            (outdir / f"{s['slug']}.html").write_text(h, encoding="utf-8")
            made.append(path)
        print(f"{op}: 倍率あり {len(rows)}件／{g['unit']} {len(stats)}（市区のページ {sum(1 for s in stats if s['page'])}）／全体の中央値 {fmt_ratio(X['med'])}倍／データ {data_date}")

    # ---- sitemap.xml ----
    urls = [("/", today, "daily")]
    for p in sorted(glob.glob(str(ROOT / "guide" / "*.html"))):
        urls.append(("/guide/" + pathlib.Path(p).name, today, "monthly"))
    urls += [(p, today, "weekly") for p in made]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, freq in urls:
        sm.append(f"  <url>\n    <loc>{SITE}{esc(loc)}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>{freq}</changefreq>\n  </url>")
    sm.append("</urlset>\n")
    (ROOT / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")
    print("sitemap.xml:", len(urls), "URL")


if __name__ == "__main__":
    build()
