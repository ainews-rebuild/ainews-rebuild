"""画面表示データ（engine の 6_screen_checked.json）から、場面ごとの画像を描く。

種類：points（短い要点）／timeline（時系列）／parties（当事者ごとの発表）／table（比較表）／
      background（用語・制度の説明）／status（整理：複数報道・一社・当事者・出どころ不明）
報道機関の写真や映像は使わず、文字と図形だけで描く。出典表示はプログラムが作ったもの（credit_auto）を使う。
"""
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FONT_R = "C:/Windows/Fonts/BIZ-UDGothicR.ttc"
FONT_B = "C:/Windows/Fonts/BIZ-UDGothicB.ttc"
BG, PANEL, ACCENT, TEXT, SUB = "#0e1726", "#16233a", "#3fa7d6", "#f2f4f7", "#9fb0c3"
TOP, BOTTOM = 290, H - 130          # 本文を描ける範囲
BADGE_COLOR = {"複数報道一致": "#3ccf8e", "公的資料": "#5fb8e0", "単独報道": "#f5c242",
               "報道で相違": "#ff6b6b", "未確認": "#9aa7b8"}
BADGE_W = 300


def badge_color(b):
    # 確認状況は情報源の数と種類を示すだけ。正誤や善し悪しに見える色分けはしない（全て同じ色）
    return "#c8d3df"


def pill(d, x_right, y, text, size):
    """確認状況のバッジ。右端 x_right に合わせて描く。"""
    f = F(int(size * 0.62), True)
    w = d.textlength(text, font=f) + size * 0.9
    h = size * 1.05
    d.rounded_rectangle([x_right - w, y, x_right, y + h], radius=h / 2, fill=badge_color(text))
    d.text((x_right - w / 2, y + h / 2), text, font=f, fill=BG, anchor="mm")


STATUS_COLOR = {"multi": "#3ccf8e", "single": "#f5c242", "party": "#f59e42", "unknown": "#9aa7b8"}


def F(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)


def wrap(d, text, font, width):
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=font) > width and ch not in "、。」）・":
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    return lines + ([cur] if cur else [])


def frame(header, title, heading, credit, private):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 120], fill=PANEL)
    d.rectangle([0, 116, W, 122], fill=ACCENT)
    d.text((60, 34), header, font=F(40, True), fill=ACCENT)
    if private:
        d.text((W - 60, 40), "非公開の試作（公開不可）", font=F(32), fill="#ff9f1c", anchor="ra")
    d.text((70, 150), title, font=F(40, True), fill=SUB)
    if heading:
        d.rectangle([60, 215, 72, 265], fill=ACCENT)
        d.text((92, 214), heading, font=F(50, True), fill=TEXT)
    if credit:
        d.rectangle([0, H - 110, W, H], fill=PANEL)
        for i, ln in enumerate(wrap(d, credit, F(30), W - 120)[:2]):
            d.text((60, H - 95 + i * 40), ln, font=F(30), fill=SUB)
    return im, d


# 各種類の描画。size を受け取り、描いた最下端の y を返す（dry=True なら描かずに高さだけ測る）
def draw_points(d, sc, size, dry):
    y = TOP + 20
    for r in sc["rows"]:
        lines = wrap(d, r["text"], F(size), W - 300 - BADGE_W)
        if not dry:
            d.rectangle([110, y + size * 0.35, 110 + size * 0.4, y + size * 0.75], fill=ACCENT)
            if r.get("badge_auto"):
                pill(d, W - 100, y + size * 0.1, r["badge_auto"], size)
        for ln in lines:
            if not dry:
                d.text((170, y), ln, font=F(size), fill=TEXT)
            y += int(size * 1.45)
        y += int(size * 0.7)
    return y


def draw_timeline(d, sc, size, dry):
    y, x_line = TOP + 20, 420
    top = y
    if not dry:
        end = draw_timeline(d, sc, size, True)
        d.line([x_line, top + 10, x_line, end - size], fill="#2b4466", width=4)
    for r in sc["rows"]:
        lines = wrap(d, r["text"], F(size), W - x_line - 140 - BADGE_W)
        if not dry:
            if r.get("badge_auto"):
                pill(d, W - 100, y + size * 0.1, r["badge_auto"], size)
            if r.get("when"):
                d.text((x_line - 50, y), r["when"], font=F(size, True), fill=ACCENT, anchor="ra")
            d.ellipse([x_line - 14, y + size * 0.3, x_line + 14, y + size * 0.3 + 28], fill=ACCENT)
        for ln in lines:
            if not dry:
                d.text((x_line + 50, y), ln, font=F(size), fill=TEXT)
            y += int(size * 1.4)
        y += int(size * 0.8)
    return y


def draw_parties(d, sc, size, dry):
    y, wl = TOP + 20, 520
    for r in sc["rows"]:
        lines = wrap(d, r["text"], F(size), W - wl - 260 - BADGE_W)
        h = int(len(lines) * size * 1.4 + size * 0.6)
        if not dry:
            d.rectangle([100, y, W - 100, y + h], fill="#14243d")
            if r.get("badge_auto"):
                pill(d, W - 130, y + size * 0.3, r["badge_auto"], size)
            for i, ln in enumerate(wrap(d, r.get("who", ""), F(size, True), wl - 140)):
                d.text((130, y + size * 0.3 + i * size * 1.3), ln, font=F(size, True), fill=ACCENT)
            d.rectangle([wl + 40, y + 12, wl + 46, y + h - 12], fill="#2b4466")
            for i, ln in enumerate(lines):
                d.text((wl + 80, y + size * 0.3 + i * size * 1.4), ln, font=F(size), fill=TEXT)
        y += h + 18
    return y


def draw_table(d, sc, size, dry):
    n = len(sc["header"])
    total = W - 200 - BADGE_W
    widths = [420, total - 420] if n == 2 else [340, total - 340 - 300, 300]
    xs = [100]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)
    y = TOP + 20
    hh = int(size * 1.6)
    if not dry:
        d.rectangle([100, y, W - 100, y + hh], fill="#1f3354")
        for x, t in zip(xs, sc["header"]):
            d.text((x + 24, y + size * 0.3), t, font=F(int(size * 0.85), True), fill=SUB)
    y += hh
    for r in sc["rows"]:
        cells = [wrap(d, c, F(size), w - 48) for c, w in zip(r["cells"], widths)]
        h = int(max(len(c) for c in cells) * size * 1.4 + size * 0.7)
        if not dry:
            d.rectangle([100, y, W - 100, y + h], outline="#2b4466", width=2)
            if r.get("badge_auto"):
                pill(d, W - 120, y + size * 0.3, r["badge_auto"], size)
            for k, (x, c) in enumerate(zip(xs, cells)):
                for i, ln in enumerate(c):
                    d.text((x + 24, y + size * 0.35 + i * size * 1.4), ln,
                           font=F(size, k == 0), fill=ACCENT if k == 0 else TEXT)
        y += h
    return y


def draw_background(d, sc, size, dry):
    y, wl = TOP + 30, 380
    top = y
    for r in sc["rows"]:
        lines = wrap(d, r["text"], F(size), W - wl - 260)
        if not dry:
            d.text((150, y), r.get("label", ""), font=F(size, True), fill=ACCENT)
            for i, ln in enumerate(lines):
                d.text((wl + 60, y + i * size * 1.4), ln, font=F(size), fill=TEXT)
        y += int(len(lines) * size * 1.4 + size * 0.9)
    if not dry:
        d.rounded_rectangle([110, top - 30, W - 110, y], radius=18, outline="#5fb8e0", width=3)
        d.text((W - 140, top - 22), "前提知識（公的資料）", font=F(26), fill=SUB, anchor="ra")
    return y + 10


def draw_status(d, sc, size, dry):
    cols = sc["columns_rows"]
    gap = 30
    cw = (W - 200 - gap * (len(cols) - 1)) // len(cols)
    bottom = TOP + 20
    for k, col in enumerate(cols):
        x = 100 + k * (cw + gap)
        st = col.get("status")
        color = STATUS_COLOR.get(st if isinstance(st, str) else st[-1], SUB)
        y = TOP + 20
        tl = wrap(d, col["title"], F(int(size * 0.9), True), cw - 40)
        th = int(len(tl) * size * 1.25 + size * 0.6)
        if not dry:
            d.rectangle([x, y, x + cw, y + th], fill=color)
            for i, ln in enumerate(tl):
                d.text((x + 20, y + size * 0.3 + i * size * 1.25), ln, font=F(int(size * 0.9), True), fill=BG)
        y += th + 20
        for r in col["rows"]:
            for i, ln in enumerate(wrap(d, r["text"], F(size), cw - 70)):
                if not dry:
                    if i == 0:
                        d.ellipse([x + 18, y + size * 0.4, x + 18 + size * 0.35, y + size * 0.75], fill=color)
                    d.text((x + 50, y), ln, font=F(size), fill=TEXT)
                y += int(size * 1.35)
            y += int(size * 0.5)
        if not dry:
            d.rectangle([x, TOP + 20, x + cw, max(y, TOP + 20 + th)], outline=color, width=3)
        bottom = max(bottom, y)
    return bottom


def draw_checklist(d, sc, size, dry):
    """情報の確認状況：項目ごとに、確認状況のバッジを左にそろえて並べる。"""
    y, xb = TOP + 20, 120
    bw = 360
    for r in sc["rows"]:
        lines = wrap(d, r["text"], F(size), W - xb - bw - 160)
        if not dry:
            b = r.get("badge_auto", "")
            f = F(int(size * 0.66), True)
            h = size * 1.1
            d.rounded_rectangle([xb, y, xb + bw, y + h], radius=h / 2, fill=badge_color(b))
            d.text((xb + bw / 2, y + h / 2), b, font=f, fill=BG, anchor="mm")
            for i, ln in enumerate(lines):
                d.text((xb + bw + 40, y + i * size * 1.35), ln, font=F(size), fill=TEXT)
        y += int(max(len(lines) * size * 1.35, size * 1.1) + size * 0.55)
    return y


def draw_bars(d, sc, size, dry):
    """横棒の比較図。左端と縮尺をそろえる。segs＝[名前, 数, ""または"cut"]。cut（減る分）は点線の枠で示し、合計に入れない。"""
    x0, width, h = 360, W - 360 - 330, int(size * 2.4)
    full = max(sum(v for _, v, *_ in r["segs"]) for r in sc["rows"])
    y = TOP + 40
    for r in sc["rows"]:
        x = x0
        if not dry:
            d.text((x0 - 40, y + h / 2), r["label"], font=F(size, True), fill=ACCENT, anchor="rm")
        total = 0
        for k, (name, v, *st) in enumerate(r["segs"]):
            w = width * v / full
            cut = bool(st) and st[0] == "cut"
            total += 0 if cut else v
            if not dry:
                if cut:
                    for a in range(int(x) + 6, int(x + w), 18):
                        for yy in (y, y + h):
                            d.line([a, yy, min(a + 10, x + w), yy], fill=TEXT, width=3)
                    for b in range(int(y), int(y + h), 18):
                        d.line([x + w, b, x + w, min(b + 10, y + h)], fill=TEXT, width=3)
                    d.text((x + w / 2, y + h / 2), f"-{v}", font=F(int(size * 0.8), True), fill=TEXT, anchor="mm")
                    d.text((x + w / 2, y - 12), name, font=F(int(size * 0.7)), fill=SUB, anchor="mb")
                else:
                    d.rectangle([x, y, x + w - 4, y + h], fill=("#2f7fb0", "#a9d3ea")[k % 2])
                    if len(r["segs"]) > 1 and d.textlength(f"{name} {v:,}", font=F(size, True)) < w - 12:  # 棒が1本だけ・短いときは右の数字だけ
                        d.text((x + w / 2, y + h / 2), f"{name} {v:,}", font=F(size, True), fill=("#ffffff", BG)[k % 2], anchor="mm")
            x += w
        if not dry:
            d.text((x0 + width + 40, y + h / 2), f"{total:,}{sc.get('unit', '')}", font=F(int(size * 1.35), True), fill=TEXT, anchor="lm")
            if r.get("badge_auto"):
                pill(d, W - 100, y + h + 10, r["badge_auto"], size)
        y += h + int(size * 2.2)
    return y


DRAW = {"bars": draw_bars, "checklist": draw_checklist, "points": draw_points, "timeline": draw_timeline, "parties": draw_parties,
        "table": draw_table, "background": draw_background, "status": draw_status}
START = {"bars": 44, "checklist": 40, "points": 50, "timeline": 44, "parties": 44, "table": 42, "background": 44, "status": 38}


def render(out, sc, header, title, private):
    im, d = frame(header, title, sc.get("heading", ""), sc.get("credit_auto", ""), private)
    fn = DRAW[sc["type"]]
    size = START[sc["type"]]
    while size > 24 and fn(d, sc, size, True) > BOTTOM:
        size -= 2
    fn(d, sc, size, False)
    im.save(out)


def render_opening(out, day, titles, private):
    """冒頭：番組趣旨を読み上げている間、その日のニュースの一覧（こちらで書いた題）を表示する。"""
    im, d = frame("AIニュース再構築", f"{day}のニュース", "", "", private)
    d.text((92, 214), "お伝えするニュース", font=F(50, True), fill=TEXT)
    d.rectangle([60, 215, 72, 265], fill=ACCENT)
    y = TOP + 30
    for k, t in enumerate(titles, 1):
        d.ellipse([110, y + 6, 166, y + 62], fill=ACCENT)
        d.text((138, y + 34), str(k), font=F(36, True), fill=BG, anchor="mm")
        lines = wrap(d, t, F(46), W - 380)
        for i, ln in enumerate(lines):
            d.text((200, y + i * 62), ln, font=F(46), fill=TEXT)
        y += 62 * len(lines) + 46
    d.rectangle([0, H - 110, W, H], fill=PANEL)
    d.text((60, H - 80), "情報源の確認状況は各場面に表示しています。選定基準と制作方法は概要欄に記載しています。",
           font=F(30), fill=SUB)
    im.save(out)
