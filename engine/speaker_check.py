"""発言の検査（v0.8）：「誰が・何を・何について・どの資料で」がそろっているかを機械的に確かめる。

止めるもの（問題）
- 1つの発言に、複数の党や人をまとめて発言者にしている
- 発言者の名前と、その言葉が、同じ資料の同じ行にそろっていない
- 複数の党が出てくる見出しで、言葉が発言者の名前に直接ついていない（誰の言葉か見出しだけでは決められない）
- 何についての発言かが記録されていない（schema 0.8 以降の材料）
知らせるだけのもの（要確認）
- 発言者が特定の人や党ではない／「野党は」などの大きな主語／図にできそうな数の比較

単独でも使える（記録は書き換えない）： python -I engine/speaker_check.py engine/live/2026-12-24/N3_teisu
"""
import json, os, re, sys, unicodedata

TITLE = (r"(副大統領|大統領|総理大臣|総理|首相|防衛大臣|防衛相|外相|厚労相|官房長官|陸上幕僚長|統合幕僚長|幕僚長|"
         r"共同代表|代表|委員長|幹事長|会長|社長|議員|大臣|知事|市長|氏|さん)$")
PARTY = {"自民": "自民", "公明": "公明", "立憲": "立憲", "立民": "立憲", "維新": "維新", "国民民主": "国民民主", "共産": "共産",
         "参政": "参政", "れいわ": "れいわ", "社民": "社民", "日本保守": "保守"}
GROUP = r"(野党|与党|参加者|関係者|仲間|住民|市民|専門家|側$)"
BIG = r"(?<!除く)(野党|与党|国民(?!民主)|世論|専門家|有識者|若者|高齢者|業界|市民)(?:側)?(?:は|が|も|から(?:は|も))"
PAIR = r"\d[\d,.]*(?:万|億|兆)?(?:人|円|席|議席|％|%|件|社)?から、?\d[\d,.]*(?!\d*(?:日|時|月|年|分|歳|[〜～]))"


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def keys(speaker, alias=()):
    """資料の行に必要な名前。肩書を外した名字（なければ肩書ごと）。別の呼び方は alias で明示する。"""
    parts = [p for p in re.split(r"[の・]", norm(speaker)) if p]
    last = parts[-1]
    core = re.sub(TITLE, "", last)
    need = [core] if core else parts          # 「JKAの会長」のように名前がないときは、全部の語を求める
    return [need] + [[norm(a)] for a in alias]


def parties(text):
    return {v for k, v in PARTY.items() if k in text}


def check_speakers(claims, items, src, need_about):
    probs, review, record = [], [], []
    for c in claims:
        if c["type"] == "fact" and not c.get("quote_ok"):
            # 見出しのかぎかっこの中は、多くの場合だれかの言葉。複数の媒体が同じ発言を伝えても、中身が確かめられたことにはならない
            its = [items[i] for v in c["variants"] for i in v["items"] if i in items]
            quoted = [i for i in its if src[i["source"]]["kind"] == "article" and re.fullmatch(r"[「“].{4,}[」”].{0,3}", i["quote"].strip())]
            if quoted:
                review.append(f"{c['id']} {c.get('topic', '')}：かぎかっこ付きの言葉「{quoted[0]['quote'][:20]}」を事実の項目に入れている。発言ではないかを確かめる")
        if c["type"] != "statement":
            continue
        who, tag = c.get("speaker", ""), f"{c['id']} {c.get('topic', '')}"
        if not who:
            probs.append(f"{tag}：発言者が記録されていない")
            continue
        if re.search(r"や|、|と(?=.*党)", who) or len(parties(who)) >= 2:
            probs.append(f"{tag}：発言者「{who}」が複数。言葉ごとに1人（1つの党）に分ける")
            continue
        if need_about and not c.get("about"):
            probs.append(f"{tag}：何についての発言かが記録されていない")
        group = bool(re.search(GROUP, who))
        if group:
            review.append(f"{tag}：発言者「{who}」は特定の人や党ではない")
        good, why = [], []
        for v in c["variants"]:
            for i in v["items"]:
                it = items.get(i)
                if it is None:
                    continue
                s = src[it["source"]]
                q = norm(it["quote"])
                line = next((l for l in map(norm, s["text"].splitlines()) if q in l), "")
                names = [n for n in keys(who, c.get("speaker_alias", ())) if all(x in line for x in n)]
                if not names and not group:
                    why.append(f"{s['name']}の文に「{who}」の名前がない")
                    continue
                if s["kind"] not in ("official", "primary") and len(parties(line)) >= 2 and not group:
                    inner = re.sub(r"^.*?[「“]|[」”].*$", "", q) or q
                    at = line.find(inner)
                    near = line[max(0, at - 14):at]
                    if not any(all(x in near for x in n) for n in names):
                        why.append(f"{s['name']}は複数の党が出てくる見出しで、誰の言葉か決められない")
                        continue
                good.append(s["name"])
        if not good:
            probs.append(f"{tag}：発言者の根拠がない（{'／'.join(dict.fromkeys(why)) or '資料なし'}）")
        record.append({"誰が": who, "何を": c["variants"][0]["value"], "何について": c.get("about", "（未記録）"),
                       "どの資料で": sorted(set(good)) or "なし"})
    return probs, review, record


def check_wording(script, title, has_chart):
    review = []
    for s in re.split(r"(?<=。)|\n", title + "\n" + script):
        plain = re.sub(r"「[^」]*」", "", s)
        m = re.search(BIG, plain)
        if m:
            review.append(f"大きな主語「{m.group(0)}」：{s.strip()[:45]}")
    if not has_chart:
        found = list(dict.fromkeys(re.findall(PAIR, script)))
        if found:
            review.append(f"図（横棒の比較）にできそうな数：{'、'.join(found[:3])}")
    return review


def run(case_dir):
    J = lambda *p: json.load(open(os.path.join(case_dir, *p), encoding="utf-8"))
    case = J("case.json")
    src = {s["id"]: dict(s, text=open(os.path.join(case_dir, "input", s["file"]), encoding="utf-8").read()) for s in case["sources"]}
    items = {i["id"]: i for i in J("out", "1_extract.json")["items"]}
    probs, review, _ = check_speakers(J("out", "2_align.json")["claims"], items, src, case.get("schema", "") >= "0.8")
    sp = os.path.join(case_dir, "out", "4_script.md")
    return probs, review + wording_of(case_dir, open(sp, encoding="utf-8").read() if os.path.exists(sp) else "")


def wording_of(case_dir, script):
    sc = os.path.join(case_dir, "out", "6_screen.json")
    chart = os.path.exists(sc) and any(x.get("type") == "bars" for x in json.load(open(sc, encoding="utf-8"))["scenes"])
    tp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "video", "titles.json")
    title = json.load(open(tp, encoding="utf-8")).get(os.path.basename(os.path.normpath(case_dir)), "") if os.path.exists(tp) else ""
    return check_wording(script, title, chart)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for d in sys.argv[1:]:
        p, r = run(d)
        print(f"== {os.path.basename(os.path.normpath(d))}")
        for x in p:
            print("  ×", x)
        for x in r:
            print("  ・", x)
