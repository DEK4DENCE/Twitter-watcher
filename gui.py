# gui.py — Twitter watcher GUI (single EXE-like runner)
# - Tabs: Scan / Settings
# - Single or multiple usernames
# - Writes .env (WATCH_LIST, DISCORD_WEBHOOK_URL, POLL_INTERVAL)
# - Starts scraper in a hidden subprocess and streams logs into the UI
# - Buttons: Run / Stop

import os, sys, subprocess, threading, queue, time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

APP_DIR = Path(__file__).resolve().parent
ENV_PATH = APP_DIR / ".env"
DB_PATH_DEFAULT = "./xwatcher.db"

# -------------------- .env helpers --------------------
def read_env() -> dict:
    data = {}
    if not ENV_PATH.exists():
        return data
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data

def write_env(kv: dict):
    # preserve existing lines, update keys, append new ones
    existing = read_env()
    existing.update({k: v for k, v in kv.items() if v is not None})
    lines = []
    for k in ["DISCORD_WEBHOOK_URL", "WATCH_LIST", "POLL_INTERVAL", "DB_PATH", "FLASK_HOST", "FLASK_PORT"]:
        if k in existing:
            lines.append(f"{k}={existing[k]}")
    # include any other keys too
    for k, v in existing.items():
        if k not in {ln.split("=")[0] for ln in lines}:
            lines.append(f"{k}={v}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

# -------------------- subprocess management --------------------
class ScraperProc:
    def __init__(self):
        self.proc = None
        self.reader_thread = None
        self.q = queue.Queue()

    def start(self):
        if self.proc and self.proc.poll() is None:
            return  # already running

        # prefer pythonw.exe to avoid console; fall back to python.exe
        py = sys.executable
        if py.lower().endswith("python.exe"):
            pyw = py[:-10] + "pythonw.exe"
            if Path(pyw).exists():
                py = pyw

        kwargs = dict(
            args=[py, str(APP_DIR / "main.py")],
            cwd=str(APP_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        # Windows: hide console window
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        self.proc = subprocess.Popen(**kwargs)

        def _reader():
            for line in self.proc.stdout:
                self.q.put(line.rstrip("\n"))
            self.q.put("[watcher] process ended")

        self.reader_thread = threading.Thread(target=_reader, daemon=True)
        self.reader_thread.start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                # give it a moment, then force
                for _ in range(30):
                    if self.proc.poll() is not None:
                        break
                    time.sleep(0.1)
                if self.proc.poll() is None:
                    self.proc.kill()
            except Exception:
                pass

    def read_lines(self):
        lines = []
        while True:
            try:
                lines.append(self.q.get_nowait())
            except queue.Empty:
                break
        return lines

SCRAPER = ScraperProc()

# -------------------- UI --------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Twitter watcher")
        self.geometry("760x520")
        self.minsize(680, 480)

        self.env = read_env()

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        self.page_scan = ttk.Frame(nb)
        self.page_settings = ttk.Frame(nb)
        nb.add(self.page_scan, text="Scan")
        nb.add(self.page_settings, text="Settings")

        self._build_scan()
        self._build_settings()
        self.after(250, self._tick_logs)

    # --- Scan tab
    def _build_scan(self):
        wrap = ttk.Frame(self.page_scan, padding=8)
        wrap.pack(fill="both", expand=True)

        mode_lbl = ttk.Label(wrap, text="Mode:")
        mode_lbl.grid(row=0, column=0, sticky="w")

        self.mode = tk.StringVar(value="single")
        r1 = ttk.Radiobutton(wrap, text="Single user", variable=self.mode, value="single", command=self._toggle_mode)
        r2 = ttk.Radiobutton(wrap, text="Multiple users", variable=self.mode, value="multi", command=self._toggle_mode)
        r1.grid(row=0, column=1, sticky="w", padx=(8,0))
        r2.grid(row=0, column=2, sticky="w", padx=(8,0))

        ttk.Label(wrap, text="User (without @):").grid(row=1, column=0, sticky="w", pady=(10,0))
        self.single_entry = ttk.Entry(wrap, width=50)
        self.single_entry.grid(row=1, column=1, columnspan=2, sticky="we", pady=(10,0))
        self.single_entry.insert(0, (self.env.get("WATCH_LIST","").split(",")[0] if self.env.get("WATCH_LIST") else ""))

        ttk.Label(wrap, text="Users (comma-separated):").grid(row=2, column=0, sticky="w", pady=(10,0))
        self.multi_entry = ttk.Entry(wrap, width=50)
        self.multi_entry.grid(row=2, column=1, columnspan=2, sticky="we", pady=(10,0))
        self.multi_entry.insert(0, self.env.get("WATCH_LIST",""))

        self._toggle_mode()

        btns = ttk.Frame(wrap)
        btns.grid(row=3, column=0, columnspan=3, pady=10, sticky="w")
        self.run_btn = ttk.Button(btns, text="Run the scan", command=self.on_run)
        self.stop_btn = ttk.Button(btns, text="Stop", command=self.on_stop)
        self.run_btn.grid(row=0, column=0, padx=(0,8))
        self.stop_btn.grid(row=0, column=1)

        # log box
        self.log = tk.Text(wrap, height=16, wrap="word")
        self.log.grid(row=4, column=0, columnspan=3, sticky="nsew", pady=(8,0))
        yscroll = ttk.Scrollbar(wrap, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=yscroll.set)
        yscroll.grid(row=4, column=3, sticky="ns", pady=(8,0))

        wrap.columnconfigure(1, weight=1)
        wrap.rowconfigure(4, weight=1)

    def _toggle_mode(self):
        if self.mode.get() == "single":
            self.single_entry.configure(state="normal")
            self.multi_entry.configure(state="disabled")
        else:
            self.single_entry.configure(state="disabled")
            self.multi_entry.configure(state="normal")

    def on_run(self):
        # build WATCH_LIST
        if self.mode.get() == "single":
            wl = self.single_entry.get().strip().lstrip("@")
        else:
            wl = ",".join([p.strip().lstrip("@") for p in self.multi_entry.get().split(",") if p.strip()])
        if not wl:
            messagebox.showwarning("Missing usernames", "Please enter at least one X/Twitter username.")
            return

        # ensure webhook
        wh = self.webhook_var.get().strip()
        if not wh.startswith("http"):
            messagebox.showwarning("Missing webhook", "Please set a valid Discord webhook in Settings.")
            return

        poll = self.poll_var.get().strip() or "45"
        if not poll.isdigit():
            messagebox.showwarning("Invalid interval", "Polling interval must be a number of seconds.")
            return

        # write .env and start
        write_env({
            "DISCORD_WEBHOOK_URL": wh,
            "WATCH_LIST": wl,
            "POLL_INTERVAL": poll,
            "DB_PATH": self.db_var.get().strip() or DB_PATH_DEFAULT,
        })
        self._append_log(f"[ui] Saved .env: WATCH_LIST={wl}, POLL_INTERVAL={poll}")
        try:
            SCRAPER.start()
            self._append_log("[ui] Watcher started.")
        except Exception as e:
            messagebox.showerror("Start failed", str(e))

    def on_stop(self):
        SCRAPER.stop()
        self._append_log("[ui] Watcher stopped.")

    def _append_log(self, line: str):
        self.log.insert("end", line + "\n")
        self.log.see("end")

    def _tick_logs(self):
        for line in SCRAPER.read_lines():
            self._append_log(line)
        self.after(300, self._tick_logs)

    # --- Settings tab
    def _build_settings(self):
        wrap = ttk.Frame(self.page_settings, padding=8)
        wrap.pack(fill="both", expand=True)

        ttk.Label(wrap, text="Discord webhook URL:").grid(row=0, column=0, sticky="w", pady=(0,6))
        self.webhook_var = tk.StringVar(value=self.env.get("DISCORD_WEBHOOK_URL",""))
        ttk.Entry(wrap, width=64, textvariable=self.webhook_var).grid(row=0, column=1, sticky="we", pady=(0,6))

        ttk.Label(wrap, text="Polling interval (seconds):").grid(row=1, column=0, sticky="w", pady=(0,6))
        self.poll_var = tk.StringVar(value=self.env.get("POLL_INTERVAL", "45"))
        ttk.Entry(wrap, width=10, textvariable=self.poll_var).grid(row=1, column=1, sticky="w", pady=(0,6))

        ttk.Label(wrap, text="DB path:").grid(row=2, column=0, sticky="w", pady=(0,6))
        self.db_var = tk.StringVar(value=self.env.get("DB_PATH", DB_PATH_DEFAULT))
        ttk.Entry(wrap, width=64, textvariable=self.db_var).grid(row=2, column=1, sticky="we", pady=(0,6))

        def save_only():
            write_env({
                "DISCORD_WEBHOOK_URL": self.webhook_var.get().strip(),
                "POLL_INTERVAL": self.poll_var.get().strip() or "45",
                "DB_PATH": self.db_var.get().strip() or DB_PATH_DEFAULT,
            })
            messagebox.showinfo("Saved", ".env updated.")

        ttk.Button(wrap, text="Save settings", command=save_only).grid(row=3, column=0, columnspan=2, pady=10, sticky="w")
        wrap.columnconfigure(1, weight=1)

if __name__ == "__main__":
    App().mainloop()
