
import tkinter as tk
import sys, os
from tkinter import ttk, messagebox
import threading, time, re, shutil
from collections import Counter
from mss import mss
from PIL import Image, ImageOps, ImageEnhance, ImageFilter
import pytesseract

APP_TITLE = "Roulette Live Scanner — local OCR"
# Use the bundled Tesseract when running from the installed Windows application.
if getattr(sys, "frozen", False):
    bundled_tesseract = os.path.join(os.path.dirname(sys.executable), "Tesseract-OCR", "tesseract.exe")
    if os.path.exists(bundled_tesseract):
        pytesseract.pytesseract.tesseract_cmd = bundled_tesseract

class RegionSelector(tk.Toplevel):
    def __init__(self, master, callback):
        super().__init__(master)
        self.callback = callback
        self.attributes("-fullscreen", True)
        self.attributes("-alpha", 0.25)
        self.attributes("-topmost", True)
        self.configure(bg="black")
        self.start = None
        self.rect = None
        self.canvas = tk.Canvas(self, cursor="cross", bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(30, 30, anchor="nw",
            text="Drag around the roulette LAST 500 number grid, then release. Press Esc to cancel.",
            fill="white", font=("Segoe UI", 18, "bold"))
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
        if width < 50 or height < 30:
            messagebox.showwarning("Area too small", "Please select the full Last 500 number grid.")
            return
        self.callback({"left": left, "top": top, "width": width, "height": height})
        self.destroy()

class ScannerApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("430x590+80+100")
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#111827")
        self.region = None
        self.running = False
        self.worker = None
        self.history = []
        self.last_signature = None
        self.last_ocr = ""
        self.interval = 2.0
        self._build()

    def _build(self):
        style = ttk.Style()
        try: style.theme_use("clam")
        except: pass
        style.configure("TButton", font=("Segoe UI", 10), padding=7)
        style.configure("TLabel", background="#111827", foreground="#f9fafb", font=("Segoe UI", 10))
        style.configure("Head.TLabel", font=("Segoe UI", 15, "bold"), foreground="#67e8f9")
        style.configure("Small.TLabel", foreground="#cbd5e1")
        top = tk.Frame(self.root, bg="#111827")
        top.pack(fill="x", padx=14, pady=(12, 4))
        ttk.Label(top, text="ROULETTE LIVE SCANNER", style="Head.TLabel").pack(anchor="w")
        ttk.Label(top, text="Local screen reader • Read-only • No betting automation",
                  style="Small.TLabel").pack(anchor="w", pady=(3, 8))

        controls = tk.Frame(self.root, bg="#111827")
        controls.pack(fill="x", padx=12, pady=4)
        ttk.Button(controls, text="1. Select Last 500 area", command=self.select_region).pack(side="left", padx=(0,5))
        self.start_btn = ttk.Button(controls, text="Start scanning", command=self.toggle)
        self.start_btn.pack(side="left", padx=5)
        ttk.Button(controls, text="Clear history", command=self.clear).pack(side="left", padx=5)

        self.status = tk.StringVar(value="Status: Select the Last 500 grid area.")
        ttk.Label(self.root, textvariable=self.status, wraplength=395).pack(anchor="w", padx=14, pady=7)

        stats = tk.Frame(self.root, bg="#1f2937", padx=10, pady=10)
        stats.pack(fill="x", padx=12, pady=5)
        self.count_label = tk.Label(stats, text="Numbers captured: 0 / 500", bg="#1f2937",
                                    fg="white", font=("Segoe UI", 11, "bold"))
        self.count_label.pack(anchor="w")
        self.summary = tk.Label(stats, text="Waiting for first scan…", bg="#1f2937",
                                fg="#d1d5db", justify="left", anchor="w", font=("Consolas", 10))
        self.summary.pack(fill="x", pady=(8,0))

        ttk.Label(self.root, text="OCR preview (check readings against the game):").pack(anchor="w", padx=14, pady=(8,3))
        self.preview = tk.Text(self.root, height=9, bg="#030712", fg="#a7f3d0",
                               insertbackground="white", wrap="word", font=("Consolas", 9))
        self.preview.pack(fill="both", expand=True, padx=12, pady=(0,8))
        self.preview.insert("1.0", "OCR text will appear here. The first scan may need a clearer/larger selected area.")
        self.preview.configure(state="disabled")

        bottom = tk.Frame(self.root, bg="#111827")
        bottom.pack(fill="x", padx=14, pady=(0,12))
        ttk.Label(bottom, text="Scan interval:").pack(side="left")
        self.interval_var = tk.StringVar(value="2")
        ttk.Combobox(bottom, textvariable=self.interval_var, values=["1","2","3","5"], width=4,
                     state="readonly").pack(side="left", padx=6)
        ttk.Label(bottom, text="seconds").pack(side="left")
        ttk.Button(bottom, text="Hide / show", command=self.minimize).pack(side="right")

    def minimize(self):
        if self.root.state() == "iconic":
            self.root.deiconify()
        else:
            self.root.iconify()

    def select_region(self):
        self.root.withdraw()
        self.root.after(350, lambda: RegionSelector(self.root, self.set_region))

    def set_region(self, region):
        self.region = region
        self.root.deiconify()
        self.status.set(f"Area selected: {region['width']}×{region['height']} pixels. Press Start scanning.")

    def toggle(self):
        if not self.region:
            messagebox.showinfo("Select area first", "Select the Last 500 number grid before starting.")
            return
        if not self.running:
            self.running = True
            self.start_btn.configure(text="Stop scanning")
            self.status.set("Status: Scanning selected screen area…")
            self.worker = threading.Thread(target=self.scan_loop, daemon=True)
            self.worker.start()
        else:
            self.running = False
            self.start_btn.configure(text="Start scanning")
            self.status.set("Status: Paused.")

    def scan_loop(self):
        while self.running:
            try:
                interval = float(self.interval_var.get())
            except:
                interval = 2.0
            try:
                with mss() as sct:
                    shot = sct.grab(self.region)
                    img = Image.frombytes("RGB", shot.size, shot.rgb)
                # Upscale and improve contrast for small roulette tiles.
                img = ImageOps.grayscale(img)
                img = ImageEnhance.Contrast(img).enhance(2.0)
                img = img.resize((img.width*2, img.height*2))
                img = img.filter(ImageFilter.SHARPEN)
                raw = pytesseract.image_to_string(
                    img, config="--psm 6 -c tessedit_char_whitelist=0123456789"
                )
                nums = [int(x) for x in re.findall(r"\d{1,2}", raw) if 0 <= int(x) <= 36]
                # Grid OCR is a candidate read only; do not silently add ambiguous readings.
                sig = tuple(nums[:500])
                if sig and sig != self.last_signature:
                    self.last_signature = sig
                    self.last_ocr = raw
                    self.root.after(0, self.update_ui, nums[:500], raw)
                self.root.after(0, lambda: self.status.set(
                    f"Status: Scanning every {interval:g}s • OCR candidates: {len(nums)} • "
                    f"{'Grid changed' if sig else 'No readable numbers'}"
                ))
            except Exception as e:
                self.root.after(0, lambda err=str(e): self.status.set(f"Scanner error: {err[:130]}"))
            time.sleep(max(1.0, interval))

    def update_ui(self, nums, raw):
        # This first prototype displays the grid OCR candidates for verification.
        # It intentionally does not infer spin order from a changing visual grid.
        self.history = nums[:500]
        self.count_label.config(text=f"Numbers read in current grid: {len(nums[:500])} (maximum 500)")
        self.summary.config(text=self.make_summary(nums))
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", raw[:3000] if raw.strip() else "No text recognized. Try selecting a larger/clearer grid area.")
        self.preview.configure(state="disabled")

    def make_summary(self, nums):
        if not nums:
            return "No valid numbers detected."
        c = Counter(nums)
        reds = {1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36}
        nonzero = [n for n in nums if n != 0]
        red = sum(n in reds for n in nonzero)
        black = len(nonzero)-red
        dozens = [sum(1 <= n <= 12 for n in nums), sum(13 <= n <= 24 for n in nums), sum(25 <= n <= 36 for n in nums)]
        cols = [sum(n != 0 and n % 3 == 1 for n in nums),
                sum(n != 0 and n % 3 == 2 for n in nums),
                sum(n != 0 and n % 3 == 0 for n in nums)]
        hot = ", ".join(f"{n}({v})" for n,v in c.most_common(6))
        pct = lambda x, d: f"{(100*x/d):.1f}%" if d else "—"
        return (f"Red / Black: {pct(red,len(nonzero))} / {pct(black,len(nonzero))}\n"
                f"Dozens: {dozens[0]} | {dozens[1]} | {dozens[2]}\n"
                f"Columns: {cols[0]} | {cols[1]} | {cols[2]}\n"
                f"Most frequent OCR candidates: {hot}\n"
                f"Note: verify OCR; grid layout/order is not yet validated.")

    def clear(self):
        self.history = []
        self.last_signature = None
        self.last_ocr = ""
        self.count_label.config(text="Numbers read in current grid: 0")
        self.summary.config(text="History cleared.")
        self.preview.configure(state="normal")
        self.preview.delete("1.0","end")
        self.preview.configure(state="disabled")

def main():
    root = tk.Tk()
    app = ScannerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
