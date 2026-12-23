"""ルール mixi-v1：保存済みのmixiランキング（総合・社会・海外）から5件を機械的に選ぶ。

使い方: python -I mixi_select.py 2026-12-20 [2026-12-19 ...]
- 取得はしない（取得は fetch.py）。data/raw/<日付>/ のページを読むだけ。
- 判定（重複・天気予報・スポーツの結果）は rules/selection_mixi_v1.json の固定基準だけで行う。AIは使わない。
- 結果と、飛ばした理由は data/selection_mixi/<日付>.json に記録する。
"""
import sys, os, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import auto_select as A  # 判定の部品を共用  # noqa: E402

RULE = json.load(open(os.path.join(HERE, "rules", "selection_mixi_v1.json"), encoding="utf-8"))
A.RULE, A.SKIP, A.DUP = RULE, RULE["skip_rules"], RULE["duplicate_rule"]
A.STOP = set(RULE["duplicate_rule"]["stop_bigrams"])
A.SKIP.setdefault("program_notice", {"keywords": []})


def main(date):
    chosen, log = [], []
    for slot in RULE["slots"]:
        rows = A.mixi_rows(date, slot["label"])
        if rows is None:
            log.append(f"{slot['label']}: ページがないため欠番")
            continue
        got = A.take(rows, slot["count"], chosen, log, slot["label"])
        if got < slot["count"]:
            log.append(f"{slot['label']}: {slot['count'] - got}件不足のため欠番")
    fl = os.path.join(HERE, "data", "raw", date, "fetch_log.json")
    fetched = sorted({l.get("fetched_at", "") for l in json.load(open(fl, encoding="utf-8"))}) if os.path.exists(fl) else []
    result = {"date": date, "rule_version": RULE["version"], "fetched_at": [f for f in fetched if f],
              "selected": chosen, "log": log}
    os.makedirs(os.path.join(HERE, "data", "selection_mixi"), exist_ok=True)
    json.dump(result, open(os.path.join(HERE, "data", "selection_mixi", f"{date}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"== {date}（ルール {RULE['version']}）")
    for c in chosen:
        print(f"[{c['slot']} {c['pos']}] {c['title']}  ／{c.get('media', '')}")
    for line in log:
        print("  ・" + line)
    return result


if __name__ == "__main__":
    for d in sys.argv[1:]:
        main(d)
