"""保存したランキングから、ルール（C方式）どおりに5件を選ぶ。

使い方: python -I select_news.py 2026-12-14
同じ出来事の判定（記事が別でも同じ出来事）は data/same_event/<日付>.json に
  [{"ids": ["記事番号A", "記事番号B"], "reason": "判定理由", "judged_by": "誰が"}]
の形で記録しておく。選ぶ処理そのものは、このプログラムが機械的に行う。
"""
import sys, os, re, json, html

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "rules", open(os.path.join(HERE, "rules", "CURRENT")).read().strip())

ROW = re.compile(
    r'<tr class="rank(\d+)[^"]*">.*?view_news\.pl\?id=(\d+)[^"]*" class="title">(.*?)</a>'
    r'.*?<td class="media">(?:<a[^>]*>)?(.*?)(?:</a>)?</td>\s*<td class="date">(.*?)</td>', re.S)


def parse(path):
    t = open(path, "rb").read().decode("euc_jp", "replace")
    rows = []
    for m in ROW.finditer(t):
        rows.append({"rank": int(m.group(1)), "id": m.group(2),
                     "title": html.unescape(m.group(3)).strip(),
                     "media": html.unescape(re.sub(r"<[^>]+>", "", m.group(4))).strip(),
                     "time": m.group(5).strip()})
    return rows


def main(date):
    rules = json.load(open(RULES, encoding="utf-8"))
    raw = os.path.join(HERE, "data", "raw", date)
    se_path = os.path.join(HERE, "data", "same_event", f"{date}.json")
    groups = json.load(open(se_path, encoding="utf-8")) if os.path.exists(se_path) else []
    event_of = {}
    for g in [g for g in groups if g.get("merged", True)]:
        for i in g["ids"]:
            event_of[i] = g["ids"][0]

    chosen, used_events, log = [], set(), []
    for slot in rules["slots"]:
        path = os.path.join(raw, f"{slot['label']}.html")
        if not os.path.exists(path):
            log.append(f"{slot['label']}: ページがないため欠番")
            continue
        rows = parse(path)
        got = 0
        for r in rows:
            if got == slot["count"]:
                break
            ev = event_of.get(r["id"], r["id"])
            if ev in used_events:
                log.append(f"{slot['label']} {r['rank']}位（記事{r['id']}）: 選定済みの出来事と同じため、次の順位へ")
                continue
            used_events.add(ev)
            chosen.append({"slot": slot["label"], **r})
            got += 1
        if got < slot["count"]:
            log.append(f"{slot['label']}: {slot['count'] - got}件不足のため欠番")
    result = {"date": date, "rule_version": rules["version"], "rule_name": rules["name"],
              "selected": chosen, "log": log}
    os.makedirs(os.path.join(HERE, "data", "selection"), exist_ok=True)
    json.dump(result, open(os.path.join(HERE, "data", "selection", f"{date}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"== {date}（ルール v{rules['version']}）")
    for c in chosen:
        print(f"[{c['slot']}] {c['rank']}位  {c['title']}  ／{c['media']} {c['time']}  (記事{c['id']})")
    for l in log:
        print("  ・" + l)


if __name__ == "__main__":
    main(sys.argv[1])
