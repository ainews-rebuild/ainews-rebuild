"""今日の5本メモ：人が見たニュースを、決まった順（rules/selection_manual_v1.json）で5つ記録するだけの画面。

保存先：data/picks/<日付>.json（自分の言葉で書いた話題だけなので、GitHub に上げてよい）
音声入力：入力欄をクリックしてから Windows キー + H で、話した言葉が文字になる。
"""
import datetime as dt
import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

ROOT = Path(__file__).resolve().parent.parent
RULE = json.loads((ROOT / "rules" / "selection_manual_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "picks"
FONT = ("BIZ UDゴシック", 13)


def main():
    root = tk.Tk()
    root.title("今日の5本メモ")
    root.geometry("900x720")
    f = tk.Frame(root, padx=16, pady=12)
    f.pack(fill="both", expand=True)

    tk.Label(f, text="日付（ニュースを見た日）", font=FONT).grid(row=0, column=0, sticky="w")
    date_v = tk.StringVar(value=dt.date.today().isoformat())
    tk.Entry(f, textvariable=date_v, font=FONT, width=14).grid(row=0, column=1, sticky="w")
    tk.Label(f, text="見た番組", font=FONT).grid(row=1, column=0, sticky="w")
    prog_v = tk.StringVar(value="NHKニュース7")
    tk.Entry(f, textvariable=prog_v, font=FONT, width=30).grid(row=1, column=1, sticky="w")

    rules = "\n".join("・" + r for r in RULE["rules"])
    tk.Label(f, text=rules, font=("BIZ UDゴシック", 10), justify="left", fg="#555", wraplength=840) \
        .grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 10))

    vars_ = {}
    for i, s in enumerate(RULE["slots"]):
        tk.Label(f, text=s["label"], font=FONT).grid(row=3 + i, column=0, sticky="w", pady=4)
        v = tk.StringVar()
        tk.Entry(f, textvariable=v, font=FONT, width=50).grid(row=3 + i, column=1, sticky="w", pady=4)
        vars_[s["id"]] = v

    n = 3 + len(RULE["slots"])
    tk.Label(f, text="飛ばしたもの（あれば）", font=FONT).grid(row=n, column=0, sticky="nw", pady=4)
    skip = tk.Text(f, font=FONT, width=50, height=4)
    skip.grid(row=n, column=1, sticky="w", pady=4)
    tk.Label(f, text="例：2番目は天気なので飛ばした／mixi総合1位は2番目と同じ話題なので2位を書いた",
             font=("BIZ UDゴシック", 10), fg="#555").grid(row=n + 1, column=1, sticky="w")

    path = lambda: OUT / f"{date_v.get().strip()}.json"

    def load_existing():
        p = path()
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            prog_v.set(d.get("program", ""))
            for it in d["items"]:
                if it["slot"] in vars_:
                    vars_[it["slot"]].set(it["topic"])
            skip.delete("1.0", "end")
            skip.insert("1.0", d.get("skipped", ""))

    def save():
        try:
            dt.date.fromisoformat(date_v.get().strip())
        except ValueError:
            messagebox.showerror("日付", "日付は 2026-12-20 のように書いてください")
            return
        empty = [s["label"] for s in RULE["slots"] if not vars_[s["id"]].get().strip()]
        if empty and not messagebox.askyesno("空欄があります", "空欄：\n" + "\n".join(empty) + "\n\nこのまま保存しますか？（空欄は欠番になります）"):
            return
        OUT.mkdir(parents=True, exist_ok=True)
        d = {"date": date_v.get().strip(), "rule": RULE["version"], "program": prog_v.get().strip(),
             "items": [{"slot": s["id"], "label": s["label"], "topic": vars_[s["id"]].get().strip()}
                       for s in RULE["slots"]],
             "skipped": skip.get("1.0", "end").strip(),
             "saved_at": dt.datetime.now().isoformat(timespec="seconds")}
        path().write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        messagebox.showinfo("保存しました", f"保存しました。\n{path()}\n\nあとは Claude に「今日の5本で作って」と伝えてください。")

    b = tk.Frame(f)
    b.grid(row=n + 2, column=0, columnspan=2, pady=16, sticky="w")
    tk.Button(b, text="保存する", font=FONT, command=save, width=14).pack(side="left")
    tk.Button(b, text="この日の記録を開く", font=FONT, command=load_existing, width=18).pack(side="left", padx=12)
    tk.Label(f, text="音声入力：入力欄をクリック → Windowsキー + H", font=("BIZ UDゴシック", 10), fg="#555") \
        .grid(row=n + 3, column=0, columnspan=2, sticky="w")
    load_existing()
    root.mainloop()


if __name__ == "__main__":
    main()
