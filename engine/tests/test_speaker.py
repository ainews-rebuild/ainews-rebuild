"""発言の検査の試験。党・人物・発言はすべて架空。 使い方: python -I engine/tests/test_speaker.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import speaker_check as S
S.PARTY.update({"青空": "青空", "若葉": "若葉"})
HEAD = "「納得できない」「意見の切り捨て」 図書館統合に青空党や若葉党は不満（架空新聞）"


def one(text, quote, speaker, kind="article", about="図書館の統合", **k):
    src = {"A": {"name": "架空", "kind": kind, "text": text}}
    items = {"A-1": {"id": "A-1", "source": "A", "quote": quote}}
    c = {"id": "C1", "topic": "発言", "type": "statement", "speaker": speaker, "about": about,
         "variants": [{"value": "x", "items": ["A-1"]}], **k}
    return S.check_speakers([c], items, src, True)


CASES = [  # 名前, 止まるべきか, 結果
    ("2つの党をまとめて発言者にする", True, one(HEAD, "「意見の切り捨て」", "青空党や若葉党")),
    ("複数の党の見出しから1つの党を選ぶ", True, one(HEAD, "「意見の切り捨て」", "若葉党")),
    ("見出しに名前がない", True, one("市の担当者「私の判断」", "「私の判断」", "山田市長")),
    ("何についての発言かがない", True, one("山田市長「私の判断」", "「私の判断」", "山田市長", about="")),
    ("名前と言葉が別の行にある", True, one("山田市長が会見\n「私の判断」と担当者", "「私の判断」", "山田市長")),
    ("名前と言葉がそろっている", False, one("山田市長「私の判断」", "「私の判断」", "山田市長")),
    ("複数の党の見出しでも、名前に直接ついた言葉", False, one("若葉党の森代表「急ぎすぎだ」 青空党は賛成", "「急ぎすぎだ」", "若葉党の森代表")),
    ("党の公式サイトで本人を確認", False, one("森代表は、意見の切り捨てにつながると述べた。青空党にも協力を求めた。", "意見の切り捨てにつながる", "若葉党の森代表", kind="official")),
    ("別の呼び方を明示", False, one("市トップ「私の判断」", "「私の判断」", "山田市長", speaker_alias=["市トップ"])),
]
bad = 0
for name, stop, (probs, _, _) in CASES:
    ok = bool(probs) == stop
    bad += not ok
    print("○" if ok else "×失敗", name, "→", "止まる" if probs else "通る")
W = [("野党は一斉に反対しました。", True), ("若葉党を除く野党は反対しました。", False), ("国民民主党は賛成しました。", False),
     ("「野党は反対だ」と述べました。", False), ("定数は176から145になります。", True), ("25日から27日ごろに降ります。", False),
     ("6日後から14日後までが対象です。", False), ("年収は240万円から280万円に上がります。", True)]
for t, hit in W:
    ok = bool(S.check_wording(t, "", False)) == hit
    bad += not ok
    print("○" if ok else "×失敗", t, "→", "知らせる" if hit else "何もしない")
sys.exit(1 if bad else 0)
