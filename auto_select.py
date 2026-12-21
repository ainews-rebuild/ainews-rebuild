"""自動選定（ルール auto-v1・案）：保存済みのNHK配信情報とmixiランキングから、5件を機械的に選ぶ。

使い方: python -I auto_select.py 2026-12-20
- このプログラムは取得をしない。data/raw/nhk_rss/ の配信情報と data/raw/<日付>/ のランキングを読むだけ。
- 判定（重複・天気・スポーツ・告知）は rules/selection_auto_v1.json の固定基準だけで行う。AIは使わない。
- 結果と、飛ばした理由・補った理由は data/selection_auto/<日付>.json に記録する。
"""
import sys, os, re, json, glob, unicodedata
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import select_news  # mixiランキングの読み取りを共用  # noqa: E402

RULE = json.load(open(os.path.join(HERE, "rules", "selection_auto_v1.json"), encoding="utf-8"))
SKIP = RULE["skip_rules"]
DUP = RULE["duplicate_rule"]
STOP = set(DUP["stop_bigrams"])
RUN = re.compile(r"[\u4e00-\u9fff\u30a0-\u30ff々ー]+")
ASCII = re.compile(r"[A-Za-z0-9]{2,}")


def bigrams(text):
    """漢字・カタカナの2文字の並び（ありふれた語を除く）を、元の文字列の並び順のまま返す。"""
    t = unicodedata.normalize("NFKC", text)
    out = []
    for run in RUN.findall(t):
        out.append([run[i:i + 2] for i in range(len(run) - 1)])
    return out, {a.upper() for a in ASCII.findall(t)}


def tokens(text):
    runs, asc = bigrams(text)
    return {bg for run in runs for bg in run if bg not in STOP} | asc


def common_pieces(cand_title, other_titles):
    """候補の見出しで、他の見出しと共通する部分を「かたまり」単位で返す（隣り合う並びは1つにまとめる）。"""
    other = set()
    for t in other_titles:
        other |= tokens(t)
    runs, asc = bigrams(cand_title)
    pieces = []
    for run in runs:
        cur = ""
        for bg in run:
            if bg not in STOP and bg in other:
                cur = cur + bg[1] if cur else bg
            else:
                if cur:
                    pieces.append(cur)
                cur = ""
        if cur:
            pieces.append(cur)
    pieces += sorted(asc & other)
    return list(dict.fromkeys(pieces))


def nhk_items(date):
    """配信情報のうち、その日の「NHKきょうのニュース」の主なニュースを順に返す。見つからなければ None。"""
    y, m, d = date.split("-")
    want = f"NHKきょうのニュース {int(y)}年{int(m)}月{int(d)}日"
    for path in sorted(glob.glob(os.path.join(HERE, "data", "raw", "nhk_rss", "*.xml")), reverse=True):
        root = ET.parse(path).getroot()
        for it in root.findall("./channel/item"):
            title = it.findtext("title") or ""
            if want not in title and want.replace(f"{int(m)}月", f"{m}月").replace(f"{int(d)}日", f"{d}日") not in title:
                continue
            desc = (it.findtext("description") or "").strip()
            body = desc.split("【主なニュース】", 1)[1] if "【主なニュース】" in desc else ""
            body = body.split("\n▽最新のニュースは")[0].replace("\n", " ")  # 末尾の番組告知を除き、改行は区切りとして扱わない
            items = [re.sub(r"\s*など\s*$", "", s).strip() for s in body.split("▽")]
            return [s for s in items if s], os.path.basename(path)
    return None, None


def skip_reason(title, media=""):
    t = unicodedata.normalize("NFKC", title)
    if media and any(x in media for x in SKIP["weather"]["media"]):
        return f"天気予報だけの項目（配信元：{media}）"
    for name, label in (("weather", "天気予報だけの項目"), ("sports_result", "スポーツの結果"), ("program_notice", "番組の告知")):
        hit = [k for k in SKIP[name]["keywords"] if unicodedata.normalize("NFKC", k) in t]
        if hit:
            return f"{label}（該当語：{'、'.join(hit)}）"
    return None


def dup_of(cand, chosen):
    if cand.get("id"):
        for c in chosen:
            if c.get("id") == cand["id"] or cand["id"] in c.get("alias_ids", []):
                return c, ["同じ記事番号"]
    for c in chosen:
        pieces = common_pieces(cand["title"], [c["title"]] + c.get("aliases", []))
        if len(pieces) >= DUP["threshold"]:
            return c, pieces
    return None, None


def take(cands, need, chosen, log, slot_label):
    got = 0
    for cand in cands:
        if got == need:
            break
        r = skip_reason(cand["title"], cand.get("media", ""))
        if r:
            log.append(f"{slot_label} {cand['pos']}: 飛ばした（{r}）")
            continue
        c, common = dup_of(cand, chosen)
        if c:
            log.append(f"{slot_label} {cand['pos']}: 飛ばした（選定済みの「{c['slot']} {c['pos']}」と同じ話題。共通：{'・'.join(common)}）")
            c.setdefault("aliases", []).append(cand["title"])  # 同じ話題の見出しとして以後の判定に使う
            if cand.get("id"):
                c.setdefault("alias_ids", []).append(cand["id"])
            continue
        chosen.append({"slot": slot_label, **cand})
        got += 1
    return got


def mixi_rows(date, label):
    path = os.path.join(HERE, "data", "raw", date, f"{label}.html")
    if not os.path.exists(path):
        return None
    return [{"pos": f"{r['rank']}位", "id": r["id"], "title": r["title"], "media": r["media"]}
            for r in select_news.parse(path)]


def main(date):
    chosen, log, fallback_used = [], [], []
    items, src = nhk_items(date)
    if items is None:
        log.append("NHK: 対象日の「きょうのニュース」が配信情報に見つからない")
        items = []
    elif not items:
        log.append(f"NHK: 対象日の回はあるが、主なニュースの一覧が空（{src}）")
    nhk = [{"pos": f"{i + 1}番目", "title": t, "media": "NHK"} for i, t in enumerate(items)]
    got = take(nhk, 3, chosen, log, "NHK")
    if got < 3:
        social = mixi_rows(date, "社会")
        if social is None:
            log.append(f"NHK: {3 - got}件不足。mixi 社会のページがないため欠番")
        else:
            n = take(social, 3 - got, chosen, log, "mixi社会（NHKの代替）")
            fallback_used.append({"slot": "NHK", "shortage": 3 - got, "filled": n, "by": "mixi 社会"})
            log.append(f"NHK: {3 - got}件不足のため mixi 社会から{n}件を補った")
            if n < 3 - got:
                log.append(f"NHK: {3 - got - n}件は補えず欠番")
    for label, slot in (("総合", "mixi総合"), ("海外", "mixi海外")):
        rows = mixi_rows(date, label)
        if rows is None:
            log.append(f"{slot}: ページがないため欠番")
            continue
        if take(rows, 1, chosen, log, slot) < 1:
            log.append(f"{slot}: 該当なしのため欠番")
    result = {"date": date, "rule_version": RULE["version"], "rule_status": RULE["status"],
              "nhk_source_file": src, "selected": chosen, "fallback_used": fallback_used, "log": log}
    os.makedirs(os.path.join(HERE, "data", "selection_auto"), exist_ok=True)
    json.dump(result, open(os.path.join(HERE, "data", "selection_auto", f"{date}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"== {date}（ルール {RULE['version']}・案）")
    for c in chosen:
        print(f"[{c['slot']} {c['pos']}] {c['title']}  ／{c.get('media', '')}")
    for line in log:
        print("  ・" + line)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        main(d)
