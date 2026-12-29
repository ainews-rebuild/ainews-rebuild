"""note_check の試験（架空の報道）。 python -I engine/tests/test_note.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")
from note_check import check
SRC = {"A": dict(kind="article", origin="あおぞら新聞", producer="あおぞら新聞", platform="あおぞら新聞", text="架空橋、全面停止 甲国軍\n（本文）橋の利用者には不安が広がっている"),
       "X": dict(kind="article", origin="検索要約", producer="検索要約", platform="検索要約", text="全面停止")}
OK = dict(kind="当事者だけ", source="A", word="全面停止", confirmed=["C1"], text="止まったという見出しについて、今回確認できた根拠は、甲国軍の発表だけです。")
def run(**k):
    n = dict(OK, **k); return check(n, k.get("script", n["text"]), SRC, {"C1"})
T = [("合格", run(), 0), ("報道にない言葉", run(word="大惨事"), 1), ("媒体不明", run(source="X"), 1), ("原稿と違う", run(script="別の文"), 1),
     ("だけですがない", run(text="見出しについて、今回確認できた根拠は、甲国軍の発表です。"), 1), ("社名", run(text="あおぞら新聞の見出しについて、今回確認できた根拠は、甲国軍の発表だけです。"), 1),
     ("決めつけ", run(text="誤報の見出しについて、今回確認できた根拠は、甲国軍の発表だけです。"), 1), ("情報表にない", run(confirmed=["C9"]), 1),
     ("種類なし", run(kind="批判"), 1), ("人物の言葉", run(kind="人物", text="全面停止という見出しで、確認できたのは出演です。"), 1),
     ("本文の言葉も合格", run(kind="評価", word="不安が広がっている", text="不安が広がっているという点は報道側の見方で、確認できたのは運休です。"), 0),
     ("評価は合格", run(kind="評価", text="全面停止とする見出しは見方で、確認できたのは運休です。"), 0)]
bad = [n for n, r, w in T if (len(r) > 0) != bool(w)]
print(f"{len(T) - len(bad)}/{len(T)} 合格", bad); sys.exit(bool(bad))
