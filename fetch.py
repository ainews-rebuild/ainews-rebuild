"""mixiニュースの日付別ランキング（ルールで決めた分類だけ）を取得して保存する。

使い方: python -I fetch.py 2026-12-14
- ルールファイルの分類だけを取得する（記事本文は取得しない）
- ページの間隔は10秒以上空ける。失敗しても再試行しない
"""
import sys, os, json, time, urllib.request, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "rules", open(os.path.join(HERE, "rules", "CURRENT")).read().strip())


def main(date):
    rules = json.load(open(RULES, encoding="utf-8"))
    out = os.path.join(HERE, "data", "raw", date)
    os.makedirs(out, exist_ok=True)
    log = []
    for i, slot in enumerate(rules["slots"]):
        cat = slot["category_id"]
        url = rules["source"]["url"].format(date=date, category="" if cat is None else f"&category_id={cat}")
        path = os.path.join(out, f"{slot['label']}.html")
        if os.path.exists(path):
            log.append({"slot": slot["label"], "url": url, "status": "既に取得済み"})
            continue
        if i:
            time.sleep(10)
        try:
            data = urllib.request.urlopen(url, timeout=60).read()
            open(path, "wb").write(data)
            st = "成功"
        except Exception as e:  # 失敗は記録するだけで再試行しない
            st = f"失敗: {e}"
        log.append({"slot": slot["label"], "url": url, "status": st,
                    "fetched_at": datetime.datetime.now().isoformat(timespec="seconds")})
    json.dump(log, open(os.path.join(out, "fetch_log.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for l in log:
        print(l["slot"], l["status"])


if __name__ == "__main__":
    main(sys.argv[1])
