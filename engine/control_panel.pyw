"""Visual settings window for the Ascll desktop aquarium."""
import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox, ttk

import aquarium_scene
import scenes

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")

SCENE_LABELS = {
    "shark": "海底生态（鲨鱼 / 鲸鱼 / 鱼群）",
    "ascll": "原版 Ascll 动画",
}
for name in scenes.SCENES:
    SCENE_LABELS.setdefault(
        name, scenes.SCENE_LABELS.get(name, name.replace("_", " ").title())
    )

THEME_LABELS = {
    "aquarium": "现实水族（9 色）",
    "claude": "Claude",
    "amber": "琥珀",
    "matrix": "矩阵",
    "ice": "冰蓝",
    "sakura": "樱色",
    "mono": "黑白",
}

DEFAULT_SPECIES = list(aquarium_scene.ALL_SPECIES)


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def build_settings(config, scene, theme, species, density, near, mid, far, activity):
    updated = dict(config)
    updated.update(
        {
            "scene": scene,
            "scene_light": scene,
            "mode": "dark",
            "theme": theme,
            "fish_species": list(species),
            "fish_density": round(float(density), 1),
            "fish_near": round(float(near), 1),
            "fish_mid": round(float(mid), 1),
            "fish_far": round(float(far), 1),
            "fish_activity": round(float(activity), 1),
        }
    )
    return updated


def save_config(config):
    directory = os.path.dirname(CONFIG_PATH)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=directory, prefix="config.", suffix=".tmp", delete=False
    )
    try:
        json.dump(config, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.close()
        os.replace(handle.name, CONFIG_PATH)
    finally:
        if not handle.closed:
            handle.close()
        if os.path.exists(handle.name):
            os.unlink(handle.name)


class ControlPanel:
    bg = "#03080c"
    panel = "#08141b"
    field = "#10232d"
    text = "#d9f4f2"
    muted = "#7fa4aa"
    accent = "#ff7fbd"

    def __init__(self, root):
        self.root = root
        self.config = load_config()
        root.title("Ascll 海底世界控制台")
        root.geometry("880x720")
        root.minsize(780, 650)
        root.configure(bg=self.bg)
        self._style()

        selected_scene = self.config.get("scene", "shark")
        if selected_scene not in SCENE_LABELS:
            selected_scene = "shark"
        selected_theme = self.config.get("theme", "aquarium")
        if selected_theme not in THEME_LABELS:
            selected_theme = "aquarium"

        self.scene_var = tk.StringVar(value=SCENE_LABELS[selected_scene])
        self.theme_var = tk.StringVar(value=THEME_LABELS[selected_theme])
        enabled = set(self.config.get("fish_species", DEFAULT_SPECIES))
        self.species_vars = {
            name: tk.BooleanVar(value=name in enabled)
            for name in aquarium_scene.ALL_SPECIES
        }
        self.vars = {
            "density": self._number_var("fish_density", 1.0),
            "near": self._number_var("fish_near", 1.0),
            "mid": self._number_var("fish_mid", 1.0),
            "far": self._number_var("fish_far", 1.0),
            "activity": self._number_var("fish_activity", 1.0),
        }

        self._build()

    def _number_var(self, key, default):
        try:
            return tk.DoubleVar(value=float(self.config.get(key, default)))
        except (TypeError, ValueError):
            return tk.DoubleVar(value=default)

    def _style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Panel.TFrame", background=self.panel)
        style.configure(
            "TCombobox",
            fieldbackground=self.field,
            background=self.field,
            foreground=self.text,
            arrowcolor=self.accent,
        )
        style.map("TCombobox", fieldbackground=[("readonly", self.field)])

    def _build(self):
        header = tk.Frame(self.root, bg=self.bg, padx=24, pady=18)
        header.pack(fill="x")
        tk.Label(
            header, text="ASCILL · BLACK WATER", bg=self.bg, fg=self.accent,
            font=("Consolas", 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header, text="选择场景、现实鱼种与远近层次；应用后约 1 秒热更新。",
            bg=self.bg, fg=self.muted, font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(4, 0))

        body = tk.Frame(self.root, bg=self.bg, padx=24)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=2)

        scene_panel = ttk.Frame(body, style="Panel.TFrame", padding=16)
        scene_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        scene_panel.columnconfigure(0, weight=1)
        tk.Label(
            scene_panel, text="场景与风格", bg=self.panel, fg=self.text,
            font=("Microsoft YaHei UI", 11, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))
        self._combo(scene_panel, "场景", self.scene_var, list(SCENE_LABELS.values()), 1)
        self._combo(scene_panel, "配色", self.theme_var, list(THEME_LABELS.values()), 3)
        tk.Label(
            scene_panel,
            text="黑色背景固定开启，避免影响桌面图标。\n"
                 "鱼体颜色按物种映射，9 色层级用于鳍、鳃、斑点与透明感。",
            bg=self.panel, fg=self.muted, justify="left",
            font=("Microsoft YaHei UI", 9),
        ).grid(row=5, column=0, sticky="w", pady=(16, 0))

        fish_panel = ttk.Frame(body, style="Panel.TFrame", padding=16)
        fish_panel.grid(row=0, column=1, sticky="nsew")
        tk.Label(
            fish_panel, text="鱼种图鉴", bg=self.panel, fg=self.text,
            font=("Microsoft YaHei UI", 11, "bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        for index, name in enumerate(aquarium_scene.ALL_SPECIES):
            check = tk.Checkbutton(
                fish_panel,
                text=aquarium_scene.SPECIES_LABELS[name],
                variable=self.species_vars[name],
                bg=self.panel,
                fg=self.text,
                activebackground=self.panel,
                activeforeground=self.accent,
                selectcolor=self.field,
                font=("Microsoft YaHei UI", 9),
            )
            check.grid(row=1 + index // 3, column=index % 3, sticky="w", padx=(0, 20), pady=4)

        controls = tk.Frame(self.root, bg=self.bg, padx=24, pady=14)
        controls.pack(fill="x")
        for column, (key, text) in enumerate(
            (
                ("density", "总鱼群密度"),
                ("near", "近景权重"),
                ("mid", "中景权重"),
                ("far", "远景权重"),
                ("activity", "游速"),
            )
        ):
            controls.columnconfigure(column, weight=1)
            frame = tk.Frame(controls, bg=self.bg, padx=5)
            frame.grid(row=0, column=column, sticky="ew")
            tk.Label(frame, text=text, bg=self.bg, fg=self.muted).pack(anchor="w")
            tk.Scale(
                frame, variable=self.vars[key], from_=0.2, to=2.0, resolution=0.1,
                orient="horizontal", bg=self.bg, fg=self.text,
                troughcolor=self.field, highlightthickness=0, sliderrelief="flat",
                activebackground=self.accent,
            ).pack(fill="x")

        footer = tk.Frame(self.root, bg=self.bg, padx=24)
        footer.pack(fill="x", pady=(0, 18))
        self.status = tk.Label(
            footer, text="", bg=self.bg, fg=self.muted,
            font=("Microsoft YaHei UI", 9),
        )
        self.status.pack(side="left")
        for text, command in (
            ("字符建模器", self.open_modeler),
            ("全部鱼种", self.select_all),
            ("清空鱼种", self.clear_all),
            ("恢复默认", self.restore_defaults),
            ("应用", self.apply),
        ):
            tk.Button(
                footer, text=text, command=command, relief="flat",
                bg=self.field if text != "应用" else self.accent,
                fg=self.text if text != "应用" else "#160810",
                activebackground=self.accent, padx=14, pady=7,
            ).pack(side="right", padx=(8, 0))

    def open_modeler(self):
        subprocess.Popen([sys.executable, os.path.join(HERE, "ascii_modeler.pyw")],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def _combo(self, parent, title, variable, values, row):
        tk.Label(
            parent, text=title, bg=self.panel, fg=self.muted,
            font=("Microsoft YaHei UI", 9),
        ).grid(row=row, column=0, sticky="w", pady=(5, 2))
        combo = ttk.Combobox(
            parent, textvariable=variable, values=values, state="readonly"
        )
        combo.grid(row=row + 1, column=0, sticky="ew", pady=(0, 9))

    def select_all(self):
        for variable in self.species_vars.values():
            variable.set(True)

    def clear_all(self):
        for variable in self.species_vars.values():
            variable.set(False)

    def restore_defaults(self):
        self.scene_var.set(SCENE_LABELS["shark"])
        self.theme_var.set(THEME_LABELS["aquarium"])
        self.select_all()
        for variable in self.vars.values():
            variable.set(1.0)
        self.status.configure(text="已恢复界面默认值；点击“应用”写入。", fg=self.muted)

    def apply(self):
        scene = next(
            key for key, label in SCENE_LABELS.items() if label == self.scene_var.get()
        )
        theme = next(
            key for key, label in THEME_LABELS.items() if label == self.theme_var.get()
        )
        species = [name for name, var in self.species_vars.items() if var.get()]
        updated = build_settings(
            self.config,
            scene,
            theme,
            species,
            self.vars["density"].get(),
            self.vars["near"].get(),
            self.vars["mid"].get(),
            self.vars["far"].get(),
            self.vars["activity"].get(),
        )
        try:
            save_config(updated)
        except OSError as error:
            messagebox.showerror("保存失败", str(error), parent=self.root)
            return
        self.config = updated
        self.status.configure(text="已应用，壁纸将在一秒内更新。", fg=self.accent)


def main():
    root = tk.Tk()
    ControlPanel(root)
    root.mainloop()


if __name__ == "__main__":
    main()
