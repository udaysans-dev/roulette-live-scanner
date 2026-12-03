import tkinter as tk
from tkinter import ttk, messagebox
import sys, os, threading, time, math, re
from collections import Counter
from mss import mss
from PIL import Image, ImageOps, ImageEnhance, ImageFilter
import pytesseract

APP_TITLE = "Roulette Live Scanner — OCR + Candidate Analysis"
RED_NUMBERS = {1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36}
# European single-zero wheel order (clockwise).
WHEEL_ORDER = [0,32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8,23,10,5,24,16,33,1,20,14,31,9,22,18,29,7,28,12,35,3,26]

if getattr(sys, "frozen", False):
    bundled_tesseract = os.path.join(os.path.dirname(sys.executable), "Tesseract-OCR", "tesseract.exe")
    if os.path.exists(bundled_tesseract):
        pytesseract.pytesseract.tesseract_cmd = bundled_tesseract

class RegionSelector(tk.Toplevel):
    def __init__(self, master, callback, prompt):
        super().__init__(master)
        self.callback = callback
        self.attributes("-fullscreen", True)
        self.attributes("-alpha", 0.28)
        self.attributes("-topmost", True)
        self.configure(bg="black")
        self.start = None
        self.rect = None
        self.canvas = tk.Canvas(self, cursor="cross", bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(28, 28, anchor="nw", text=prompt, fill="white",
                                font=("Segoe UI", 17, "bold"))
        self.canvas.bind("<ButtonPress-1>", self.down)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.up)
        self.bind("<Escape>", lambda e: self.destroy())

    def down(self, e):
        self.start = (e.x_root, e.y_root)
        self.rect = self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="#00ffff", width=3)

    def move(self, e):
        if self.start and self.rect:
            x0, y0 = self.start
            self.canvas.coords(self.rect, x0, y0, e.x_root, e.y_root)

    def up(self, e):
        if not self.start:
            return
        x0, y0 = self.start
        left, top = min(x0, e.x_root), min(y0, e.y_root)
        width, height = abs(e.x_root-x0), abs(e.y_root-y0)
        if width < 80 or height < 50:
            messagebox.showwarning("Area too small", "Select the full number grid.")
            return
        self.callback({"left": left, "top": top, "width": width, "height": height})
        self.destroy()

class ScannerApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("570x760+70+60")
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#111827")
        self.region = None
        self.running = False
        self.history = []
        self.last_signature = None
        self.scan_lock = threading.Lock()
        self._build()

    def _build(self):
        style = ttk.Style()
        try: style.theme_use("clam")
        except: pass
        style.configure("TButton", font=("Segoe UI", 9), padding=5)
        style.configure("TLabel", background="#111827", foreground="#f9fafb", font=("Segoe UI", 9))
        style.configure("Head.TLabel", font=("Segoe UI", 15, "bold"), foreground="#67e8f9")
        style.configure("Small.TLabel", foreground="#cbd5e1")
        ttk.Label(self.root, text="ROULETTE LIVE SCANNER", style="Head.TLabel").pack(anchor="w", padx=14, pady=(12,2))
        ttk.Label(self.root, text="Local OCR • Read-only • Statistical candidates are not predictions of certainty",
                  style="Small.TLabel").pack(anchor="w", padx=14, pady=(0,8))

        row = tk.Frame(self.root, bg="#111827"); row.pack(fill="x", padx=10, pady=3)
        ttk.Button(row, text="Select number grid", command=self.select_region).pack(side="left", padx=3)
        self.start_btn = ttk.Button(row, text="Start scanning", command=self.toggle); self.start_btn.pack(side="left", padx=3)
        ttk.Button(row, text="Clear", command=self.clear).pack(side="left", padx=3)

        row2 = tk.Frame(self.root, bg="#111827"); row2.pack(fill="x", padx=12, pady=4)
        ttk.Label(row2, text="Grid columns:").pack(side="left")
        self.cols_var = tk.StringVar(value="10")
        ttk.Combobox(row2, textvariable=self.cols_var, values=["8","9","10","11","12"], width=4, state="readonly").pack(side="left", padx=4)
        ttk.Label(row2, text="Rows:").pack(side="left")
        self.rows_var = tk.StringVar(value="10")
        ttk.Combobox(row2, textvariable=self.rows_var, values=["5","8","9","10","11","12"], width=4, state="readonly").pack(side="left", padx=4)
        ttk.Label(row2, text="Interval:").pack(side="left", padx=(10,0))
        self.interval_var = tk.StringVar(value="2")
        ttk.Combobox(row2, textvariable=self.interval_var, values=["1","2","3","5"], width=4, state="readonly").pack(side="left", padx=4)
        ttk.Label(row2, text="Candidates:").pack(side="left", padx=(10,0))
        self.mode_var = tk.StringVar(value="15")
        ttk.Combobox(row2, textvariable=self.mode_var, values=["15","7"], width=4, state="readonly").pack(side="left", padx=4)

        self.status = tk.StringVar(value="Status: Select the visible Last 500 number grid.")
        ttk.Label(self.root, textvariable=self.status, wraplength=530).pack(anchor="w", padx=14, pady=5)

        panel = tk.Frame(self.root, bg="#1f2937", padx=10, pady=8); panel.pack(fill="x", padx=12, pady=4)
        self.count_label = tk.Label(panel, text="Recognised cells: 0", bg="#1f2937", fg="white", font=("Segoe UI", 11, "bold"))
        self.count_label.pack(anchor="w")
        self.summary = tk.Label(panel, text="Waiting for scan…", bg="#1f2937", fg="#d1d5db",
                                justify="left", anchor="w", font=("Consolas", 9))
        self.summary.pack(fill="x", pady=(6,0))

        pred = tk.Frame(self.root, bg="#1f2937", padx=10, pady=8); pred.pack(fill="x", padx=12, pady=4)
        tk.Label(pred, text="RANKED CANDIDATES — frequency-based descriptive shortlist",
                 bg="#1f2937", fg="#67e8f9", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.candidates = tk.Label(pred, text="Waiting for valid grid readings…", bg="#1f2937", fg="white",
                                   justify="left", anchor="w", font=("Consolas", 10))
        self.candidates.pack(fill="x", pady=(5,0))
        self.disclaimer = tk.Label(pred, text="No statistical method can reliably predict a fair independent roulette spin.",
                                   bg="#1f2937", fg="#fbbf24", justify="left", wraplength=510, font=("Segoe UI", 8))
        self.disclaimer.pack(anchor="w", pady=(6,0))

        ttk.Label(self.root, text="Cell-by-cell OCR preview (row-major; verify against Stake):").pack(anchor="w", padx=14, pady=(7,2))
        self.preview = tk.Text(self.root, height=10, bg="#030712", fg="#a7f3d0",
                               insertbackground="white", wrap="word", font=("Consolas", 9))
        self.preview.pack(fill="both", expand=True, padx=12, pady=(0,8))
        self.preview.insert("1.0", "Each tile is OCR'd separately to prevent adjacent numbers merging.")
        self.preview.configure(state="disabled")
        ttk.Button(self.root, text="Hide / show", command=self.minimize).pack(anchor="e", padx=14, pady=(0,10))

    def minimize(self):
        if self.root.state() == "iconic": self.root.deiconify()
        else: self.root.iconify()

    def select_region(self):
        if self.running: self.toggle()
        self.root.withdraw()
        self.root.after(300, lambda: RegionSelector(
            self.root, self.set_region,
            "Drag around ONLY the visible number tiles. Exclude headings and Recent Rounds slider. Esc cancels."
        ))

    def set_region(self, region):
        self.region = region
        self.root.deiconify()
        self.status.set(f"Grid area selected: {region['width']}×{region['height']} px. Set rows/columns to match visible tiles.")

    def toggle(self):
        if not self.region:
            messagebox.showinfo("Select area first", "Select the visible number grid first.")
            return
        if not self.running:
            self.running = True
            self.start_btn.configure(text="Stop scanning")
            self.status.set("Scanning selected grid…")
            threading.Thread(target=self.scan_loop, daemon=True).start()
        else:
            self.running = False
            self.start_btn.configure(text="Start scanning")
            self.status.set("Paused.")

    @staticmethod
    def ocr_cell(cell):
        # Use a tight crop and single-character/word segmentation for each tile.
        cell = cell.crop((int(cell.width*.12), int(cell.height*.12),
                          int(cell.width*.88), int(cell.height*.88)))
        cell = ImageOps.grayscale(cell)
        cell = ImageEnhance.Contrast(cell).enhance(2.4)
        cell = cell.resize((max(50, cell.width*4), max(45, cell.height*4)))
        cell = cell.filter(ImageFilter.SHARPEN)
        raw = pytesseract.image_to_string(cell, config="--psm 8 -c tessedit_char_whitelist=0123456789").strip()
        digits = re.sub(r"[^0-9]", "", raw)
        if not digits or len(digits) > 2: return None
        try:
            n = int(digits)
            return n if 0 <= n <= 36 else None
        except: return None

    def scan_loop(self):
        while self.running:
            start = time.time()
            try:
                cols, rows = int(self.cols_var.get()), int(self.rows_var.get())
                with mss() as sct:
                    shot = sct.grab(self.region)
                    img = Image.frombytes("RGB", shot.size, shot.rgb)
                cw, ch = img.width/cols, img.height/rows
                values, cell_rows = [], []
                for r in range(rows):
                    line = []
                    for c in range(cols):
                        cell = img.crop((round(c*cw), round(r*ch), round((c+1)*cw), round((r+1)*ch)))
                        line.append(self.ocr_cell(cell))
                    cell_rows.append(line)
                    values.extend(line)
                valid = [v for v in values if v is not None]
                signature = tuple(values)
                if valid:
                    self.root.after(0, self.update_ui, cell_rows, valid)
                self.root.after(0, self.status.set,
                    f"Scan complete: {len(valid)}/{rows*cols} cells recognised. Invalid/unclear cells are left blank.")
            except Exception as e:
                self.root.after(0, self.status.set, f"Scanner error: {str(e)[:150]}")
            elapsed = time.time()-start
            try: delay = max(1.0, float(self.interval_var.get())-elapsed)
            except: delay = 1.0
            time.sleep(delay)

    def update_ui(self, cell_rows, valid):
        self.history = valid[:]
        self.count_label.config(text=f"Recognised cells: {len(valid)} / {sum(len(r) for r in cell_rows)} visible cells")
        self.summary.config(text=self.make_summary(valid))
        self.candidates.config(text=self.make_candidates(valid))
        lines = ["  ".join("--" if n is None else f"{n:>2}" for n in row) for row in cell_rows]
        self.preview.configure(state="normal")
        self.preview.delete("1.0","end")
        self.preview.insert("1.0", "\n".join(lines))
        self.preview.configure(state="disabled")

    def make_summary(self, nums):
        if not nums: return "No valid numbers detected."
        c = Counter(nums)
        nonzero = [n for n in nums if n != 0]
        red = sum(n in RED_NUMBERS for n in nonzero)
        dozens = [sum(1<=n<=12 for n in nums), sum(13<=n<=24 for n in nums), sum(25<=n<=36 for n in nums)]
        cols = [sum(n!=0 and n%3==1 for n in nums), sum(n!=0 and n%3==2 for n in nums), sum(n!=0 and n%3==0 for n in nums)]
        pct = lambda x,d: f"{100*x/d:.1f}%" if d else "—"
        return (f"Red / Black: {pct(red,len(nonzero))} / {pct(len(nonzero)-red,len(nonzero))}\n"
                f"Dozens: {dozens[0]} | {dozens[1]} | {dozens[2]}    Columns: {cols[0]} | {cols[1]} | {cols[2]}\n"
                f"Most frequent: " + ", ".join(f"{n}({v})" for n,v in c.most_common(8)))

    def make_candidates(self, nums):
        if not nums: return "No candidates until valid numbers are read."
        counts = Counter(nums)
        # Rank only by observed frequency. Ties are stable and explicitly not predictive.
        ranked = sorted(range(37), key=lambda n: (-counts.get(n,0), n))
        take = int(self.mode_var.get())
        lines = []
        for start in range(0, take, 5):
            lines.append("   ".join(f"{i+1:02d}. {n:02d} ({counts.get(n,0)} hits)" for i,n in enumerate(ranked[start:start+5], start)))
        return "\n".join(lines) + "\nRanking is frequency-only; independent spins do not become more likely after past outcomes."

    def clear(self):
        self.history = []
        self.count_label.config(text="Recognised cells: 0")
        self.summary.config(text="History cleared.")
        self.candidates.config(text="Waiting for valid grid readings…")
        self.preview.configure(state="normal"); self.preview.delete("1.0","end"); self.preview.configure(state="disabled")

def main():
    root = tk.Tk()
    ScannerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
