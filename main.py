"""
Lab Group Randomiser
Fair, mixed lab groups every week. Standard library only (Python 3.8+).

Run:   python main.py
CSV:   header row with columns  name, gender, branch
Keys:  Ctrl+R shuffle, Ctrl+S save & print
"""
import csv
import itertools
import json
import random
import time
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
HISTORY_FILE = HERE / "history.json"
DEFAULT_CSV = HERE / "class_list.csv"

# Lab-notebook palette: graph paper, white benches, ink text
PAPER, GRID, BENCH, INK, MUTED = "#E8EEF4", "#D5DEE8", "#FFFFFF", "#1B2A41", "#6B7A90"
CHIP, CHIP_HOVER, WARN = "#F1F4F8", "#E2E9F2", "#D9480F"
ACCENTS = ["#0F9D8A", "#4B5BD6", "#E0A100", "#C2397A", "#2D8CDB", "#7A4BD6", "#3FA34D", "#E8590C"]
CARD_W, CHIP_H, GAP, HEAD_H = 240, 36, 20, 52
FONT = "Segoe UI"


# ---------------------------------------------------------------- logic
def load_students(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f)
        students = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in rows]
    return [s for s in students if s.get("name")]


def load_history():
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return {frozenset(p) for p in data.get("pairs", [])}
    except (OSError, ValueError):
        return set()


def save_history(name_groups):
    pairs = [list(p) for g in name_groups for p in itertools.combinations(sorted(g), 2)]
    HISTORY_FILE.write_text(json.dumps({"date": date.today().isoformat(), "pairs": pairs}, indent=2),
                            encoding="utf-8")


def repeats_in(names, history):
    return sum(frozenset(p) in history for p in itertools.combinations(names, 2))


def _score(groups, students, history):
    return sum(repeats_in([students[i]["name"] for i in g], history) for g in groups)


def make_groups(students, size, balance=None, history=frozenset(), tries=500):
    """Create random benches, with one highest-mark student on each bench.

    The top ``number of benches`` students are distributed one per bench;
    everyone else is shuffled into the remaining seats. Students with missing
    marks are treated as 0 until marks are entered in the class CSV.
    """
    if not students:
        return [], 0
    n_groups = max(1, (len(students) + size - 1) // size)

    def marks(i):
        try:
            return float(students[i].get("marks", "") or 0)
        except (TypeError, ValueError):
            return 0.0

    best, best_score = None, None
    for _ in range(tries):
        # Randomize ties, then select the highest scorers for the reserved seats.
        ranked = list(range(len(students)))
        random.shuffle(ranked)
        ranked.sort(key=marks, reverse=True)
        top_students, remaining = ranked[:n_groups], ranked[n_groups:]
        random.shuffle(remaining)
        groups = [[sid] for sid in top_students]

        # Optional gender/branch balancing applies only to the remaining seats.
        if balance:
            random.shuffle(remaining)
            categories = {}
            for sid in remaining:
                categories.setdefault(students[sid].get(balance, ""), []).append(sid)
            remaining = []
            for category in categories.values():
                random.shuffle(category)
                remaining.extend(category)
            random.shuffle(remaining)

        # Fill benches round-robin without exceeding the requested bench size.
        for sid in remaining:
            available = [gi for gi, group in enumerate(groups) if len(group) < size]
            if not available:
                groups.append([])
                available = [len(groups) - 1]
            gi = random.choice(available)
            groups[gi].append(sid)

        score = _score(groups, students, history)
        if best_score is None or score < best_score:
            best, best_score = groups, score
        if score == 0:
            break
    return best, best_score


def color_for(value):
    return ACCENTS[sum(map(ord, value or "?")) % len(ACCENTS)]


def rrect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


# ---------------------------------------------------------------- GUI
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Marks-Based Bench Randomiser")
        self.geometry("1120x720")
        self.minsize(720, 460)
        self.configure(bg=PAPER)
        self.students, self.groups, self.history = [], [], load_history()
        self.pos, self.rects, self.cards = {}, {}, []
        self.drag, self.anim_id, self._resize_job = None, 0, None
        self._style()
        self._toolbar()
        self._canvas()
        self.bind("<Control-r>", lambda e: self.shuffle())
        self.bind("<Control-s>", lambda e: self.save())
        self.after(100, lambda: self.load(DEFAULT_CSV) if DEFAULT_CSV.exists() else self.empty_state())

    # ---- setup
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TFrame", background=BENCH)
        s.configure("TLabel", background=BENCH, foreground=INK, font=(FONT, 10))
        s.configure("Title.TLabel", font=(FONT, 16, "bold"))
        s.configure("Status.TLabel", foreground=MUTED)
        s.configure("TButton", background=CHIP, foreground=INK, borderwidth=0, padding=(14, 8),
                    font=(FONT, 10, "bold"), focuscolor=ACCENTS[1])
        s.map("TButton", background=[("active", CHIP_HOVER)])
        s.configure("Go.TButton", background=ACCENTS[0], foreground="white")
        s.map("Go.TButton", background=[("active", "#0C8475")])
        for w in ("TSpinbox", "TCombobox"):
            s.configure(w, fieldbackground=CHIP, background=CHIP, foreground=INK, arrowcolor=INK,
                        borderwidth=0, padding=5)
        s.map("TCombobox", fieldbackground=[("readonly", CHIP)])

    def _toolbar(self):
        bar = ttk.Frame(self, padding=(20, 12))
        bar.pack(fill="x")
        ttk.Label(bar, text="\u2697  Lab Group Randomiser", style="Title.TLabel").pack(side="left", padx=(0, 24))
        ttk.Button(bar, text="Load class list", command=self.pick_csv).pack(side="left", padx=4)
        ttk.Label(bar, text="Group size").pack(side="left", padx=(16, 6))
        self.size = tk.IntVar(value=4)
        ttk.Spinbox(bar, from_=2, to=12, width=4, textvariable=self.size).pack(side="left")
        ttk.Label(bar, text="Balance by").pack(side="left", padx=(16, 6))
        self.balance = tk.StringVar(value="gender")
        ttk.Combobox(bar, values=["none", "gender", "branch"], width=8, state="readonly",
                     textvariable=self.balance).pack(side="left")
        ttk.Button(bar, text="Shuffle", style="Go.TButton", command=self.shuffle).pack(side="left", padx=(16, 4))
        ttk.Button(bar, text="Save & print", command=self.save).pack(side="left", padx=4)
        self.status = ttk.Label(bar, text="", style="Status.TLabel")
        self.status.pack(side="right")

    def _canvas(self):
        wrap = tk.Frame(self, bg=PAPER)
        wrap.pack(fill="both", expand=True)
        self.cv = tk.Canvas(wrap, bg=PAPER, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.cv.bind("<Configure>", self._on_resize)
        self.cv.tag_bind("chip", "<ButtonPress-1>", self.on_press)
        self.cv.tag_bind("chip", "<B1-Motion>", self.on_motion)
        self.cv.tag_bind("chip", "<ButtonRelease-1>", self.on_release)
        self.cv.tag_bind("chip", "<Enter>", lambda e: self._hover(True))
        self.cv.tag_bind("chip", "<Leave>", lambda e: self._hover(False))
        self.bind_all("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.bind_all("<Button-4>", lambda e: self.cv.yview_scroll(-1, "units"))
        self.bind_all("<Button-5>", lambda e: self.cv.yview_scroll(1, "units"))

    # ---- actions
    def pick_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            students = load_students(path)
        except (OSError, csv.Error) as e:
            messagebox.showerror("Can't read file", str(e))
            return
        if not students:
            messagebox.showerror("No students found", "The CSV needs a header row with a 'name' column.")
            return
        self.students, self.groups = students, []
        self.cv.delete("chip", "empty")
        self.pos.clear()
        self.rects.clear()
        self.shuffle()

    def shuffle(self):
        if not self.students:
            return self.pick_csv()
        try:
            size = max(2, int(self.size.get()))
        except (tk.TclError, ValueError):
            size = 4
        balance = None if self.balance.get() == "none" else self.balance.get()
        self.history = load_history()
        self.groups, reps = make_groups(self.students, size, balance, self.history)
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        start = (w / 2 - CARD_W / 2, self.cv.canvasy(h / 2))
        for sid in range(len(self.students)):
            if sid not in self.pos:
                self.make_chip(sid, *start)
        self.layout(stagger=True)
        msg = "No repeats from last week" if reps == 0 else f"{reps} repeated pair(s) couldn't be avoided"
        self.flash(f"{len(self.students)} students in {len(self.groups)} benches. One top scorer per bench. {msg}.")

    def save(self):
        if not self.groups:
            return
        out = HERE / f"groups_{date.today().isoformat()}.csv"
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["bench", "name", "marks", "gender", "branch"])
            for gi, g in enumerate(self.groups, 1):
                for sid in g:
                    s = self.students[sid]
                    writer.writerow([gi, s["name"], s.get("marks", ""), s.get("gender", ""), s.get("branch", "")])
        save_history([[self.students[i]["name"] for i in g] for g in self.groups if g])
        print(f"\nLab groups for {date.today():%d %b %Y}")
        for gi, g in enumerate(self.groups, 1):
            print(f"  Group {gi}: " + ", ".join(self.students[i]["name"] for i in g))
        self.flash(f"Saved {out.name} and updated history.json")

    # ---- drawing
    def make_chip(self, sid, x, y):
        s, tag = self.students[sid], ("chip", f"s{sid}")
        self.rects[sid] = rrect(self.cv, x, y, x + CARD_W - 24, y + CHIP_H, 10, fill=CHIP, outline="", tags=tag)
        self.cv.create_oval(x + 12, y + 13, x + 22, y + 23, fill=color_for(s.get("branch")), outline="", tags=tag)
        name = s["name"] if len(s["name"]) <= 20 else s["name"][:19] + "\u2026"
        self.cv.create_text(x + 32, y + CHIP_H / 2, text=name, anchor="w", fill=INK,
                            font=(FONT, 10, "bold"), tags=tag)
        meta = " / ".join(v for v in (s.get("marks", "") + " marks" if s.get("marks", "") else "No marks", s.get("gender", ""), s.get("branch", "")) if v)
        self.cv.create_text(x + CARD_W - 36, y + CHIP_H / 2, text=meta, anchor="e", fill=MUTED,
                            font=(FONT, 9), tags=tag)
        self.pos[sid] = (x, y)

    def layout(self, animate=True, stagger=False):
        cv = self.cv
        w = max(cv.winfo_width(), CARD_W + 2 * GAP)
        cols = max(1, (w - GAP) // (CARD_W + GAP))
        x0 = (w - cols * (CARD_W + GAP) + GAP) // 2
        cv.delete("card", "grid")
        self.cards, targets, y = [], {}, GAP
        for r in range(0, len(self.groups), cols):
            row = self.groups[r:r + cols]
            h = HEAD_H + max(1, max(len(g) for g in row)) * (CHIP_H + 8) + 6
            for c, g in enumerate(row):
                gi, x = r + c, x0 + c * (CARD_W + GAP)
                self.draw_card(gi, g, x, y, h)
                for k, sid in enumerate(g):
                    targets[sid] = (x + 12, y + HEAD_H + k * (CHIP_H + 8))
            y += h + GAP
        bottom = max(y, cv.winfo_height())
        for gx in range(0, w, 24):  # graph-paper background
            cv.create_line(gx, 0, gx, bottom, fill=GRID, tags="grid")
        for gy in range(0, bottom, 24):
            cv.create_line(0, gy, w, gy, fill=GRID, tags="grid")
        cv.tag_lower("card")
        cv.tag_lower("grid")
        cv.configure(scrollregion=(0, 0, w, y))
        self.move_to(targets, animate, stagger)

    def draw_card(self, gi, g, x, y, h):
        color = ACCENTS[gi % len(ACCENTS)]
        rrect(self.cv, x + 3, y + 4, x + CARD_W + 3, y + h + 4, 16, fill=GRID, outline="", tags="card")
        rect = rrect(self.cv, x, y, x + CARD_W, y + h, 16, fill=BENCH, outline=BENCH, width=2, tags="card")
        self.cv.create_rectangle(x + 14, y + 16, x + 18, y + 36, fill=color, outline="", tags="card")
        self.cv.create_text(x + 26, y + 26, text=f"Bench {gi + 1}", anchor="w", fill=INK,
                            font=(FONT, 13, "bold"), tags="card")
        reps = repeats_in([self.students[i]["name"] for i in g], self.history)
        info = f"{reps} repeat pair" + ("s" if reps > 1 else "") if reps else f"{len(g)} students"
        self.cv.create_text(x + CARD_W - 14, y + 26, text=info, anchor="e", fill=WARN if reps else MUTED,
                            font=(FONT, 9, "bold" if reps else "normal"), tags="card")
        self.cards.append((x, y, x + CARD_W, y + h, rect, color))

    def empty_state(self):
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        self.cv.create_text(w / 2, h / 2, text="Load a class list CSV (name, marks, gender, branch). Top scorer goes to each bench.",
                            fill=MUTED, font=(FONT, 13), tags="empty")

    # ---- animation
    def _place(self, sid, x, y):
        ox, oy = self.pos[sid]
        self.cv.move(f"s{sid}", x - ox, y - oy)
        self.pos[sid] = (x, y)

    def move_to(self, targets, animate=True, stagger=False):
        self.anim_id += 1
        aid, starts, order = self.anim_id, dict(self.pos), list(targets)
        if not animate:
            for sid, (tx, ty) in targets.items():
                self._place(sid, tx, ty)
            return
        t0, dur = time.perf_counter(), 0.45

        def ease(t):  # ease-out-back: a small overshoot so chips "settle" into place
            t -= 1
            return 1 + 2.7 * t ** 3 + 1.7 * t ** 2

        def step():
            if aid != self.anim_id:
                return
            now, done = time.perf_counter() - t0, True
            for i, sid in enumerate(order):
                if self.drag and self.drag["sid"] == sid:
                    continue
                t = min(1.0, max(0.0, (now - (i * 0.03 if stagger else 0)) / dur))
                done &= t >= 1
                (sx, sy), (tx, ty), e = starts[sid], targets[sid], ease(t)
                self._place(sid, sx + (tx - sx) * e, sy + (ty - sy) * e)
            if not done:
                self.after(15, step)
        step()

    def flash(self, text):
        self.status.configure(text=text)
        a = [int(ACCENTS[0][i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(MUTED[i:i + 2], 16) for i in (1, 3, 5)]

        def fade(k=0):
            t = k / 30
            self.status.configure(foreground="#%02x%02x%02x" % tuple(int(p + (q - p) * t) for p, q in zip(a, b)))
            if k < 30:
                self.after(60, fade, k + 1)
        fade()

    def _on_resize(self, _):
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(80, lambda: self.layout() if self.groups else None)

    # ---- drag and drop
    def _sid_current(self):
        for t in self.cv.gettags("current"):
            if t[0] == "s" and t[1:].isdigit():
                return int(t[1:])
        return None

    def _hover(self, on):
        sid = self._sid_current()
        if sid is not None and not self.drag:
            self.cv.itemconfigure(self.rects[sid], fill=CHIP_HOVER if on else CHIP)
            self.cv.configure(cursor="hand2" if on else "")

    def _card_at(self, x, y):
        for i, (x1, y1, x2, y2, *_ ) in enumerate(self.cards):
            if x1 <= x <= x2 and y1 <= y <= y2:
                return i
        return None

    def _highlight(self, gi, on):
        if gi is not None:
            _, _, _, _, rect, color = self.cards[gi]
            self.cv.itemconfigure(rect, outline=color if on else BENCH)

    def on_press(self, e):
        sid = self._sid_current()
        if sid is None:
            return
        self.drag = {"sid": sid, "x": self.cv.canvasx(e.x), "y": self.cv.canvasy(e.y), "over": None}
        self.cv.tag_raise(f"s{sid}")
        self.cv.itemconfigure(self.rects[sid], fill=BENCH, outline=INK, width=2)
        self.cv.configure(cursor="fleur")

    def on_motion(self, e):
        d = self.drag
        if not d:
            return
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        px, py = self.pos[d["sid"]]
        self._place(d["sid"], px + x - d["x"], py + y - d["y"])
        d["x"], d["y"] = x, y
        over = self._card_at(x, y)
        if over != d["over"]:
            self._highlight(d["over"], False)
            self._highlight(over, True)
            d["over"] = over

    def on_release(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        sid, gi = d["sid"], d["over"]
        self._highlight(gi, False)
        self.cv.itemconfigure(self.rects[sid], fill=CHIP, outline="", width=1)
        self.cv.configure(cursor="")
        if gi is not None and sid not in self.groups[gi]:
            for g in self.groups:
                if sid in g:
                    g.remove(sid)
            self.groups[gi].append(sid)
            self.flash(f"Moved {self.students[sid]['name']} to Bench {gi + 1}")
        self.layout()


if __name__ == "__main__":
    App().mainloop()
