"""見方と事実の区別（v0.10）：見出しの言葉のうち、報道側の見方や、根拠が当事者の発表だけのものを、ナレーションで一言示すときの検査。

記録は out/7_note.json に1話題1つ：
 {"kind": 種類, "source": 材料ID, "word": 見出しの言葉, "text": ナレーションの文, "confirmed": [確認できた情報のID], "hide_word": 言葉を繰り返さないか}
"""
import json, os, re, unicodedata

KINDS = {"当事者だけ": "根拠が当事者の発表・発言しか確認できない", "評価": "報道側の評価・見方", "断定": "まだ決まっていないことの断定",
         "範囲": "だれ・いつ・どこまでがあいまい", "人物": "人物への評価（言葉は繰り返さない）"}
BANNED = r"間違い|誤報|偏向|意図|印象操作|プロパガンダ|悪質|誘導|マスコミ|ねつ造|捏造|デマ"


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def check(note, script, src, adopted):
    """問題の一覧を返す。空なら合格。"""
    p, t = [], note.get("text", "")
    s = src.get(note.get("source"))
    if note.get("kind") not in KINDS:
        p.append(f"種類「{note.get('kind')}」は決まりにない")
    if s is None or s["kind"] != "article" or s.get("origin") in ("不明", "検索要約"):
        p.append("もとの見出しの報道機関が特定できない")
    elif not note.get("word") or norm(note["word"]) not in norm(s["text"]):
        p.append(f"「{note.get('word')}」が見出しにない")
    if not t or norm(t) not in norm(script):
        p.append("記録した一言が、原稿と違う")
    if "見出し" not in t:
        p.append("「見出し」の話だと言っていない")
    if "確認できた" not in t:
        p.append("確認できたことを言っていない")
    if note.get("kind") == "当事者だけ" and not ("だけです" in t and "今回確認できた" in t):
        p.append("「今回確認できた」「だけです」がそろっていない")
    if not note.get("confirmed") or set(note["confirmed"]) - set(adopted):
        p.append("確認できた情報が、情報表にない")
    if re.search(BANNED, t):
        p.append("報道の良し悪しや意図を決めつける言葉がある")
    names = {n for x in src.values() if x["kind"] == "article" for n in (x.get("producer"), x.get("platform")) if n and len(n) > 1}
    p += [f"報道機関の名前「{n}」を出している" for n in sorted(names) if n in t]
    if (note.get("hide_word") or note.get("kind") == "人物") and norm(note.get("word", "")) in norm(t):
        p.append("人物を評価する言葉を繰り返している")
    return p


def check_case(case_dir, script, src, adopted):
    f = os.path.join(case_dir, "out", "7_note.json")
    if not os.path.exists(f):
        return []
    return check(json.load(open(f, encoding="utf-8")), script, src, adopted)
