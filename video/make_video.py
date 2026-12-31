"""再構成したニュース原稿（engine/live/<日付>/N*/out/4_script.md）から、試作のニュース動画を作る。

    python -I video/make_video.py 2026-12-15

・声は VOICEVOX（無料・ローカル）。事前に音声エンジンを起動しておく
・画面：ニュースの題・いま読んでいる段落の文字・その段落の出典表示・「非公開の試作」表示
・出力：video/out/<日付>/news_<日付>.mp4（動画と途中ファイルは GitHub に上げない）
"""
from concurrent.futures import ThreadPoolExecutor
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
    "山本彩": "やまもとさやか", "未年": "ひつじどし", "浜田宏彰上級研究員": "はまだひろあき、じょうきゅうけんきゅういん", "平地": "へいち", "2008年": "にせんはちねん", "NMB48": "エヌエムビーフォーティーエイト", "十二支": "じゅうにし", "九龍塘": "カオルーントン", "浜田宏彰": "はまだひろあき", "unwire.hk": "アンワイヤー・エイチケー", "3日正午": "みっかしょうご", "木の茂った": "きのしげった", "上級研究員": "じょうきゅうけんきゅういん",
    # 固有名詞はカタカナで指定する（ひらがなだと「は」を助詞と取り違えることがある）
    "蓮池透": "ハスイケトオル", "蓮池薫": "ハスイケカオル", "蓮池": "ハスイケ", "柏崎市": "カシワザキシ",
    "柏崎": "カシワザキ", "日本": "ニホン",
    "習近平": "シュウキンペイ", "習主席": "シュウシュセキ", "甘粛省": "カンシュクショウ", "深圳": "シンセン",
    "中央通訊社": "チュウオウツウジンシャ", "環球時報": "カンキュウジホウ", "ANN": "エーエヌエヌ",
    "G20": "ジートゥエンティー", "APEC": "エイペック", "SNS": "エスエヌエス", "双葉社": "フタバシャ",
    "1号": "いちごう", "育成就労": "いくせいしゅうろう", "州兵": "しゅうへい", "通夜": "つや",
    "営まれる": "いとなまれる", "退いて": "しりぞいて", "高市": "たかいち", "mixi": "ミクシィ",
    "目線": "めせん", "東京スポーツ": "とうきょうスポーツ",
    "日本維新の会": "ニッポンイシンノカイ", "荒井": "アライ", "小泉": "コイズミ", "陸上幕僚長": "リクジョウバクリョウチョウ",
    "3等陸尉": "さんとうりくい", "陸自": "りくじ", "松本市": "マツモトシ", "傷害致死": "しょうがいちし",
    "中央日報": "チュウオウニッポウ", "朝鮮日報": "チョウセンニッポウ", "非核三原則": "ひかくさんげんそく",
    "堅持": "けんじ", "安保3文書": "あんぽさんぶんしょ", "1分半": "いっぷんはん", "維新": "イシン",
    # 2026-12-20 分
    "豪快キャプテン": "ゴウカイキャプテン", "M-1グランプリ2026": "エムワングランプリにせんにじゅうろく",
    "第22代": "だいにじゅうにだい", "12663組": "イチマンニセンロッピャクロクジュウサンクミ",
    "クランクイン！": "クランクイン", "内倉": "ウチクラ", "統合幕僚長": "トウゴウバクリョウチョウ",
    "幕僚長": "バクリョウチョウ", "3尉": "さんい", "OB": "オービー", "逐次": "ちくじ", "TBS": "ティービーエス",
    "圏央道": "けんおうどう", "中央道": "ちゅうおうどう", "関東甲信": "かんとうこうしん", "UTY": "ユーティーワイ",
    "19号": "じゅうきゅうごう", "20号": "にじゅうごう", "138号": "ひゃくさんじゅうはちごう", "139号": "ひゃくさんじゅうきゅうごう",
    "もんじゅ": "モンジュ", "MOX": "モックス", "高速増殖原型炉": "こうそくぞうしょくげんけいろ",
    "日本原子力研究開発機構": "ニホンゲンシリョクケンキュウカイハツキコウ", "1.1兆円": "いってんいっちょうえん",
    "英国": "えいこく", "会計検査院": "かいけいけんさいん", "年明け": "トシアケ", "冬用タイヤ": "ふゆようタイヤ",
    # 2026-12-21 分
    "野田圭一": "ノダケイイチ", "大動脈解離": "ダイドウミャクカイリ", "サイボーグ009": "サイボーグゼロゼロナイン",
    "008": "ゼロゼロハチ", "新右衛門": "シンエモン", "一休さん": "いっきゅうさん", "高市首相": "タカイチシュショウ", "もーれつア太郎": "モーレツアタロウ",
    "世界まる見え": "セカイマルミエ", "気さく": "キサク", "1兆1313億円": "イッチョウセンサンビャクジュウサンオクエン",
    "16％": "ジュウロクパーセント", "250日": "ニヒャクゴジュウニチ", "平成28年": "ヘイセイニジュウハチネン",
    "168人": "ヒャクロクジュウハチニン", "321人": "サンビャクニジュウイチニン", "政労使会議": "セイロウシカイギ",
    "遜色": "ソンショク", "黒海": "コッカイ", "AFP": "エーエフピー", "2025年度": "ニセンニジュウゴネンド",
    "参謀本部": "サンボウホンブ", "今月4日": "コンゲツヨッカ", "21日": "ニジュウイチニチ",
    # 2026-12-22 分
    "Qさま!!": "キューサマ", "Smart FLASH": "スマートフラッシュ", "外為特会": "ガイタメトッカイ",
    "外国為替資金特別会計": "ガイコクカワセシキントクベツカイケイ", "3兆円台半ば": "サンチョウエンダイナカバ",
    "グテーレス": "グテーレス", "国連憲章": "コクレンケンショウ", "安保理": "アンポリ", "閣議後": "カクギゴ",
    "FNN": "エフエヌエヌ", "11日": "ジュウイチニチ", "22日": "ニジュウニニチ", "150兆円": "ヒャクゴジュウチョウエン",
    # 2026-12-23 分
    "許されざる者": "ユルサレザルモノ", "硫黄島からの手紙": "イオウジマカラノテガミ", "分娩": "ブンベン",
    "帝王切開": "テイオウセッカイ", "逃亡犯罪人": "トウボウハンザイニン", "上皇后美智子さま": "ジョウコウゴウミチコサマ",
    "上皇さま": "ジョウコウサマ", "愛子さま": "アイコサマ", "信越化学": "シンエツカガク", "商務省": "ショウムショウ",
    "125億円": "ヒャクニジュウゴオクエン", "120億円": "ヒャクニジュウオクエン", "平成以降": "ヘイセイイコウ",
    "一時金": "イチジキン", "信越長汀科技": "シンエツチョウテイカギ", "信越（長汀）科技": "シンエツチョウテイカギ",
    "贛州三徳稀土産業": "こうしゅうさんとくきどさんぎょう", "4.45億元": "ヨンテンヨンゴオクゲン",
    "7355.18万元": "ナナセンサンビャクゴジュウゴテンイチハチマンゲン", "人民元": "ジンミンゲン", "令和10年": "レイワジュウネン",
    # 2026-12-24 分
    "netkeirin": "ネットケイリン", "NBS長野放送": "エヌビーエスナガノホウソウ", "JKA": "ジェイケイエー", "8場": "ハチジョウ",
    "日本海側": "ニホンカイガワ", "太平洋側": "タイヘイヨウガワ", "10年に1度": "ジュウネンニイチド", "8つ": "ヤッツ",
    "暴挙": "ボウキョ", "吉村代表": "ヨシムラダイヒョウ", "乗りものニュース": "ノリモノニュース", "水岡代表": "ミズオカダイヒョウ", "岡本代表": "オカモトダイヒョウ",
    # 2026-12-25 分
    "Aぇ! group": "エエグループ", "CUTIE STREET": "キューティーストリート", "MISIA": "ミーシャ", "Mrs. GREEN APPLE": "ミセスグリーンアップル",
    "NHK": "エヌエイチケー", "紅白歌合戦": "コウハクウタガッセン", "大トリ": "オオトリ", "紅組": "アカグミ", "白組": "シログミ", "第77回": "ダイナナジュウナナカイ",
    "日本版DBS": "ニホンバンディービーエス", "一般参賀": "イッパンサンガ", "お出まし": "おでまし", "1兆6600億円": "イッチョウロクセンロッピャクオクエン",
    "2191億円": "ニセンヒャクキュウジュウイチオクエン", "2110億円": "ニセンヒャクジュウオクエン", "年平均": "ねんへいきん", "1兆8800億円": "イッチョウハッセンハッピャクオクエン", "3320億円": "サンゼンサンビャクニジュウオクエン", "2250億円": "ニセンニヒャクゴジュウオクエン",
    "57％": "ゴジュウナナパーセント", "ハフポストUK版": "ハフポストユーケーバン", "NBCニュース": "エヌビーシーニュース",
    # 2026-12-26 分
    "B'z": "ビーズ", "松本孝弘": "マツモトタカヒロ", "HTB": "エイチティービー", "117便": "ヒャクジュウナナビン", "488本": "ヨンヒャクハチジュウハッポン",
    "8700人": "ハッセンナナヒャクニン", "木原官房長官": "キハラカンボウチョウカン", "小林政調会長": "コバヤシセイチョウカイチョウ", "隠蔽": "インペイ",
    "総大司教": "そうだいしきょう", "聖誕教会": "セイタンキョウカイ", "聖カテリナ教会": "セイカテリナキョウカイ", "陸上幕僚監部": "リクジョウバクリョウカンブ",
    "日本航空": "ニホンコウクウ",
    # 2026-12-27 分
    "204便": "ニヒャクヨビン", "566本": "ゴヒャクロクジュウロッポン", "14万人": "ジュウヨンマンニン", "大山": "ダイセン", "西郷": "サイゴウ", "山陰": "サンイン",
    "東スポWEB": "トウスポウェブ", "かてイェーイ": "カテイェーイ", "CBSニュース": "シービーエスニュース", "UPI通信": "ユーピーアイツウシン",
    "昨日の": "キノウノ", "39人": "サンジュウキュウニン", "平野部": "ヘイヤブ", "日本海テレビ": "ニホンカイテレビ", "一夜": "イチヤ", "今妊娠中": "イマニンシンチュウ", "厚労相": "コウロウショウ", "ガリウム": "がりうむ",
    # 2026-12-28 分
    "東国原": "ひがしこくばる", "英夫": "ヒデオ", "河野俊嗣": "コウノシュンジ", "河野さん": "コウノサン", "右松隆央": "ミギマツタカヒロ", "高階": "タカガイ", "恵美子": "エミコ",
    "関文部科学大臣": "せき、もんぶかがくだいじん", "関前大臣": "セキゼンダイジン", "UMK": "ユーエムケー", "19の市町村": "ジュウキュウノシチョウソン", "7つの町と村": "ナナツノマチトムラ",
    "60.52％": "ロクジュッテンゴーニーパーセント", "日本弁護士連合会": "ニホンベンゴシレンゴウカイ", "2度目": "ニドメ", "民主改革の会": "ミンシュカイカクのかい",
    "解党": "かいとう", "結党": "けっとう", "政党助成法": "セイトウジョセイホウ", "ディアスカネル": "ディアスカネル",
    # 2026-12-29 分
    "藤井空": "フジイソラ", "藤井風": "フジイカゼ", "杏里": "アンリ", "佳子さま": "カコサマ", "秋篠宮家": "あきしののみやけ", "清廉潔白な": "せいれんけっぱくな", "TNND": "ティーエヌエヌディー",
    "約204万円": "ヤクニヒャクヨンマンエン", "国交": "コッコウ", "浜松市": "ハママツシ", "音楽家": "オンガクカ", "第1段階": "ダイイチダンカイ", "ケルン警察": "ケルンケイサツ",
    # 2026-12-30 分
    "Impress Watch": "インプレスウォッチ",
    "堂本光一": "どうもとこういち", "堂本さん": "どうもとさん", "DOMOTO": "どうもと", "第1子": "ダイイッシ", "『SHOCK』": "ショック", "ジェスタ": "ジェスタ", "藤崎町": "ふじさきまち", "津軽北部": "つがるほくぶ", "震度4": "シンドヨン",
    "4.9と": "ヨンテンキュウと", "約339億円": "ヤクサンビャクサンジュウキュウオクエン", "大宮駅": "おおみやえき", "盛岡": "もりおか", "上りの": "ノボリの", "下りは": "クダリは", "東日本放送": "ヒガシニホンホウソウ", "見合わせ": "ミアワセ",
}


def yomi(t):
    for k in sorted(YOMI, key=len, reverse=True):
        t = t.replace(k, YOMI[k])
    return t


def synth(text, out):
    key = f"{SPEAKER}|{SPEED}|{yomi(text)}"          # 読み・声・速さが前回と同じなら、音声を使い回す
    mark = out.with_suffix(".key")
    if out.exists() and mark.exists() and mark.read_text(encoding="utf-8") == key:
        return
    mark.unlink(missing_ok=True)
    q = requests.post(f"{VV}/audio_query", params={"text": yomi(text), "speaker": SPEAKER}, timeout=60)
    q.raise_for_status()
    query = q.json()
    out.with_suffix(".kana").write_text(query.get("kana", ""), encoding="utf-8")
    query.update(speedScale=SPEED, prePhonemeLength=0.15, postPhonemeLength=0.45)
    r = requests.post(f"{VV}/synthesis", params={"speaker": SPEAKER}, json=query, timeout=120)
    r.raise_for_status()
    out.write_bytes(r.content)
    mark.write_text(key, encoding="utf-8")


def concat_wavs(paths, out, tail=0.6, min_sec=0.0):
    data, params = b"", None
    for p in paths:
        with wave.open(str(p)) as w:
            params = w.getparams()
            data += w.readframes(w.getnframes())
    frame = params.sampwidth * params.nchannels
    speech = len(data) / frame / params.framerate
    tail = max(tail, min_sec - speech)  # 画面を読み終えられるよう、表示時間の下限まで無音を足す
    data += b"\x00" * int(params.framerate * tail) * frame
    step = params.framerate // 30 * frame            # 映像の1コマ（1/30秒）の倍数にそろえ、画面と音のずれをなくす
    data += b"\x00" * (-len(data) % step)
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


POOL = ThreadPoolExecutor(max_workers=3)   # 場面ごとの動画化を同時に進める（PCに負担をかけすぎない数）
JOBS = []


def wait_jobs():
    for j in JOBS:
        j.result()          # 失敗した場面があれば、ここで止まる
    JOBS.clear()


def segment(img, wav, out):
    import hashlib
    key = "映像だけ" + hashlib.sha256(img.read_bytes() + wav.read_bytes()).hexdigest()   # 画面と音声が前回と同じなら、作り直さない
    mark = out.with_suffix(".seg")
    if out.exists() and mark.exists() and mark.read_text(encoding="utf-8") == key:
        return
    mark.unlink(missing_ok=True)
    with wave.open(str(wav)) as w:
        n = w.getnframes() * 30 // w.getframerate()              # 音声とちょうど同じ長さのコマ数
    subprocess.run(["ffmpeg", "-y", "-threads", "3", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(img),
                    "-frames:v", str(n), "-an", "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30", str(out)], check=True)
    mark.write_text(key, encoding="utf-8")


def join(segs, work, final):
    """場面の映像をつなぎ、音声は1本にまとめてから付ける（場面ごとに付けると、切り替わりに約0.8秒の余分な無音が入る）。"""
    wait_jobs()
    lst, whole = work / "list.txt", work / "全体の音声.wav"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    with wave.open(str(whole), "wb") as o:
        for i, p in enumerate(segs):
            with wave.open(str(p.with_suffix(".wav"))) as w:
                if not i:
                    o.setparams(w.getparams())
                o.writeframes(w.readframes(w.getnframes()))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(whole), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(final)], check=True)
    whole.unlink()
    print("完成:", final)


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
        min_sec = 0.0
        if sc.get("type") == "checklist":
            text = checklist_summary(sc)
            min_sec = CHECK_MIN_BASE + CHECK_MIN_PER_ROW * len(sc.get("rows", []))
        add(f"{k}_{j:02d}", lambda out, sc=sc: screen_render.render(out, sc, header, title, not PUBLIC),
            sentences(text.replace("\n", "")), min_sec)


CHECK_MIN_BASE, CHECK_MIN_PER_ROW = 3.0, 1.5  # 確認状況の画面を出しておく最低の秒数＝3秒＋1行あたり1.5秒


def checklist_summary(sc):
    """確認状況の一覧を、札の種類ごとに短くまとめた読み上げ文にする（札はプログラムが付けたもの）。"""
    groups = {}
    for r in sc.get("rows", []):
        b = (r.get("badge_auto") or "").replace("発言・", "").replace("発表・", "")
        groups.setdefault(b, []).append(r["text"])

    def names(xs):
        q = [f"「{x}」" for x in xs[:2]]
        return "と".join(q) + ("など" if len(xs) > 2 else "")

    out = []
    if groups.get("複数媒体で確認"):
        out.append(f"{names(groups['複数媒体で確認'])}は、複数の報道機関が伝えています。")
    if groups.get("公的資料で確認"):
        out.append(f"{names(groups['公的資料で確認'])}は、公的な資料で確かめています。")
    if groups.get("本人側の発表で確認"):
        out.append(f"{names(groups['本人側の発表で確認'])}は、本人側の公式の発表で確かめています。")
    if groups.get("報道間で相違"):
        out.append(f"{names(groups['報道間で相違'])}は、報道によって内容が異なります。")
    if groups.get("出典未特定"):
        out.append(f"{names(groups['出典未特定'])}は、伝えた報道機関を特定できていません。")
    if groups.get("1媒体で確認"):
        out.append("残りの項目は、1つの報道機関だけが伝えている情報です。" if out
                   else "ここに挙げた情報は、どれも1つの報道機関だけが伝えているものです。")
    return "".join(out)


def main(date):
    live = ROOT / "engine" / "live" / date
    work = ROOT / "video" / "out" / date
    work.mkdir(parents=True, exist_ok=True)
    m, d_ = date.split("-")[1:]
    day = f"{int(m)}月{int(d_)}日"
    segs = []  # (画像, [文], 読み上げなしの秒数)

    def add(name, img_args, lines, min_sec=0.0):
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
        concat_wavs(wavs, wav, min_sec=min_sec)
        mp4 = work / f"{name}.mp4"
        JOBS.append(POOL.submit(segment, img, wav, mp4))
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
    final = work / f"news_{date}{SUFFIX}.mp4"
    join(segs, work, final)


# 冒頭の説明（2026-12-20 決定。5本の題は画面に出すだけで読み上げない。日付はニュースの対象日）
OPENING = ["この番組は、人間の主観を極力排除するためにAIを活用し、複数の報道機関の情報からニュースを再構築しています。",      # 2026-12-31 番組の理念に合わせた
           "事実と主張を区別し、情報の選定方法や検証ルールはGitHubで公開しています。"]
OPENING_V2 = ["この番組は、複数の報道からAIで事実を抽出し、報道機関や投稿者の主観を極力排除して再構成したニュースです。",
              "制作方法と判断基準は、概要欄のGitHubで公開しています。"]
OPENING_V1 = ["この番組では、あらかじめ定めた手順でニュースを選び、複数の報道機関の情報から事実を抽出し、必要に応じて公的資料も参照しながら、AIによって再構成しています。",
              "報道機関や記者、投稿者自身の主観を極力排除するため、統一されたルールに基づいて制作しています。",
              "情報源の確認状況は画面に表示し、ニュースの選定基準や制作方法は概要欄に記載しています。"]
INTRO = "".join(OPENING[:2])


def add_opening(day, cases, add):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import screen_render
    titles = [TITLES[c.name] for c in cases]
    add("00_open", lambda out: screen_render.render_opening(out, day, titles, not PUBLIC),
        [s for para in OPENING for s in sentences(para)] + [f"それでは、{day}のニュースです。"])


def gate(cases):
    """公開用を作る前の関所：検査が済んでいない、検査後に書き換えられた、問題が残っている場合は作らない。"""
    sys.path.insert(0, str(ROOT / "engine"))
    import engine
    bad = []
    for c in cases:
        p = c / "out" / "5_checks.json"
        k = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        if "止める問題" not in k:
            bad.append(f"{c.name}：v0.8 の検査が済んでいない")
        elif k["検査した原稿"] != engine.fingerprint(str(c)):
            bad.append(f"{c.name}：検査のあとに原稿か画面が変わっている。検査をやり直す")
        bad += [f"{c.name}：{x}" for x in k.get("止める問題", [])]
    if bad:
        sys.exit("公開用の動画は作りません。\n" + "\n".join("  × " + b for b in bad))


def make_public(date, day, live, work, cases, add, segs):
    gate(cases)
    n = len(cases)
    add_opening(day, cases, add)
    desc = ["【動画のタイトル】（アップロード画面の「タイトル」にコピー）",
            f"{day}のニュース｜AIニュース再構築", "",
            "【説明】（ここから下を「説明」にコピー）",
            f"{day}のニュース（{n}本）", "", INTRO,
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
             "・話題は、mixiニュースのアクセスランキング（当日20時時点の総合1位・社会の上位3件・海外1位）から機械的に選び、社会、海外、総合1位の順に流しています。天気予報、スポーツの結果、同じ話題は、公開している基準で自動的に飛ばします（人やAIの好みでは選びません）。",
             "・事実の取り出し、照らし合わせ、原稿づくり、読み上げはAIを使っています。",
             "・一社だけが伝えている情報や、どの報道機関の情報か確認できないものは、その旨を明記しています。",
             "・報道機関や投稿者の意見・推測を、事実として扱いません。当事者の発言は、発言として紹介しています。",
             "・誤りに気づいたら、コメントで教えてください。訂正は固定コメントでお知らせします。",
             "", "■ 選定基準・制作方法・改訂履歴（GitHub）", "https://github.com/ainews-rebuild/ainews-rebuild",
             "", "音声：VOICEVOX:No.7"]
    (work / f"概要欄_{date}.txt").write_text("\n".join(desc), encoding="utf-8")
    final = work / f"news_{date}_公開用.mp4"
    join(segs, work, final)


if __name__ == "__main__":
    PUBLIC = "--public" in sys.argv
    SUFFIX = next((a[len("--suffix="):] for a in sys.argv if a.startswith("--suffix=")), "")
    main([a for a in sys.argv[1:] if not a.startswith("--")][0])
