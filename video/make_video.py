"""再構成したニュース原稿（engine/live/<日付>/N*/out/4_script.md）から、試作のニュース動画を作る。

    python -I video/make_video.py 2026-12-15

・声は VOICEVOX（無料・ローカル）。事前に音声エンジンを起動しておく
・画面：ニュースの題・いま読んでいる段落の文字・その段落の出典表示・「非公開の試作」表示
・出力：video/out/<日付>/news_<日付>.mp4（動画と途中ファイルは GitHub に上げない）
"""
import io, json, re, subprocess, sys, wave
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
VV = "http://127.0.0.1:50021"
SPEAKER = 30          # No.7 アナウンス（クレジット表記「VOICEVOX:No.7」）
SPEED = 1.0
SUFFIX = ""
PUBLIC = False        # --public を付けると「非公開」表示を外し、公開用の説明と概要欄の文を作る
W, H = 1920, 1080
FONT_R = "C:/Windows/Fonts/BIZ-UDGothicR.ttc"
FONT_B = "C:/Windows/Fonts/BIZ-UDGothicB.ttc"
BG, ACCENT, TEXT, SUB = "#0e1726", "#3fa7d6", "#f2f4f7", "#9fb0c3"

# 各ニュースの題（見出しの転載にならないよう、こちらで書き起こしたもの）。video/titles.json に置く
TITLES = json.loads((Path(__file__).resolve().parent / "titles.json").read_text(encoding="utf-8"))
# 読み上げだけ直す（画面の文字はそのまま）
YOMI = {
    # 固有名詞はカタカナで指定する（ひらがなだと「は」を助詞と取り違えることがある）
    "蓮池透": "ハスイケトオル", "蓮池薫": "ハスイケカオル", "蓮池": "ハスイケ", "柏崎市": "カシワザキシ",
    "柏崎": "カシワザキ", "日本": "ニホン",
    "習近平": "シュウキンペイ", "習主席": "シュウシュセキ", "甘粛省": "カンシュクショウ", "深圳": "シンセン",
    "中央通訊社": "チュウオウツウジンシャ", "環球時報": "カンキュウジホウ", "ANN": "エーエヌエヌ",
    "G20": "ジートゥエンティー", "APEC": "エイペック", "SNS": "エスエヌエス", "双葉社": "フタバシャ",
    "1号": "いちごう", "育成就労": "いくせいしゅうろう", "州兵": "しゅうへい", "通夜": "つや",
    "営まれる": "いとなまれる", "退いて": "しりぞいて", "高市": "たかいち", "mixi": "ミクシィ",
    "目線": "めせん", "東京スポーツ": "とうきょうスポーツ",
    "日本維新の会": "ニッポンイシンノカイ", "荒井": "アライ", "小泉": "コイズミ", "陸上幕僚長": "りくじょうばくりょうちょう",
    "3等陸尉": "さんとうりくい", "陸自": "りくじ", "松本市": "マツモトシ", "傷害致死": "しょうがいちし",
    "中央日報": "チュウオウニッポウ", "朝鮮日報": "チョウセンニッポウ", "非核三原則": "ひかくさんげんそく",
    "堅持": "けんじ", "安保3文書": "あんぽさんぶんしょ", "1分半": "いっぷんはん", "維新": "イシン",
}


def yomi(t):
    for k in sorted(YOMI, key=len, reverse=True):
        t = t.replace(k, YOMI[k])
    return t


def synth(text, out):
    q = requests.post(f"{VV}/audio_query", params={"text": yomi(text), "speaker": SPEAKER}, timeout=60)
    q.raise_for_status()
    query = q.json()
    out.with_suffix(".kana").write_text(query.get("kana", ""), encoding="utf-8")
    query.update(speedScale=SPEED, prePhonemeLength=0.15, postPhonemeLength=0.45)
    r = requests.post(f"{VV}/synthesis", params={"speaker": SPEAKER}, json=query, timeout=120)
    r.raise_for_status()
    out.write_bytes(r.content)


def concat_wavs(paths, out, tail=0.6):
    data, params = b"", None
    for p in paths:
        with wave.open(str(p)) as w:
            params = w.getparams()
            data += w.readframes(w.getnframes())
    data += b"\x00" * int(params.framerate * tail) * params.sampwidth * params.nchannels
    with wave.open(str(out), "wb") as w:
        w.setparams(params)
        w.writeframes(data)


def wrap(draw, text, font, width):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > width and ch not in "、。」）":
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    return lines + ([cur] if cur else [])


def card(out, title, body, credit, header, big=False):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 120], fill="#16233a")
    d.rectangle([0, 116, W, 122], fill=ACCENT)
    d.text((60, 34), header, font=ImageFont.truetype(FONT_B, 40), fill=ACCENT)
    if not PUBLIC:
        d.text((W - 60, 40), "非公開の試作（公開不可）", font=ImageFont.truetype(FONT_R, 32), fill="#ff9f1c", anchor="ra")
    y = 170
    if title:
        f = ImageFont.truetype(FONT_B, 72 if big else 50)
        for ln in wrap(d, title, f, W - 160):
            d.text((80, y), ln, font=f, fill=TEXT)
            y += 96 if big else 70
        y += 30
    if body:
        f = ImageFont.truetype(FONT_R, 44)
        for ln in wrap(d, body, f, W - 180):
            d.text((90, y), ln, font=f, fill=TEXT)
            y += 66
    if credit:
        d.rectangle([0, H - 110, W, H], fill="#16233a")
        f = ImageFont.truetype(FONT_R, 32)
        for i, ln in enumerate(wrap(d, credit, f, W - 120)[:2]):
            d.text((60, H - 92 + i * 42), ln, font=f, fill=SUB)
    im.save(out)


def segment(img, wav, out):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(img),
                    "-i", str(wav), "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", str(out)], check=True)


def parse(script):
    paras = []
    for block in re.split(r"\n\s*\n", script.strip()):
        lines = [l for l in block.splitlines() if l.strip()]
        credit = next((l.replace("［画面］", "").strip() for l in lines if l.startswith("［画面］")), "")
        text = "".join(l for l in lines if not l.startswith("［画面］"))
        paras.append((text, credit))
    return paras


def sentences(text):
    return [s for s in re.split(r"(?<=。)", text) if s.strip()]


def case_scenes(k, c, title, header, add):
    """1本のニュースの場面を足す。画面データ（6_screen_checked.json）があれば v0.3 の図表表示、なければ従来の原稿表示。"""
    add(f"{k}_00_title", (title, "", "", header, True), [title.replace("、", "。") + "。"])
    script = (c / "out" / "4_script.md").read_text(encoding="utf-8")
    scr = c / "out" / "6_screen_checked.json"
    if not scr.exists():
        for j, (text, credit) in enumerate(parse(script), 1):
            add(f"{k}_{j:02d}", (title, text, credit, header), sentences(text))
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import screen_render
    paras = [p for p in re.split(r"\n\s*\n", script.strip()) if p.strip()]
    scenes = json.loads(scr.read_text(encoding="utf-8"))["scenes"]
    assert len(paras) == len(scenes), f"{c.name}: 段落と場面の数が違う"
    for j, (text, sc) in enumerate(zip(paras, scenes), 1):
        add(f"{k}_{j:02d}", lambda out, sc=sc: screen_render.render(out, sc, header, title, not PUBLIC),
            sentences(text.replace("\n", "")))


def main(date):
    live = ROOT / "engine" / "live" / date
    work = ROOT / "video" / "out" / date
    work.mkdir(parents=True, exist_ok=True)
    m, d_ = date.split("-")[1:]
    day = f"{int(m)}月{int(d_)}日"
    segs = []  # (画像, [文], 読み上げなしの秒数)

    def add(name, img_args, lines):
        img = work / f"{name}.png"
        if callable(img_args):
            img_args(img)
        else:
            card(img, *img_args)
        wavs = []
        for i, s in enumerate(lines):
            p = work / f"{name}_{i:02d}.wav"
            synth(s, p)
            wavs.append(p)
        wav = work / f"{name}.wav"
        concat_wavs(wavs, wav)
        mp4 = work / f"{name}.mp4"
        segment(img, wav, mp4)
        segs.append(mp4)

    cases = sorted(p for p in live.iterdir() if p.is_dir() and p.name in TITLES)
    if PUBLIC:
        return make_public(date, day, live, work, cases, add, segs)
    add_opening(day, cases, add)
    for k, c in enumerate(cases, 1):
        case_scenes(k, c, TITLES[c.name], f"{day}のニュース　{k}／{len(cases)}", add)
    add("99_end", ("以上、" + f"{day}のニュースでした", "この動画は、複数の報道を照らし合わせて事実を整理した試作です。"
                   "出典は各場面の下に表示しています。どの報道機関の情報か確認できないものは、その旨をお伝えしています。",
                   "音声：VOICEVOX:No.7", "AIニュース再構築", True),
        [f"以上、{day}のニュースでした。"])
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    final = work / f"news_{date}{SUFFIX}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(final)], check=True)
    print("完成:", final)


# 冒頭の説明（2026-12-20 決定。5本の題は画面に出すだけで読み上げない。日付はニュースの対象日）
OPENING = ["この番組では、あらかじめ定めた手順でニュースを選び、複数の報道機関の情報から事実を抽出し、必要に応じて公的資料も参照しながら、AIによって再構成しています。",
           "報道機関や記者、投稿者自身の主観を極力排除するため、統一されたルールに基づいて制作しています。",
           "情報源の確認状況は画面に表示し、ニュースの選定基準や制作方法は概要欄に記載しています。"]
INTRO = "".join(OPENING[:2])


def add_opening(day, cases, add):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import screen_render
    titles = [TITLES[c.name] for c in cases]
    add("00_open", lambda out: screen_render.render_opening(out, day, titles, not PUBLIC),
        [s for para in OPENING for s in sentences(para)] + [f"それでは、{day}のニュースです。"])


def make_public(date, day, live, work, cases, add, segs):
    n = len(cases)
    add_opening(day, cases, add)
    desc = [f"{day}のニュース（{n}本）", "", INTRO,
            "選び方と作り方は、この下に書いています。", ""]
    for k, c in enumerate(cases, 1):
        title = TITLES[c.name]
        header = f"{day}のニュース　{k}／{n}"
        case_scenes(k, c, title, header, add)
        credits = []
        scr = c / "out" / "6_screen_checked.json"
        if scr.exists():
            creds = [s["credit_auto"] for s in json.loads(scr.read_text(encoding="utf-8"))["scenes"]]
        else:
            creds = [cr for _, cr in parse((c / "out" / "4_script.md").read_text(encoding="utf-8"))]
        for credit in creds:
            for part in re.split(r"[／]", credit.replace("出典：", "")):
                part = re.sub(r"^[^：]*：", "", part) if "：" in part else part
                for name in re.split(r"・", part):
                    if name and name not in credits:
                        credits.append(name)
        desc.append(f"{k}. {title}")
        desc.append("　出典：" + "、".join(credits))
    add("99_end", (f"以上、{day}のニュースでした",
                   "各場面の下に出典を表示しています。どの報道機関の情報か確認できないものは、その旨をお伝えしています。",
                   "音声：VOICEVOX:No.7", "AIニュース再構築", True),
        [f"以上、{day}のニュースでした。"])
    desc += ["", "■ 作り方",
             "・話題は、人が夜の定時ニュースとmixiニュースのランキングを見て、決まった順番で記録しています（人の好みでは選びません）。",
             "・事実の取り出し、照らし合わせ、原稿づくり、読み上げはAIを使っています。",
             "・一社だけが伝えている情報や、どの報道機関の情報か確認できないものは、その旨を明記しています。",
             "・意見や推測は扱いません。",
             "・誤りに気づいたら、コメントで教えてください。訂正は固定コメントでお知らせします。",
             "", "音声：VOICEVOX:No.7"]
    (work / f"概要欄_{date}.txt").write_text("\n".join(desc), encoding="utf-8")
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    final = work / f"news_{date}_公開用.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(final)], check=True)
    print("完成:", final)


if __name__ == "__main__":
    PUBLIC = "--public" in sys.argv
    SUFFIX = next((a[len("--suffix="):] for a in sys.argv if a.startswith("--suffix=")), "")
    main([a for a in sys.argv[1:] if not a.startswith("--")][0])
