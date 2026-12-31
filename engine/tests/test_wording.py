"""意見に聞こえる言葉の点検の試験（架空の文だけを使う）。  python -I engine/tests/test_wording.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from wording_check import check

HIT = ["しかも、ミナト市は説明をしていません。", "ミナト市は、計画を強行しました。", "ようやく、橋の工事が始まりました。", "被害は、とても大きいものでした。", "事故の原因が明らかになりました。"]
MISS = ["ミナト市は、計画を始めました。", "市長は「当然の判断だ」と述べました。", "一方、住民の団体は、反対しています。", "ただ、原因は分かっていません。", "本の題は『実は知らない橋の話』です。"]
bad = [f"見つけられない: {t}" for t in HIT if not check(t)] + [f"誤って知らせた: {t}" for t in MISS if check(t)]
print("\n".join(bad) if bad else f"合格（{len(HIT) + len(MISS)}件）")
sys.exit(bool(bad))
