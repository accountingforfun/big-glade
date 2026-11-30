"""Big Glade window: pick options, Apply / Restore. No console needed."""
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from . import core, gamepath


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        root.title("Big Glade %s - a bigger world for Tiny Glade" % core.MOD_VERSION)
        root.minsize(560, 520)
        pad = {"padx": 10, "pady": 4}

        # game folder
        f = ttk.LabelFrame(root, text="Tiny Glade folder")
        f.pack(fill="x", **pad)
        self.path = tk.StringVar(value=gamepath.find_game() or "")
        ttk.Entry(f, textvariable=self.path).pack(side="left", fill="x", expand=True, padx=6, pady=6)
        ttk.Button(f, text="Browse...", command=self.browse).pack(side="left", padx=6)
        self.status = ttk.Label(root, text="", wraplength=520)
        self.status.pack(fill="x", **pad)

        # options
        o = ttk.LabelFrame(root, text="Options")
        o.pack(fill="x", **pad)
        self.scale = tk.DoubleVar(value=3.0)
        self.height = tk.DoubleVar(value=48.0)
        self.grass = tk.BooleanVar(value=True)
        self.plants = tk.BooleanVar(value=True)
        self.camera = tk.BooleanVar(value=True)

        row = ttk.Frame(o); row.pack(fill="x", padx=6, pady=4)
        ttk.Label(row, text="World size", width=16).pack(side="left")
        ttk.Scale(row, from_=core.MIN_SCALE, to=core.MAX_SCALE, variable=self.scale,
                  command=lambda _: self.snap(self.scale, 0.25)).pack(side="left", fill="x", expand=True)
        self.scale_lbl = ttk.Label(row, width=22); self.scale_lbl.pack(side="left")

        row = ttk.Frame(o); row.pack(fill="x", padx=6, pady=4)
        ttk.Label(row, text="Max terrain height", width=16).pack(side="left")
        ttk.Scale(row, from_=core.MIN_HEIGHT, to=core.MAX_HEIGHT, variable=self.height,
                  command=lambda _: self.snap(self.height, 12)).pack(side="left", fill="x", expand=True)
        self.height_lbl = ttk.Label(row, width=22); self.height_lbl.pack(side="left")

        ttk.Checkbutton(o, text="Keep grass as dense as normal (recommended)",
                        variable=self.grass).pack(anchor="w", padx=6)
        ttk.Checkbutton(o, text="Keep painted flowers and bushes as dense as normal (recommended)",
                        variable=self.plants).pack(anchor="w", padx=6)
        ttk.Checkbutton(o, text="Free camera (no pull toward the centre, no zoom limit)",
                        variable=self.camera).pack(anchor="w", padx=6, pady=(0, 6))
        self.note = ttk.Label(o, text="", foreground="#a05000", wraplength=520)
        self.note.pack(fill="x", padx=6, pady=(0, 6))

        # buttons
        b = ttk.Frame(root); b.pack(fill="x", **pad)
        self.apply_btn = ttk.Button(b, text="Apply", command=self.apply)
        self.apply_btn.pack(side="left")
        self.restore_btn = ttk.Button(b, text="Restore original game", command=self.restore)
        self.restore_btn.pack(side="left", padx=8)
        self.prog = ttk.Progressbar(b, mode="indeterminate", length=140)
        self.prog.pack(side="right")

        # log
        self.log = tk.Text(root, height=10, state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True, **pad)

        self.path.trace_add("write", lambda *_: self.refresh())
        self.refresh()
        self.update_labels()
        root.after(100, self.pump)

    # ------------------------------------------------------------------ helpers
    def snap(self, var, step):
        var.set(round(var.get() / step) * step)
        self.update_labels()

    def update_labels(self):
        s, h = self.scale.get(), self.height.get()
        self.scale_lbl.config(text="%d x %d m  (%gx)" % (core.W * s, core.W * s, s))
        self.height_lbl.config(text="%d m%s" % (h, "  (normal)" if h == 24 else ""))
        notes = []
        if s > 3:
            notes.append("Above 3x the scenery files get very large (slow loading, ~2 GB extra disk).")
        if s >= 2 and not self.grass.get():
            notes.append("Without dense grass, bare ground shows between grass clumps.")
        self.note.config(text=" ".join(notes))

    def write(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def browse(self):
        d = filedialog.askdirectory(title="Select the Tiny Glade folder (contains tiny-glade.exe)")
        if d:
            self.path.set(os.path.normpath(d))

    def refresh(self):
        p = self.path.get().strip()
        try:
            kind, msg = core.status(p)
        except OSError as e:
            kind, msg = "missing", str(e)
        color = {"stock": "#206020", "modded": "#204080", "unsupported": "#b00000",
                 "missing": "#b00000"}[kind]
        self.status.config(text=msg, foreground=color)
        if kind == "modded":
            st = core.load_state(core.Game(p)) or {}
            o = st.get("options", {})
            self.scale.set(o.get("scale", 3.0)); self.height.set(o.get("max_height", 48.0))
            self.grass.set(o.get("dense_grass", True)); self.plants.set(o.get("dense_plants", True))
            self.camera.set(o.get("free_camera", True))
            self.update_labels()
        ok = kind in ("stock", "modded") and not self.busy
        self.apply_btn.config(state="normal" if ok else "disabled")
        self.restore_btn.config(state="normal" if kind == "modded" and not self.busy else "disabled")

    # ------------------------------------------------------------------ actions
    def run(self, fn):
        self.busy = True
        self.apply_btn.config(state="disabled"); self.restore_btn.config(state="disabled")
        self.prog.start(12)

        def work():
            try:
                fn(lambda m: self.q.put(("log", m)))
            except core.ModError as e:
                self.q.put(("log", "Stopped: %s" % e))
            except Exception as e:                      # noqa: BLE001
                self.q.put(("log", "Error: %r\nNothing should be half-done; you can "
                                   "Restore, or use Steam's 'Verify integrity'." % e))
            self.q.put(("done", None))
        threading.Thread(target=work, daemon=True).start()

    def apply(self):
        o = core.Options(scale=self.scale.get(), max_height=self.height.get(),
                         dense_grass=self.grass.get(), dense_plants=self.plants.get(),
                         free_camera=self.camera.get())
        p = self.path.get().strip()
        self.run(lambda log: core.apply(p, o, log))

    def restore(self):
        p = self.path.get().strip()
        self.run(lambda log: core.restore(p, log))

    def pump(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.write(val)
                else:
                    self.busy = False
                    self.prog.stop()
                    self.refresh()
        except queue.Empty:
            pass
        self.root.after(100, self.pump)


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
