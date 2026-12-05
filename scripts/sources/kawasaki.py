"""川崎市営住宅：常時募集（申込順）の「募集住戸一覧」PDF と、定期募集（抽選）の日程を読む。
入口（川崎市住宅供給公社。2026-12-05 に市のページ city.kawasaki.jp/500/page/0000191069.html が404になり、公社のページに戻した）:
  常時募集: https://www.kawasaki-jk.or.jp/shiei/subpage/page5.php （募集住戸一覧PDF。毎週火曜更新）
  定期募集: https://www.kawasaki-jk.or.jp/shiei/subpage/page4.php （年4回 6・9・12・3月。「しおり配布・申込期間」「抽選日」）
定期募集の住戸ごとの一覧（募集住戸編）は申込期間中だけ出るので、ここでは募集の予定（日程）だけを作る。
"""
from __future__ import annotations
import re, html as H, datetime, urllib.parse
import pdfplumber
from . import common as C

OP = "kawasaki"
PREF = "神奈川県"
PAGE = "https://www.kawasaki-jk.or.jp/shiei/subpage/page5.php"
TEIKI = "https://www.kawasaki-jk.or.jp/shiei/subpage/page4.php"
KEYS = {"room": "部屋番号", "area": "住戸面積", "built": "竣工", "rent": "使用料", "ev": "ｴﾚﾍﾞｰﾀｰ", "gas": "ガス", "memo": "備考"}


def teiki_round(today: datetime.date):
    """定期募集のページから、次の（または受付中の）回の日程を読む。読めなければ None。"""
    html = C.read_text(C.fetch(TEIKI, subdir=OP, name="teiki.html", refresh=True))
    t = H.unescape(re.sub(r"<[^>]+>", "", html))
    t = re.sub(r"[\s\u3000]+", "", C.z2h(t))
    m = re.search(r"第(\d)回[(（](\d{1,2})月[)）]募集", t)
    d = re.search(r"申込期間令和(\d+)年(\d{1,2})月(\d{1,2})日(?:[(（].[)）])?[～〜~-](?:令和(\d+)年)?(\d{1,2})月(\d{1,2})日", t)
    if not (m and d):
        return None
    y1 = 2018 + int(d.group(1))
    m1, d1, m2, d2 = int(d.group(2)), int(d.group(3)), int(d.group(5)), int(d.group(6))
    y2 = 2018 + int(d.group(4)) if d.group(4) else (y1 + 1 if m2 < m1 else y1)
    r = {"id": f"{OP}-{y1}-{m1:02d}", "operator": OP, "label": f"川崎市営住宅 {int(m.group(2))}月定期募集（第{m.group(1)}回）",
         "kind": "抽選・郵送または持参・インターネット申込", "apply_from": f"{y1}-{m1:02d}-{d1:02d}", "apply_to": f"{y2}-{m2:02d}-{d2:02d}",
         "url": TEIKI, "note": "年4回（6・9・12・3月）。募集する住戸の一覧（募集住戸編）は申込期間中に公社のページに出る"}
    lt = re.compile(r"抽選日令和(\d+)年(\d{1,2})月(\d{1,2})日").search(t, d.end())   # 申込期間のすぐ後の抽選日（前の回の抽選日も同じページにある）
    if lt:
        r["lottery"] = f"{2018 + int(lt.group(1))}-{int(lt.group(2)):02d}-{int(lt.group(3)):02d}"
    if r["apply_to"] < today.isoformat():
        return None   # 終わった回（ページがまだ前の回のまま）
    return r


def run(today: datetime.date):
    listings, rounds, notes = [], [], []
    html = C.read_text(C.fetch(PAGE, subdir=OP, refresh=True))
    pdfs = [urllib.parse.urljoin(PAGE, u) for u in re.findall(r'href="([^"]+\.pdf)"', html)]
    # 「募集住戸一覧」は日付入りファイル名（例 boshujuukohenn/20261201.pdf、前は 08_20261102.pdf）。複数あれば日付が新しいもの
    cand = sorted([u for u in pdfs if re.search(r"(?:/|_)\d{8}\.pdf$", u) and ("boshujuuko" in u or re.search(r"/\d+_\d{8}\.pdf$", u))],
                  key=lambda u: re.search(r"(\d{8})\.pdf$", u).group(1), reverse=True)
    rid = f"{OP}-anytime"
    rounds.append({"id": rid, "operator": OP, "label": "川崎市営住宅 常時募集（申込順）", "kind": "先着順・公社窓口で申込", "anytime": True,
                   "url": PAGE, "note": "定期募集で応募がなかった住戸。一覧は毎週火曜に更新"})
    try:
        tr = teiki_round(today)
        if tr:
            rounds.append(tr)
        else:
            notes.append("川崎市営：定期募集の次の日程が読めない（終わった回のまま、またはページの形が変わった）")
    except Exception as e:   # 定期の日程が読めなくても、常時募集の物件は出す
        notes.append(f"川崎市営：定期募集のページを読めない {type(e).__name__}: {e}")
    if not cand:
        notes.append("川崎市営：募集住戸一覧PDFのリンクが見つからない")
        return listings, rounds, {"expect_listings": True, "notes": notes}
    url = cand[0]
    path = C.fetch(url, subdir=OP, name=url.rsplit("/", 1)[-1])
    with pdfplumber.open(path) as pdf:
        for pi, pg in enumerate(pdf.pages):
            for tb in pg.extract_tables():
                name = addr = access = ""
                idx = None
                for row in tb:
                    cells = [(c or "").replace("\n", "").strip() for c in row]
                    joined = "".join(cells).replace(" ", "")
                    if "住宅の所在地" in joined:
                        name = cells[0] or name
                        addr = next((c for c in cells[2:] if c and "所在地" not in c.replace(" ", "")), "")
                        continue
                    if "最寄りの交通機関" in joined:
                        access = next((c for c in cells[2:] if c and "交通機関" not in c.replace(" ", "")), "")
                        continue
                    if "部屋番号" in joined:
                        idx = C.header_index(cells, KEYS)
                        if not all(k in idx for k in ("room", "rent")):
                            raise C.SourceError(f"募集住戸一覧の列が足りない: {cells}")
                        continue
                    if idx and cells[idx["room"]] and re.match(r"^[\dA-Za-z]+-\d+", C.z2h(cells[idx["room"]])):
                        g = lambda k: cells[idx[k]] if k in idx and idx[k] < len(cells) else ""
                        rent_min, rent_max = C.rent_range(g("rent"))
                        room = C.z2h(g("room"))
                        ward = re.match(r"^(.*?区)", C.z2h(addr))
                        area = C.to_float(g("area"))
                        listings.append(C.listing(
                            id=f"{rid}-{name}-{room}", operator=OP, round_id=rid, category="先着順", subtype="常時募集",
                            name=name, pref=PREF, city=("川崎市" + ward.group(1)) if ward else "川崎市", address="川崎市" + addr,
                            access=access, units=1, floor=room, area_text=str(area or ""), area_min=area, area_max=area,
                            rent_min=rent_min, rent_max=rent_max, built=g("built"), built_from=C.built_year(g("built")),
                            elevator=g("ev") in ("○", "〇", "有"), spec=g("memo"), official_url=PAGE,
                            pdf_url=f"{url}#page={pi + 1}", pdf_page=str(pi + 1),
                        ))
    if not listings:
        raise C.SourceError(f"募集住戸一覧PDFを読んだが0件: {url}")
    return listings, rounds, {"expect_listings": True, "notes": notes}
