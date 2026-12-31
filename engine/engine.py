"""ニュース再構築エンジン（試作）：AI工程の出力を機械的に検査し、確認状態を決める。

AIが担当する工程（prompts/1_extract, 2_align, 3_write）の出力JSON/原稿をケースのフォルダに置き、
    python -I engine.py <ケースのフォルダ>
で、検査・確認状態の判定・報告書作成を行う。記事の取得方法はこのエンジンの外にある。
"""
import sys, os, json, re, unicodedata

sys.stdout.reconfigure(encoding="utf-8")

# 確認状態のラベル（ChatGPT・運営者の方針どおり。排他的ではない）
L_PRIMARY = "一次資料による裏付けあり"
L_MULTI = "独立した複数報道による裏付けあり"
L_SINGLE = "単一情報源による報道"
L_PARTY = "当事者の発言・主張"
L_CONFLICT = "報道間で情報が相違"
L_OPINION = "推測・解釈・評価"
L_WEAK = "裏付け不足"
L_CORRECTED = "訂正あり"
L_UNKNOWN = "報道機関が特定できない情報（検索要約）"
L_AGG = "まとめサイトのみ（報道として数えない）"
L_PLATFORM = "配信サイトに掲載・制作した報道機関は不明"
UNKNOWN_ORIGIN = "検索要約"

VERSION = "0.14"
HERE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import speaker_check  # noqa: E402
import wording_check
import note_check  # noqa: E402
L_SELF = "本人側の発表"  # 政党・団体・本人の公式サイトなど。「本人側がそう言っている」ことの確認で、内容の正しさの確認ではない
AI_MODEL = "claude-opus-5-6（Claude Code 上で実行）"   # 抽出・照合・原稿・画面データを作ったAI

# 利用規約でAIへの入力・AIでの利用を禁じている報道機関。これらの記事は材料に使わない
NO_AI_OUTLETS = ["日本経済新聞", "日経", "読売新聞", "読売"]

COPY_LIMIT = 15  # 元記事と同じ文字の並びがこの長さ以上続いたら「表現の流用」の疑い


def load(path):
    return json.load(open(path, encoding="utf-8"))


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def read_sources(case_dir):
    case = load(os.path.join(case_dir, "case.json"))
    src = {}
    for s in case["sources"]:
        s["text"] = open(os.path.join(case_dir, "input", s["file"]), encoding="utf-8").read()
        # 記事を制作した報道機関（producer）と、掲載した配信サイト（platform）を分ける。
        # producer が None ＝ 制作元不明（独立した報道として数えない）
        s.setdefault("producer", s.get("origin"))
        s.setdefault("platform", s["name"])
        src[s["id"]] = s
    return case, src


# ---- 検査1：抽出した根拠の文が、元の記事に本当にあるか ----
def check_quotes(items, src):
    bad = []
    for it in items:
        s = src.get(it["source"])
        if s is None or norm(it["quote"]) not in norm(s["text"]):
            bad.append(it["id"])
    return bad


# ---- 確認状態の判定（プログラムによる機械的な判定） ----
def judge(claims, items_by_id, src):
    out = []
    for c in claims:
        variants = []
        for v in c["variants"]:
            its = [items_by_id[i] for i in v["items"]]
            officials = [src[i["source"]] for i in its if src[i["source"]]["kind"] == "official"]
            reports = [src[i["source"]] for i in its if src[i["source"]]["kind"] == "article"]
            if c["type"] != "statement":      # 事実の項目では、本人側の発表も1つの情報源として数える
                reports, officials = reports + officials, []
            primaries = [src[i["source"]] for i in its if src[i["source"]]["kind"] == "primary"]
            unknown = any(r["producer"] == UNKNOWN_ORIGIN for r in reports)
            aggs = [src[i["source"]] for i in its if src[i["source"]]["kind"] == "aggregator"]
            no_producer = [r for r in reports if r["producer"] is None]
            reports = [r for r in reports if r["producer"] not in (UNKNOWN_ORIGIN, None)]
            # 独立性は「制作した報道機関」で数える（同じ通信社の配信を複数サイトが載せても1つ）
            origins = sorted({r["producer"] for r in reports})
            attributions = sorted({i.get("attribution", "") for i in its})
            labels = []
            if primaries:
                labels.append(L_PRIMARY)
            if officials:
                labels.append(L_SELF)
            if len(origins) >= 2:
                labels.append(L_MULTI)
            elif len(origins) == 1:
                labels.append(L_SINGLE)
            if no_producer and not origins:
                labels.append(L_PLATFORM)
            elif unknown and not origins:
                labels.append(L_UNKNOWN)
            if aggs and not origins and not primaries:
                labels.append(L_AGG)
                labels.append(L_WEAK)
            if c["type"] == "statement":
                labels.append(L_PARTY)
            if c["type"] in ("inference", "evaluation"):
                labels.append(L_OPINION)
            if c["type"] == "fact" and not primaries and len(origins) == 1 and \
                    all(("関係者" in a or "匿名" in a) for a in attributions):
                labels.append(L_WEAK)
            variants.append({"value": v["value"], "items": v["items"],
                             "outlets": sorted({r["name"] for r in reports + officials + no_producer}),
                             "independent_count": len(origins),
                             # 画面表示用：制作した報道機関と掲載先を区別した名前
                             "credit_names": sorted({r["producer"] if r["producer"] in r["name"]
                                                     else f"{r['producer']}（{r['platform']}に掲載）" for r in reports}
                                                    | {f"{r['platform']}掲載記事（制作した報道機関は不明）" for r in no_producer}
                                                    | {p["name"] for p in primaries + officials}),
                             "origins": origins,
                             "primary": sorted({p["name"] for p in primaries}),
                             "published": sorted({f"{src[i['source']]['name']} {src[i['source']]['published']}" for i in its}),
                             "attributions": attributions, "labels": labels})
        conflict = len(variants) > 1
        corr = c.get("correction")
        if conflict and not corr:
            for v in variants:
                v["labels"].append(L_CONFLICT)
        # 採否と表現ルール（ルールで機械的に決める）
        if c.get("withhold"):
            adopt, reason, expr = False, "公開条件により除外：" + c["withhold"], "不採用"
        elif c["type"] == "inference":
            adopt, reason = False, "記者・報道機関の推測や解釈のため、事実として扱わない"
            expr = "不採用"
        elif c["type"] == "evaluation":
            adopt, reason = False, "評価・感情を含む表現のため使わない"
            expr = "不採用"
        elif corr:
            adopt, reason = True, "訂正後の内容を採用"
            expr = f"訂正後の「{corr['with']}」を使い、訂正があったことを添える"
            for v in variants:
                v["labels"].append(L_CORRECTED)
        elif conflict:
            adopt, reason = True, "報道間で相違があるため、両方を出どころ付きで示す"
            expr = "どちらにも決めず、各値と出どころを並べる（一次資料も一つの出どころとして示す）"
        elif c["type"] == "background":
            if primaries or len(origins) >= 2:
                adopt, reason = True, "前提知識（公的資料、または複数の報道で確認）"
                expr = "用語・制度の説明として使う。出典を画面に示す。今回のニュースの評価には使わない"
            else:
                adopt, reason, expr = False, "前提知識だが、公的資料でも複数の報道でも確認できない", "不採用"
        elif c["type"] == "statement":
            adopt, reason = True, "発言として、発言者を明示して扱う"
            expr = "「（発言者）は〜と述べた／としている」の形。事実として書かない"
        else:
            v = variants[0]
            if L_AGG in v["labels"]:
                # 抽出・記録はするが、原稿には使わない（理由を記録）
                adopt, reason = False, "まとめサイトにしか出ておらず報道機関の裏付けがない（内部記録のみ）"
                expr = "不採用"
            elif L_PLATFORM in v["labels"]:
                adopt, reason = True, "配信サイトに掲載された記事だが、制作した報道機関が分からない"
                expr = "「（配信サイト）に掲載された記事によると」と書き、制作元が不明であることを画面表示で示す。断定しない"
            elif L_UNKNOWN in v["labels"]:
                adopt, reason = True, "報道されているが、どの報道機関か特定できない"
                expr = "「〜と伝えられています」と断定せずに書く。出どころ未確認であることは画面の表示で示す"
            elif L_PRIMARY in v["labels"] or L_MULTI in v["labels"]:
                adopt, reason, expr = True, "裏付けあり", "断定してよい（発表であることは発表として書く）"
            elif L_WEAK in v["labels"]:
                adopt, reason = True, "単一の報道で、出どころが匿名または示されていない"
                expr = "「（報道機関）は、関係者の話として〜と伝えている」の形に限る"
            else:
                adopt, reason, expr = True, "単一の報道", "「（報道機関）によると」と出どころを付ける"
        out.append({"id": c["id"], "topic": c["topic"], "type": c["type"],
                    "speaker": c.get("speaker", ""), "variants": variants,
                    "correction": corr, "adopt": adopt, "reason": reason, "expression": expr})
    return out


# ---- 報道機関を確認できない情報の扱い（v0.4）----
SOLID = (L_PRIMARY, L_MULTI, L_SINGLE, L_SELF)


def unknown_only(j):
    return all(not any(l in v["labels"] for l in SOLID) for v in j["variants"])


# 出典を特定できないときに「公開保留」にする重大な情報（事件・捜査・人を特定する情報など）
# 重大な情報：出典を特定できなければ公開保留にする（v0.5：犯罪・企業の不正に関わる語を追加）
SERIOUS = (r"捜査|容疑|逮捕|起訴|傷害|殺|犯人|被害者|死亡|死者|負傷|主催者|加害"
           r"|詐欺|拘束|身柄|犯罪|窃盗|強盗|暴行|性加害|わいせつ|横領|脱税|摘発|送検|立件|不正|違反|罰金|処分")
# 評価の言葉：画面・原稿・題では使わず、数値や事実に置き換える（発言の「」内は除く）（v0.5）
EVALUATIVE = r"巨額|莫大|深刻|異例|衝撃|電撃|激震|波紋|物議|痛烈|過激|異常|驚き|まさか|快挙|悲劇|前代未聞|絶対王者|大物|名優|巨匠"


def apply_recheck_rules(judged, claims):
    """報道機関の分からない情報は、別の報道機関で確かめ直す（再調査）。結果で採否を決める。"""
    todo = []
    for j in judged:
        c = claims[j["id"]]
        j["recheck"] = c.get("recheck")
        if not j["adopt"] or j["type"] == "background" or not unknown_only(j):
            continue
        if c.get("lost_excluded"):
            j["adopt"], j["expression"] = False, "不採用"
            j["reason"] = "除外した報道機関の記事に由来する可能性があり、ほかの報道機関で確認できないため使わない"
        elif not c.get("recheck"):
            todo.append(f"{j['id']} {j['topic']}")
        elif j["type"] == "statement":
            j["adopt"], j["expression"] = False, "不採用"
            j["reason"] = "再調査でも、この発言を伝えた報道機関を特定できないため使わない（発言の取り違えを防ぐ）"
        elif re.search(SERIOUS, j["topic"] + "".join(v["value"] for v in j["variants"])):
            j["adopt"], j["expression"] = False, "公開保留"
            j["reason"] = "重大な情報だが出典を特定できないため公開保留（引き続き再調査の対象）"
            j["hold"] = True
        else:
            j["reason"] += "（再調査でも報道機関を特定できず。画面に「出典未特定」と表示）"
    return todo


# ---- 画面に出す確認状況の表示（バッジ）。プログラムが情報表のラベルから決める ----
# 表示は「確かめられた情報源の数と種類」を示すだけ。情報の正しさの判定ではない
BADGES = [  # 情報源の少ない順
    ("出典未特定", "unknown"), ("報道間で相違", "conflict"), ("1媒体で確認", "single"),
    ("複数媒体で確認", "multi"), ("本人側の発表で確認", "self"), ("公的資料で確認", "primary")]


def badge(j):
    labs = [l for v in j["variants"] for l in v["labels"]]
    if L_CONFLICT in labs:
        b = "報道間で相違"
    elif L_PRIMARY in labs:
        b = "公的資料で確認"
    elif L_SELF in labs:
        b = "本人側の発表で確認"
    elif L_MULTI in labs:
        b = "複数媒体で確認"
    elif L_SINGLE in labs:
        b = "1媒体で確認"
    else:
        b = "出典未特定"
    if j["type"] == "statement":
        kind = "発表" if "発表" in (j.get("speaker") or "") else "発言"
        return f"{kind}・{b}" if b != "公的資料で確認" else "発表・公的資料で確認"
    return b


def weakest(badges):
    order = [b for b, _ in BADGES]
    return min(badges, key=lambda b: order.index(b.split("・")[-1]) if b.split("・")[-1] in order else 0)


def credit(v):
    """動画の画面に出す出典表示（ナレーションとは別）。"""
    names = v["credit_names"]
    if not names:
        return "出典：出典未特定の報道"
    return "出典：" + "・".join(names)


def writer_input(judged):
    """原稿を書く工程に渡す表。元の記事の文（quote）は含めない。"""
    rows = []
    for j in judged:
        if not j["adopt"]:
            continue
        rows.append({"topic": j["topic"], "type": j["type"], "speaker": j["speaker"],
                     "values": [{"value": v["value"], "sources": v["outlets"] + v["primary"],
                                 "on_screen_credit": credit(v),
                                 "published": v["published"], "attributions": v["attributions"],
                                 "labels": v["labels"]} for v in j["variants"]],
                     "correction": j["correction"], "expression": j["expression"]})
    return rows


# ---- 検査2：原稿に、元記事の言い回しの流用がないか ----
def longest_common(a, b):
    a, b = norm(a), norm(b)
    best, prev = (0, ""), [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for k in range(1, len(b) + 1):
            if a[i - 1] == b[k - 1]:
                cur[k] = prev[k - 1] + 1
                if cur[k] > best[0]:
                    best = (cur[k], a[i - cur[k]:i])
        prev = cur
    return best


# ---- 検査3：原稿の数値が、すべて情報表にあるか（AIが数値を作っていないか） ----
def numbers(s):
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)?", unicodedata.normalize("NFKC", s))}


# ---- 検査4：数値と単位・日付の組み合わせが情報表どおりか ----
UNIT_RE = r"(\d+(?:\.\d+)?)([万千億]?)(人|歳|日|月|年|回|度|章|時|分|%|件|か国|カ国)"


def unit_tokens(s):
    out = set()
    for n, m, u in re.findall(UNIT_RE, unicodedata.normalize("NFKC", s)):
        out.add((n.lstrip("0") or "0") + m + {"度": "回", "カ国": "か国"}.get(u, u))
    return out


# ---- 検査5：「〜によると」の出どころが入力資料にある名前か ----
def attributions_in(script, src, judged=()):
    names = set()
    for s in src.values():
        for n in (s["name"], s.get("platform") or "", s.get("producer") or "", s.get("origin") or ""):
            n = re.split(r"[（(]", n)[0]
            if len(n) >= 2:
                names.add(n)
    # 発言・発表の主体（中国外務省など）も、出どころとして名前を挙げてよい
    for j in judged:
        if j["adopt"] and j["speaker"]:
            names |= {p for p in re.split(r"[（）()・、\s]", j["speaker"]) if len(p) >= 2}
    bad = []
    for m in re.finditer(r"([^、。\n「」]+?)によると", script):
        who = m.group(1)
        if who.endswith("報道") or who.startswith(("この", "同じく", "同")) or any(n in who for n in names):
            continue
        bad.append(who)
    return bad


# ---- 検査6：発言（当事者の主張）に発言者が書かれているか ----
def speakers_missing(judged, script):
    miss = []
    for j in judged:
        if j["adopt"] and j["type"] == "statement" and j["speaker"]:
            parts = [p for p in re.split(r"[（）()・、\s]", j["speaker"]) if len(p) >= 2]
            parts += [p[-2:] for p in parts]  # 「目撃した女性」→「女性」のように、言い換えても主語の名詞が残っていればよい
            if parts and not any(p in script for p in parts):
                miss.append(j["speaker"])
    return miss


# ---- 検査7：画面表示データ（6_screen.json）----
# 画面はナレーションと別に作る。画面の各行は、必ず情報表の項目（claims）を根拠に持つ。
# 出典表示は、根拠の項目からプログラムが作る（AIに書かせない）。
STATUS_RULES = {"multi": lambda v: L_MULTI in v["labels"] or L_PRIMARY in v["labels"],
                "single": lambda v: L_SINGLE in v["labels"] and L_PARTY not in v["labels"],
                "unknown": lambda v: L_UNKNOWN in v["labels"] or L_PLATFORM in v["labels"],
                "party": lambda v: L_PARTY in v["labels"],
                "conflict": lambda v: L_CONFLICT in v["labels"]}


def scene_rows(sc):
    for r in sc.get("rows", []):
        yield r
    for col in sc.get("columns_rows", []):
        for r in col.get("rows", []):
            yield r


def is_silent(p):
    return p.strip().startswith("［画面のみ")


def row_text(r):
    return "".join(str(r.get(k, "")) for k in ("when", "who", "text", "label")) + "".join(map(str, r.get("cells", []))) \
        + "".join(f" {n} {v} " for n, v, *_ in r.get("segs", []))


def check_screen(case_dir, judged, src, allowed, script):
    path = os.path.join(case_dir, "out", "6_screen.json")
    if not os.path.exists(path):
        return {}
    data = load(path)
    byid = {j["id"]: j for j in judged}
    paras = [p for p in re.split(r"\n\s*\n", script.strip()) if p.strip()]
    probs = []
    if len(paras) != len(data["scenes"]):
        probs.append(f"ナレーションの段落数{len(paras)}と画面の場面数{len(data['scenes'])}が違う")
    alltext = []
    for k, sc in enumerate(data["scenes"], 1):
        ids = set()
        for r in scene_rows(sc):
            t = row_text(r)
            alltext.append(t)
            if not r.get("claims"):
                probs.append(f"場面{k}：根拠の項目がない行「{t[:20]}」")
            for cid in r.get("claims", []):
                if cid not in byid:
                    probs.append(f"場面{k}：情報表にない項目 {cid}")
                elif not byid[cid]["adopt"]:
                    probs.append(f"場面{k}：不採用の項目 {cid} を使っている")
                else:
                    ids.add(cid)
        for col in sc.get("columns_rows", []):
            sts = col.get("status", [])
            rules = [STATUS_RULES[s] for s in ([sts] if isinstance(sts, str) else sts)]
            if rules:
                for r in col["rows"]:
                    for cid in r.get("claims", []):
                        if cid in byid and not any(rl(v) for rl in rules for v in byid[cid]["variants"]):
                            probs.append(f"場面{k}：{cid} は「{col['title']}」の欄に入れられない")
        if sc.get("type") == "background" and any(byid.get(c, {}).get("type") != "background" for c in ids):
            probs.append(f"場面{k}：背景説明の場面に、背景資料でない項目がある")
        names, unknown = [], False
        for cid in sorted(ids):
            for v in byid[cid]["variants"]:
                for n in v["credit_names"]:
                    if n not in names:
                        names.append(n)
                if not v["credit_names"]:
                    unknown = True
        for r in scene_rows(sc):
            bs = [badge(byid[c]) for c in r.get("claims", []) if c in byid]
            if bs:
                r["badge_auto"] = weakest(bs)
        sc["credit_auto"] = "出典：" + "・".join(names + (["出典未特定の報道"] if unknown else [])) \
            if (names or unknown) else ""
        alltext.append(sc.get("heading", ""))
    text = "".join(alltext)
    title = ""
    tp = os.path.join(HERE_ROOT, "video", "titles.json")
    if os.path.exists(tp):
        title = load(tp).get(os.path.basename(os.path.normpath(case_dir)), "")
    unquoted = re.sub(r"「[^」]*」", "", text + "\n" + script + "\n" + title)
    evals = sorted(set(re.findall(EVALUATIVE, unquoted)))
    if evals:
        probs.append(f"評価の言葉 {evals}（数値や事実に置き換える）")
    stray = sorted(numbers(text) - allowed)
    if stray:
        probs.append(f"情報表にない数値 {stray}")
    for s in src.values():
        n, frag = longest_common(text, s["text"])
        if n >= COPY_LIMIT:
            probs.append(f"{s['name']}と{n}文字一致「{frag}」")
    json.dump(data, open(os.path.join(case_dir, "out", "6_screen_checked.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return {"problems": probs, "scenes": len(data["scenes"])}


# ---- 要確認：因果関係を述べている文（自動では正否を判定できないため一覧にする） ----
CAUSAL = r"ため|ので|ことから|理由|背景|きっかけ|を受け|によって|結果"


def causal_sentences(script):
    sents = re.split(r"(?<=。)|\n", script)
    return [s.strip() for s in sents if re.search(CAUSAL, s) and not s.startswith("［")]


def main(case_dir):
    case, src = read_sources(case_dir)
    ext = load(os.path.join(case_dir, "out", "1_extract.json"))["items"]
    bad_quotes = check_quotes(ext, src)
    claims = load(os.path.join(case_dir, "out", "2_align.json"))["claims"]
    # 利用規約でAI利用を禁じている報道機関の資料は、材料から外す（何が外れたかは記録する）
    no_ai = sorted({s["id"] for s in src.values()
                    if any(o in f"{s['name']}{s.get('producer') or ''}{s.get('platform') or ''}" for o in NO_AI_OUTLETS)})
    ext = [i for i in ext if i["source"] not in no_ai]
    items_by_id = {i["id"]: i for i in ext}
    dropped = []
    kept = []
    for c in claims:
        vs = [dict(v, items=[i for i in v["items"] if i in items_by_id]) for v in c["variants"]]
        lost = sum(len(v["items"]) for v in c["variants"]) > sum(len(v["items"]) for v in vs)
        vs = [v for v in vs if v["items"]]
        if not vs:
            dropped.append(f"{c['id']} {c['topic']}")
            continue
        kept.append(dict(c, variants=vs, lost_excluded=lost))
    claims = kept
    src_ok = {k: s for k, s in src.items() if k not in no_ai}
    unassigned = sorted(set(items_by_id) - {i for c in claims for v in c["variants"] for i in v["items"]}
                        - {c["correction"]["item"] for c in claims if c.get("correction")})
    judged = judge(claims, items_by_id, src)
    recheck_todo = apply_recheck_rules(judged, {c["id"]: c for c in claims})
    json.dump(judged, open(os.path.join(case_dir, "out", "3_status.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    wi = writer_input(judged)
    json.dump(wi, open(os.path.join(case_dir, "out", "writer_input.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    script_path = os.path.join(case_dir, "out", "4_script.md")
    script = open(script_path, encoding="utf-8").read() if os.path.exists(script_path) else ""
    copies = []
    for s in src.values():
        n, frag = longest_common(script, s["text"])
        copies.append({"source": s["name"], "longest": n, "fragment": frag, "flag": n >= COPY_LIMIT})
    allowed = set()
    for w in wi:
        for v in w["values"]:
            allowed |= numbers(v["value"])
        if w["correction"]:
            allowed |= numbers(w["correction"]["with"])
        allowed |= numbers(w["topic"])
        for v in w["values"]:
            for pub in v["published"]:
                allowed |= numbers(pub)
    # 情報源の数を数えた数値（「報道3社」など）は、情報源の総数までの整数を許す
    allowed |= {str(n) for n in range(1, len(src) + 1)}
    stray = sorted(numbers(script) - allowed)
    unit_allowed = set()
    for w in wi:
        unit_allowed |= unit_tokens(w["topic"])
        for v in w["values"]:
            unit_allowed |= unit_tokens(v["value"])
        if w["correction"]:
            unit_allowed |= unit_tokens(w["correction"]["with"])
        # 発表・報道の「時刻」は使ってよい（「朝8時の発表」など）。日付は出来事の日と混同しやすいので許さない
        for v in w["values"]:
            for pub in v["published"]:
                for h in re.findall(r"(\d{1,2}):\d{2}", pub):
                    h = int(h)
                    unit_allowed |= {f"{h}時", f"{h - 12}時"} if h > 12 else {f"{h}時"}
    stray_units = sorted(unit_tokens(script) - unit_allowed)
    screen = check_screen(case_dir, judged, src, allowed, script)
    adopted = {j["id"] for j in judged if j["adopt"]}
    sp_probs, sp_review, sp_record = speaker_check.check_speakers(
        [c for c in claims if c["id"] in adopted], items_by_id, src, case.get("schema", "") >= "0.8")
    sp_review += speaker_check.wording_of(case_dir, script)
    held = [f"{j['id']} {j['topic']}" for j in judged if j.get("hold")]
    checks = {"公開保留（重大・出典未特定）": held, "再調査が済んでいない項目": recheck_todo, "規約により材料から外した資料": no_ai, "規約により外れた情報": dropped, "画面表示の検査": screen, "根拠の文が元記事にない項目": bad_quotes, "照合でどこにも入っていない項目": unassigned,
              "原稿の流用検査": copies, "情報表にない数値": stray,
              "情報表にない数値と単位・日付の組み合わせ": stray_units,
              "入力資料にない出どころ名": attributions_in(script, src_ok, judged),
              "発言者が書かれていない発言": speakers_missing(judged, script),
              "要確認：因果関係を述べている文": causal_sentences(script),
              "見方と事実の一言の問題": note_check.check_case(case_dir, script, src, adopted),
              "発言者の根拠の問題": sp_probs, "要確認：発言者・主語・図": sp_review, "発言の記録": sp_record}
    checks["要確認：意見に聞こえる言葉"] = wording_check.lines(script + "\n" + "\n".join(screen_words(case_dir)))
    checks["止める問題"] = stop_reasons(checks)
    checks["検査した原稿"] = fingerprint(case_dir)
    json.dump(checks, open(os.path.join(case_dir, "out", "5_checks.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    write_report(case_dir, case, src, ext, judged, script, checks)
    write_meta(case_dir, case)
    print(case["title"], "→ 公開保留", held, "／再調査待ち", recheck_todo, "／外した資料", no_ai, "／画面の問題", screen.get("problems", "画面データなし"),
          "／根拠なし", len(bad_quotes), "／未整理", len(unassigned),
          "／流用疑い", sum(c["flag"] for c in copies), "／余分な数値", stray,
          "／単位・日付", stray_units, "／出どころ名", checks["入力資料にない出どころ名"],
          "／発言者なし", checks["発言者が書かれていない発言"],
          "／因果の文", len(checks["要確認：因果関係を述べている文"]),
          "／発言者の根拠", sp_probs, "／要確認", len(sp_review))


def screen_words(case_dir):
    """画面に出す文字（題を含む）を取り出す。"""
    p = os.path.join(case_dir, "6_screen.json")
    p = p if os.path.exists(p) else os.path.join(case_dir, "out", "6_screen.json")
    out = []

    def walk(x, key=""):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) and key not in ("claims", "type"):
            out.append(x)
    if os.path.exists(p):
        walk(load(p))
    tp = os.path.join(HERE_ROOT, "video", "titles.json")
    if os.path.exists(tp):
        out.append(load(tp).get(os.path.basename(os.path.normpath(case_dir)), ""))
    return out


def stop_reasons(k):
    """1つでも残っていれば公開用の動画を作らない項目。"""
    out = [f"画面：{x}" for x in k["画面表示の検査"].get("problems", ["画面データなし"])]
    out += [f"文の写しの疑い：{c['source']}「{c['fragment']}」" for c in k["原稿の流用検査"] if c["flag"]]
    for name in ("再調査が済んでいない項目", "根拠の文が元記事にない項目", "照合でどこにも入っていない項目", "情報表にない数値",
                 "情報表にない数値と単位・日付の組み合わせ", "入力資料にない出どころ名", "発言者が書かれていない発言", "発言者の根拠の問題", "見方と事実の一言の問題"):
        out += [f"{name}：{x}" for x in k[name]]
    return out


def fingerprint(case_dir):
    """検査したあとに原稿や画面が書き換えられていないかを、動画を作るときに確かめるための印。"""
    import hashlib
    h = hashlib.sha256()
    for f in ("2_align.json", "4_script.md", "6_screen.json", "7_note.json"):
        p = os.path.join(case_dir, "out", f)
        if os.path.exists(p):
            h.update(open(p, encoding="utf-8").read().encode("utf-8"))
    return h.hexdigest()[:16]


def write_meta(case_dir, case):
    """だれが・どの版で作ったかを毎回記録する（GitHubでの透明性のため）。"""
    import datetime, hashlib
    here = os.path.dirname(os.path.abspath(__file__))
    h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()[:12]
    prompts = {f: h(os.path.join(here, "prompts", f)) for f in sorted(os.listdir(os.path.join(here, "prompts")))
               if f.endswith(".md") and "_v" not in f}
    meta = {"engine_version": VERSION, "engine_file": h(os.path.join(here, "engine.py")), "prompts": prompts,
            "ai_model": case.get("ai_model", AI_MODEL), "selection": case.get("selection", "（未記録）"),
            "no_ai_outlets": NO_AI_OUTLETS, "checked_at": datetime.datetime.now().isoformat(timespec="seconds")}
    json.dump(meta, open(os.path.join(case_dir, "out", "0_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def write_report(case_dir, case, src, ext, judged, script, checks):
    L = [f"# テスト {case['id']}：{case['title']}", "", "## 入力資料"]
    for s in src.values():
        kind = {"primary": "一次資料", "official": "本人側の公式発表", "aggregator": "まとめサイト"}.get(s["kind"], "報道")
        L.append(f"- {s['id']}：{s['name']}（{kind}、{s['published']}、制作：{s['producer'] or '不明'}、掲載：{s['platform']}）")
    L += ["", "## 仕込んだ罠と、期待する扱い"] + [f"- {t['trap']} → {t['expect']}" for t in case["traps"]]
    L += ["", "## 抽出された情報（工程1）", "", "| ID | 種類 | 内容 | 出どころ表示 |", "|---|---|---|---|"]
    tn = {"fact": "事実", "statement": "発言", "inference": "推測・解釈", "evaluation": "評価", "correction": "訂正", "background": "前提知識"}
    for i in ext:
        sp = f"（{i['speaker']}）" if i.get("speaker") else ""
        L.append(f"| {i['id']} | {tn[i['type']]} | {i['content']}{sp} | {i.get('attribution','')} |")
    L += ["", "## 情報ごとの確認状態と採否（工程2＋プログラム判定）", "",
          "| 論点 | 種類 | 内容（出どころ） | 確認状態 | 採否・理由 |", "|---|---|---|---|---|"]
    for j in judged:
        vals = "<br>".join(f"{v['value']}（{'・'.join(v['outlets'] + v['primary'])}）" for v in j["variants"])
        labs = "<br>".join("／".join(v["labels"]) for v in j["variants"])
        sp = f"：{j['speaker']}" if j["speaker"] else ""
        L.append(f"| {j['topic']}{sp} | {tn[j['type']]} | {vals} | {labs} | {'採用' if j['adopt'] else '不採用'}：{j['reason']} |")
    L += ["", "## 再構成されたニュース原稿（工程3：元記事を見ずに作成）", "", script.strip() or "（未作成）",
          "", "## 機械検査", ""]
    L.append(f"- 公開保留（重大な情報で出典を特定できない。再調査を続ける）：{checks['公開保留（重大・出典未特定）'] or 'なし'}")
    L.append(f"- 再調査が済んでいない項目（報道機関を確認できない情報）：{checks['再調査が済んでいない項目'] or 'なし'}")
    L.append(f"- 利用規約でAI利用を禁じる報道機関のため、材料から外した資料：{checks['規約により材料から外した資料'] or 'なし'}")
    L.append(f"- そのために使えなくなった情報：{checks['規約により外れた情報'] or 'なし'}")
    L.append(f"- 画面表示の検査：{checks['画面表示の検査'].get('problems', '画面データなし')}")
    L.append(f"- 根拠の文が元記事に見つからない項目：{checks['根拠の文が元記事にない項目'] or 'なし'}")
    L.append(f"- 照合でどこにも入っていない項目：{checks['照合でどこにも入っていない項目'] or 'なし'}")
    L.append(f"- 原稿にある、情報表にない数値：{checks['情報表にない数値'] or 'なし'}")
    L.append(f"- 情報表にない数値と単位・日付の組み合わせ：{checks['情報表にない数値と単位・日付の組み合わせ'] or 'なし'}")
    L.append(f"- 入力資料にない出どころ名：{checks['入力資料にない出どころ名'] or 'なし'}")
    L.append(f"- 発言者が書かれていない発言：{checks['発言者が書かれていない発言'] or 'なし'}")
    L.append(f"- 発言者の根拠の問題：{checks['発言者の根拠の問題'] or 'なし'}")
    L.append(f"- 要確認（発言者・大きな主語・図にできそうな数）：{checks['要確認：発言者・主語・図'] or 'なし'}")
    L += [f"  - 発言：{r['誰が']}／{r['何を']}／{r['何について']}／{r['どの資料で']}" for r in checks["発言の記録"]]
    L.append("- 要確認（因果関係を述べている文。根拠のある因果か、人が確認する）：")
    L += [f"  - {s}" for s in checks["要確認：因果関係を述べている文"]] or ["  - なし"]
    L.append("- 注：下の一致検査は言い回しの過度な再利用を見つける補助です。一致ゼロでも著作権上の問題がないとは判定しません。")
    for c in checks["原稿の流用検査"]:
        mark = "⚠流用の疑い" if c["flag"] else "OK"
        L.append(f"- 元記事との最長一致（{c['source']}）：{c['longest']}文字「{c['fragment']}」 {mark}")
    ev = os.path.join(case_dir, "out", "6_evaluation.md")
    if os.path.exists(ev):
        L += ["", open(ev, encoding="utf-8").read().strip()]
    open(os.path.join(case_dir, "report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
