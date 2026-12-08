"""Live roster editor for Sunfall Vale monsters."""

from __future__ import annotations

import argparse
import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import semantic_plan
import merlin_boss
import shinjuku_duel
import mesh_sculptor
import skill_composition
import world_runtime

merlin_boss.register_merlin()
shinjuku_duel.register_shinjuku_bosses()
_BOSSES_DIR = Path(__file__).resolve().parent / "data" / "bosses"
_DISCOVERED_MESHES = mesh_sculptor.discover_mesh_bosses(_BOSSES_DIR)

FACTION_LABELS = {
    "默认敌对": "hostile",
    "蓝方 (team_a)": "team_a",
    "红方 (team_b)": "team_b",
    "自由混战 (rogue)": "rogue",
    "友军 (ally)": "ally",
}

PRESET_LABELS = {
    "雾卫": "warden",
    "雾伥": "thrall",
    "日陨巨像": "colossus",
    "魔虚罗": "mahoraga",
    "宿傩幻影": "sukuna_vessel",
    "镜界棱镜": "mirror_phantom",
    "星骸炽天使": "abyss_seraph",
    "大魔法师梅林": merlin_boss.MERLIN_PRESET,
    "五条悟": shinjuku_duel.GOJO_PRESET,
    "两面宿傩": shinjuku_duel.SUKUNA_PRESET,
    "嵌合兽·颚吐": shinjuku_duel.AGITO_PRESET,
    **{spec.display_name: preset for preset, spec in _DISCOVERED_MESHES.items()},
}


class MonsterConsole:
    bg = "#03080c"
    panel = "#08151a"
    field = "#10262d"
    text = "#dcebdc"
    muted = "#809b93"
    accent = "#f0bd66"
    danger = "#e67b63"
    cyan = "#75e8ff"
    violet = "#b58cff"
    mint = "#85e7c5"

    def __init__(self, root, runtime_dir):
        self.root = root
        self.runtime_dir = Path(runtime_dir)
        self.roster_path = self.runtime_dir / "world-roster.json"
        self.runtime_path = self.runtime_dir / "world-runtime.json"
        self.loadout_path = self.runtime_dir / "skill-loadout.json"
        self.document = world_runtime.load_roster(self.roster_path, [])
        self.loadout = world_runtime.load_loadout(self.loadout_path)
        self.advanced_plan = None
        self.advanced_asset = None
        self.advanced_mesh_path = None
        root.title("日光谷 · 游戏控制台")
        root.geometry("1040x700")
        root.minsize(900, 620)
        root.configure(bg=self.bg)
        self._style()
        self._build()
        self.refresh_tree()
        self.root.after(500, self._poll_runtime)

    def _style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Panel.TFrame",
            background=self.panel,
        )
        style.configure(
            "TNotebook",
            background=self.bg,
            borderwidth=0,
        )
        style.configure(
            "TNotebook.Tab",
            background=self.field,
            foreground=self.text,
            padding=(18, 8),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", self.accent)],
            foreground=[("selected", "#1a1208")],
        )
        style.configure(
            "Treeview",
            background=self.field,
            fieldbackground=self.field,
            foreground=self.text,
            rowheight=25,
        )
        style.configure(
            "Treeview.Heading",
            background=self.panel,
            foreground=self.accent,
        )
        style.configure(
            "TCombobox",
            fieldbackground=self.field,
            foreground=self.text,
        )
        style.configure(
            "TSpinbox",
            fieldbackground=self.field,
            foreground=self.text,
        )

    def _build(self):
        header = tk.Frame(self.root, bg=self.bg, padx=24, pady=16)
        header.pack(fill="x")
        tk.Label(
            header,
            text="SUNFALL VALE · CONTROL",
            bg=self.bg,
            fg=self.accent,
            font=("Consolas", 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text=(
                "world-roster/1 只增删角色；玩家位置、永久切面和已击败 Boss "
                "不会因热加载重置。"
            ),
            bg=self.bg,
            fg=self.muted,
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(4, 0))

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=24)
        self.basic_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=16)
        self.skills_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=16)
        self.advanced_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=16)
        notebook.add(self.basic_tab, text="基础预设")
        notebook.add(self.skills_tab, text="技能装配")
        notebook.add(self.advanced_tab, text="语义模型")
        self._build_basic()
        self._build_skills()
        self._build_advanced()

        footer = tk.Frame(self.root, bg=self.bg, padx=24, pady=14)
        footer.pack(fill="x")
        self.status = tk.Label(
            footer,
            text=str(self.roster_path),
            bg=self.bg,
            fg=self.muted,
            font=("Consolas", 8),
        )
        self.status.pack(side="left")
        tk.Button(
            footer,
            text="从准星重战巨像",
            command=self.rechallenge,
            relief="flat",
            bg=self.accent,
            fg="#1a1208",
            padx=14,
            pady=7,
        ).pack(side="right", padx=(8, 0))

    def _build_basic(self):
        form = tk.Frame(self.basic_tab, bg=self.panel)
        form.pack(fill="x")
        self.preset_var = tk.StringVar(value="雾卫")
        self.count_var = tk.IntVar(value=1)
        self.hp_var = tk.DoubleVar(value=180.0)
        self.speed_var = tk.DoubleVar(value=1.0)
        self.size_var = tk.DoubleVar(value=1.0)
        self.faction_var = tk.StringVar(value="默认敌对")
        self.spawn_mode = tk.StringVar(value="crosshair")
        self.x_var = tk.DoubleVar(value=55.0)
        self.z_var = tk.DoubleVar(value=-35.0)
        self.target_var = tk.StringVar(value="准星：等待游戏运行时数据")

        fields = (
            ("预设", "combo"),
            ("数量", "count"),
            ("HP", "hp"),
            ("速度", "speed"),
            ("体型", "size"),
            ("阵营", "faction"),
        )
        for column, (label, name) in enumerate(fields):
            cell = tk.Frame(form, bg=self.panel)
            cell.grid(
                row=0,
                column=column,
                sticky="ew",
                padx=(0, 10),
            )
            form.columnconfigure(column, weight=1)
            tk.Label(
                cell,
                text=label,
                bg=self.panel,
                fg=self.muted,
                font=("Microsoft YaHei UI", 9),
            ).pack(anchor="w", pady=(0, 3))
            if name == "combo":
                widget = ttk.Combobox(
                    cell,
                    textvariable=self.preset_var,
                    values=list(PRESET_LABELS),
                    state="readonly",
                )
            elif name == "faction":
                widget = ttk.Combobox(
                    cell,
                    textvariable=self.faction_var,
                    values=list(FACTION_LABELS),
                    state="readonly",
                )
            elif name == "count":
                widget = ttk.Spinbox(
                    cell,
                    from_=1,
                    to=12,
                    textvariable=self.count_var,
                )
            else:
                widget = ttk.Spinbox(
                    cell,
                    from_=0.1,
                    to=750.0,
                    increment=5.0,
                    textvariable={
                        "hp": self.hp_var,
                        "speed": self.speed_var,
                        "size": self.size_var,
                    }[name],
                )
            widget.pack(fill="x")

        placement = tk.LabelFrame(
            self.basic_tab,
            text="生成位置",
            bg=self.panel,
            fg=self.text,
            bd=1,
            relief="flat",
            padx=12,
            pady=10,
        )
        placement.pack(fill="x", pady=(14, 10))
        tk.Radiobutton(
            placement,
            text="在准星落点生成",
            variable=self.spawn_mode,
            value="crosshair",
            bg=self.panel,
            fg=self.text,
            selectcolor=self.field,
            activebackground=self.panel,
        ).grid(row=0, column=0, columnspan=4, sticky="w")
        tk.Label(
            placement,
            textvariable=self.target_var,
            bg=self.panel,
            fg=self.muted,
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(3, 8))
        tk.Radiobutton(
            placement,
            text="指定坐标",
            variable=self.spawn_mode,
            value="coordinates",
            bg=self.panel,
            fg=self.text,
            selectcolor=self.field,
            activebackground=self.panel,
        ).grid(row=2, column=0, sticky="w")
        tk.Label(placement, text="X", bg=self.panel, fg=self.muted).grid(
            row=2,
            column=1,
            sticky="e",
        )
        ttk.Spinbox(
            placement,
            from_=-99,
            to=99,
            increment=1,
            textvariable=self.x_var,
            width=9,
        ).grid(row=2, column=2, padx=(4, 14))
        tk.Label(placement, text="Z", bg=self.panel, fg=self.muted).grid(
            row=2,
            column=3,
            sticky="e",
        )
        ttk.Spinbox(
            placement,
            from_=-99,
            to=99,
            increment=1,
            textvariable=self.z_var,
            width=9,
        ).grid(row=2, column=4, padx=(4, 0))

        actions = tk.Frame(self.basic_tab, bg=self.panel)
        actions.pack(fill="x", pady=(0, 10))
        for text, command, color in (
            ("生成", self.spawn_basic, self.accent),
            ("更新选中", self.update_selected, self.field),
            ("移除选中", self.remove_selected, self.danger),
        ):
            tk.Button(
                actions,
                text=text,
                command=command,
                relief="flat",
                bg=color,
                fg="#1a1208" if color == self.accent else self.text,
                padx=16,
                pady=7,
            ).pack(side="left", padx=(0, 8))

        self.tree = ttk.Treeview(
            self.basic_tab,
            columns=("id", "preset", "position", "hp", "speed", "size"),
            show="headings",
            height=12,
        )
        for column, heading, width in (
            ("id", "ID", 260),
            ("preset", "类型", 90),
            ("position", "坐标", 130),
            ("hp", "HP", 80),
            ("speed", "速度", 70),
            ("size", "体型", 70),
        ):
            self.tree.heading(column, text=heading)
            self.tree.column(column, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True)

    def _build_skills(self):
        tk.Label(
            self.skills_tab,
            text=(
                "每个技能槽可装 1–2 个核心。组合按能力语义合并，不依赖选择顺序；"
                "当前角色与场景最终都由向量控制层执行。"
            ),
            bg=self.panel,
            fg=self.muted,
            justify="left",
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(0, 14))

        options = ["无", *skill_composition.COMPONENT_LABELS.values()]
        label_to_id = {
            label: identifier
            for identifier, label in skill_composition.COMPONENT_LABELS.items()
        }
        self.skill_label_to_id = label_to_id
        self.skill_vars = {}
        self.skill_cards = {}
        self.skill_titles = {}
        self.skill_sigils = {}
        self.skill_channels = {}
        slots = tk.Frame(self.skills_tab, bg=self.panel)
        slots.pack(fill="x")
        slot_defs = (
            ("left", "左键 LMB"),
            ("right", "右键 RMB"),
            ("1", "按键 1"),
            ("2", "按键 2"),
            ("3", "按键 3"),
            ("4", "按键 4"),
            ("5", "按键 5"),
        )
        for index, (slot, title) in enumerate(slot_defs):
            grid_row = index // 4
            column = index % 4
            names = self.loadout.get(slot, [])
            accent = (
                skill_composition.COMPONENT_ACCENTS[names[0]]
                if names
                else self.muted
            )
            frame = tk.Frame(
                slots,
                bg=self.panel,
                highlightbackground=accent,
                highlightcolor=accent,
                highlightthickness=1,
                padx=14,
                pady=12,
            )
            frame.grid(
                row=grid_row,
                column=column,
                sticky="nsew",
                padx=(0, 8),
                pady=(0, 8),
            )
            slots.columnconfigure(column, weight=1)
            header = tk.Frame(frame, bg=self.panel)
            header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
            sigil = tk.Label(
                header,
                text="+",
                bg=self.panel,
                fg=accent,
                width=4,
                font=("Consolas", 20, "bold"),
            )
            sigil.pack(side="left")
            heading = tk.Label(
                header,
                text=f"{title} · PRIMARY",
                bg=self.panel,
                fg=self.text,
                anchor="w",
                font=("Consolas", 11, "bold"),
            )
            heading.pack(side="left", fill="x", expand=True)
            channel_label = tk.Label(
                frame,
                text="VECTOR CORE",
                bg=self.panel,
                fg=self.muted,
                anchor="w",
                font=("Consolas", 8),
            )
            channel_label.grid(
                row=1,
                column=0,
                columnspan=2,
                sticky="ew",
                pady=(0, 6),
            )
            for row, role in enumerate(("核心1", "核心2", "核心3", "核心4", "核心5")):
                tk.Label(
                    frame,
                    text=role,
                    bg=self.panel,
                    fg=self.muted,
                ).grid(row=row + 2, column=0, sticky="w", pady=5)
                selected = (
                    skill_composition.COMPONENT_LABELS[names[row]]
                    if row < len(names)
                    else "无"
                )
                variable = tk.StringVar(value=selected)
                variable.trace_add("write", lambda *_args: self.refresh_skill_preview())
                combo = ttk.Combobox(
                    frame,
                    textvariable=variable,
                    values=options,
                    state="readonly",
                    width=22,
                )
                combo.grid(
                    row=row + 2,
                    column=1,
                    sticky="ew",
                    padx=(10, 0),
                    pady=5,
                )
                self.skill_vars[(slot, row)] = variable
            frame.columnconfigure(1, weight=1)
            self.skill_cards[slot] = frame
            self.skill_titles[slot] = heading
            self.skill_sigils[slot] = sigil
            self.skill_channels[slot] = channel_label

        self.skill_preview = tk.Text(
            self.skills_tab,
            height=13,
            bg=self.field,
            fg=self.text,
            relief="flat",
            padx=14,
            pady=12,
            wrap="word",
            insertbackground=self.accent,
            font=("Microsoft YaHei UI", 9),
        )
        self.skill_preview.pack(fill="both", expand=True, pady=14)
        controls = tk.Frame(self.skills_tab, bg=self.panel)
        controls.pack(fill="x")
        tk.Button(
            controls,
            text="装配并热更新",
            command=self.apply_loadout,
            relief="flat",
            bg=self.accent,
            fg="#1a1208",
            padx=18,
            pady=8,
        ).pack(side="right")
        self.refresh_skill_preview()

    def _slot_components(self, slot):
        result = []
        for row in range(skill_composition.MAX_SLOT_COMPONENTS):
            label = self.skill_vars[(slot, row)].get()
            if label == "无":
                continue
            component = self.skill_label_to_id[label]
            if component in result:
                raise ValueError(f"{slot} 槽不能重复装配同一核心")
            result.append(component)
        if not result:
            raise ValueError(f"{slot} 槽至少需要一个核心")
        return result

    def refresh_skill_preview(self):
        if not hasattr(self, "skill_titles"):
            return
        self.skill_preview.configure(state="normal")
        self.skill_preview.delete("1.0", "end")
        for slot, title in (
            ("left", "左键"),
            ("right", "右键"),
            ("1", "按键1"),
            ("2", "按键2"),
            ("3", "按键3"),
            ("4", "按键4"),
            ("5", "按键5"),
        ):
            try:
                composite = skill_composition.compose_skills(
                    self._slot_components(slot)
                )
            except ValueError as error:
                self.skill_cards[slot].configure(highlightbackground=self.danger)
                self.skill_titles[slot].configure(
                    text=f"{title} · INVALID",
                    fg=self.danger,
                )
                self.skill_sigils[slot].configure(text="!!", fg=self.danger)
                self.skill_channels[slot].configure(
                    text=str(error),
                    fg=self.danger,
                )
                self.skill_preview.insert(
                    "end",
                    f"{title} // INVALID\n{error}\n\n",
                    "invalid",
                )
                continue
            sigil, color = skill_composition.composite_visual(composite)
            self.skill_cards[slot].configure(highlightbackground=color)
            self.skill_titles[slot].configure(
                text=f"{title} · {composite.label}",
                fg=color,
            )
            self.skill_sigils[slot].configure(text=sigil, fg=color)
            modes = ", ".join(
                control.mode.upper()
                for control in composite.vector_controls
                if control is not None
            )
            self.skill_channels[slot].configure(
                text=f"VECTOR  {modes}",
                fg=self.muted,
            )
            tag = f"{slot}-title"
            self.skill_preview.tag_configure(
                tag,
                foreground=color,
                font=("Consolas", 11, "bold"),
            )
            self.skill_preview.insert(
                "end",
                f"{title}  //  {composite.label}\n",
                tag,
            )
            self.skill_preview.insert(
                "end",
                f"  时序  {composite.timing.upper()}"
                f"{f' / {composite.delay_seconds:g}s' if composite.delay_seconds else ''}\n"
                f"  动作  {' + '.join(composite.actions)}\n"
                f"  通道  {', '.join(composite.channels)}\n"
                f"  向量  {modes}\n\n",
                "body",
            )
        self.skill_preview.tag_configure("invalid", foreground=self.danger)
        self.skill_preview.tag_configure("body", foreground=self.text)
        self.skill_preview.configure(state="disabled")

    def apply_loadout(self):
        document = {
            "format": world_runtime.LOADOUT_FORMAT,
            "revision": int(self.loadout.get("revision", 0)) + 1,
        }
        try:
            for slot in world_runtime.LOADOUT_SLOTS:
                comps = self._slot_components(slot)
                skill_composition.compose_skills(comps)
                document[slot] = comps
        except ValueError as error:
            messagebox.showerror("技能装配无效", str(error), parent=self.root)
            return
        world_runtime.validate_loadout(document)
        world_runtime.atomic_write_json(self.loadout_path, document)
        self.loadout = document
        self.status.configure(
            text="技能已装配；游戏将在 0.5 秒内同步左右键及 1-5 号槽位。",
            fg=self.accent,
        )

    def _build_advanced(self):
        note = (
            "选择 semantic-model-plan/1 JSON。编译在本地完成；无效模型会拒绝，"
            "不会调用联网生成。"
        )
        tk.Label(
            self.advanced_tab,
            text=note,
            bg=self.panel,
            fg=self.muted,
            justify="left",
        ).pack(anchor="w", pady=(0, 12))
        path_row = tk.Frame(self.advanced_tab, bg=self.panel)
        path_row.pack(fill="x")
        self.plan_path_var = tk.StringVar(value="尚未选择")
        tk.Entry(
            path_row,
            textvariable=self.plan_path_var,
            state="readonly",
            bg=self.field,
            fg=self.text,
        ).pack(side="left", fill="x", expand=True)
        tk.Button(
            path_row,
            text="选择模型",
            command=self.choose_plan,
            relief="flat",
            bg=self.accent,
            fg="#1a1208",
            padx=14,
        ).pack(side="left", padx=(8, 0))

        self.plan_summary = tk.Text(
            self.advanced_tab,
            height=14,
            bg=self.field,
            fg=self.text,
            relief="flat",
            padx=12,
            pady=10,
            wrap="word",
        )
        self.plan_summary.pack(fill="both", expand=True, pady=12)
        self.plan_summary.insert(
            "1.0",
            "本地编译器会在这里显示身份、骨骼、部件和字符量。",
        )
        self.plan_summary.configure(state="disabled")

        advanced_form = tk.Frame(self.advanced_tab, bg=self.panel)
        advanced_form.pack(fill="x")
        self.custom_hp = tk.DoubleVar(value=100.0)
        self.custom_speed = tk.DoubleVar(value=1.0)
        self.custom_size = tk.DoubleVar(value=1.0)
        for column, (label, variable) in enumerate((
            ("HP", self.custom_hp),
            ("速度", self.custom_speed),
            ("体型", self.custom_size),
        )):
            advanced_form.columnconfigure(column, weight=1)
            tk.Label(
                advanced_form,
                text=label,
                bg=self.panel,
                fg=self.muted,
            ).grid(row=0, column=column, sticky="w")
            ttk.Spinbox(
                advanced_form,
                from_=0.1,
                to=1000,
                increment=5,
                textvariable=variable,
            ).grid(row=1, column=column, sticky="ew", padx=(0, 10))
        tk.Button(
            advanced_form,
            text="编译并加入准星",
            command=self.spawn_custom,
            relief="flat",
            bg=self.accent,
            fg="#1a1208",
            padx=16,
            pady=7,
        ).grid(row=1, column=3, padx=(10, 0))

    def _poll_runtime(self):
        runtime = world_runtime.load_runtime(self.runtime_path)
        if runtime is None:
            self.target_var.set("准星：游戏未运行或无落点")
        else:
            x, z = runtime["crosshair"]
            self.target_var.set(f"准星：X {x:.1f}  Z {z:.1f}")
        self.root.after(500, self._poll_runtime)

    def _reload(self):
        self.document = world_runtime.load_roster(self.roster_path, [])
        self.refresh_tree()

    def refresh_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for spawn in self.document["spawns"]:
            self.tree.insert(
                "",
                "end",
                iid=spawn["id"],
                values=(
                    spawn["id"],
                    spawn["preset"],
                    f"{spawn['anchor'][0]:g}, {spawn['anchor'][1]:g}",
                    f"{spawn['hp']:.0f}",
                    f"{spawn['speed']:.2f}",
                    f"{spawn['size']:.2f}",
                ),
            )
        self.status.configure(
            text=(
                f"{self.roster_path} · revision "
                f"{self.document.get('revision', 0)} · "
                f"{len(self.document['spawns'])} characters"
            )
        )

    def _anchor(self):
        if self.spawn_mode.get() == "coordinates":
            return float(self.x_var.get()), float(self.z_var.get())
        runtime = world_runtime.load_runtime(self.runtime_path)
        if runtime is None:
            raise ValueError("没有准星落点；请先运行游戏或改用指定坐标")
        return tuple(float(value) for value in runtime["crosshair"])

    def _commit(self, spawns, command=None):
        document = world_runtime.next_roster(
            self.document,
            spawns,
            command=command,
        )
        world_runtime.validate_roster(document)
        world_runtime.atomic_write_json(self.roster_path, document)
        self.document = document
        self.refresh_tree()

    def spawn_basic(self):
        try:
            self._reload()
            preset = PRESET_LABELS[self.preset_var.get()]
            anchor = self._anchor()
            count = max(1, min(12, int(self.count_var.get())))
            spawns = list(self.document["spawns"])
            for _ in range(count):
                spawns.append(world_runtime.basic_spawn(
                    preset,
                    anchor=anchor,
                    hp=self.hp_var.get(),
                    speed=self.speed_var.get(),
                    size=self.size_var.get(),
                    faction=FACTION_LABELS.get(self.faction_var.get(), "hostile"),
                ))
            self._commit(spawns)
            self.status.configure(
                text=f"已加入 {count} 个 {preset}；游戏将在 0.5 秒内同步。",
                fg=self.accent,
            )
        except (TypeError, ValueError) as error:
            messagebox.showerror("无法生成", str(error), parent=self.root)

    def update_selected(self):
        selected = set(self.tree.selection())
        if not selected:
            messagebox.showinfo("更新", "先在列表中选中角色。", parent=self.root)
            return
        try:
            self._reload()
            anchor = self._anchor()
            spawns = []
            for spawn in self.document["spawns"]:
                if spawn["id"] in selected:
                    spawn = dict(spawn)
                    spawn["anchor"] = [anchor[0], anchor[1]]
                    spawn["hp"] = float(self.hp_var.get())
                    spawn["speed"] = float(self.speed_var.get())
                    spawn["size"] = float(self.size_var.get())
                spawns.append(spawn)
            self._commit(spawns)
            self.status.configure(
                text=f"已更新 {len(selected)} 个角色。",
                fg=self.accent,
            )
        except (TypeError, ValueError) as error:
            messagebox.showerror("更新失败", str(error), parent=self.root)

    def remove_selected(self):
        selected = set(self.tree.selection())
        if not selected:
            return
        self._reload()
        spawns = [
            spawn
            for spawn in self.document["spawns"]
            if spawn["id"] not in selected
        ]
        self._commit(spawns)
        self.status.configure(
            text=f"已移除 {len(selected)} 个角色；不会触发其他角色复活。",
            fg=self.danger,
        )

    def rechallenge(self):
        self._reload()
        self._commit(
            self.document["spawns"],
            command={
                "kind": "rechallenge-colossus",
                "nonce": time.time_ns(),
            },
        )
        self.status.configure(
            text="重战指令已写入；游戏将在下一次轮询时召唤巨像。",
            fg=self.accent,
        )

    def choose_plan(self):
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择 3D 模型 (.obj / .glb) 或 semantic-model-plan/1 (.json)",
            filetypes=(
                ("3D 模型与语义计划", "*.obj *.glb *.json"),
                ("3D 网格模型 (.obj/.glb)", "*.obj *.glb"),
                ("Semantic model plan (.json)", "*.json"),
                ("All files", "*.*"),
            ),
        )
        if not path:
            return
        suffix = Path(path).suffix.lower()
        if suffix in mesh_sculptor.SUPPORTED_MESH_SUFFIXES:
            try:
                info = mesh_sculptor.inspect_mesh(path)
            except (OSError, TypeError, ValueError) as error:
                messagebox.showerror("3D 模型加载失败", str(error), parent=self.root)
                return
            self.advanced_plan = None
            self.advanced_asset = None
            self.advanced_mesh_path = path
            self.plan_path_var.set(path)
            if self.custom_hp.get() < 500.0:
                self.custom_hp.set(1400.0)
            summary = (
                f"类型: 外部 3D 网格模型 ({info['format'].upper()})\n"
                f"名称: {info['name']}\n"
                f"路径: {info['path']}\n"
                f"可切断部件: {', '.join(info['parts'])}\n"
                f"默认采样密度: 8000 体素 (支持 .mtl / UV 贴图 / GLB 内嵌纹理)\n"
                f"提示: 也可直接将 .obj / .glb 放进 engine/data/bosses/ 自动出现在基础预设列表。"
            )
        else:
            try:
                plan = json.loads(Path(path).read_text(encoding="utf-8"))
                asset = semantic_plan.compile_plan(plan)
            except (OSError, TypeError, ValueError) as error:
                messagebox.showerror(
                    "模型被拒绝",
                    str(error),
                    parent=self.root,
                )
                return
            self.advanced_plan = plan
            self.advanced_asset = asset
            self.advanced_mesh_path = None
            self.plan_path_var.set(path)
            parts = sorted({glyph.part for glyph in asset.entity.glyphs})
            summary = (
                f"ID: {asset.entity.identifier}\n"
                f"名称: {asset.entity.name}\n"
                f"类型: {asset.entity.kind}\n"
                f"字符量: {len(asset.entity.glyphs)}\n"
                f"骨骼: {len(asset.entity.bones)}\n"
                f"部件: {', '.join(parts)}\n\n"
                f"{asset.entity.description}"
            )
        self.plan_summary.configure(state="normal")
        self.plan_summary.delete("1.0", "end")
        self.plan_summary.insert("1.0", summary)
        self.plan_summary.configure(state="disabled")

    def spawn_custom(self):
        if self.advanced_plan is None and self.advanced_mesh_path is None:
            messagebox.showinfo("模型导入", "先选择一个 .obj / .glb 3D 模型或 .json 语义计划。", parent=self.root)
            return
        try:
            self._reload()
            anchor = self._anchor()
            spawns = list(self.document["spawns"])
            if self.advanced_mesh_path is not None:
                spawns.append(world_runtime.mesh_spawn(
                    self.advanced_mesh_path,
                    anchor=anchor,
                    hp=self.custom_hp.get(),
                    speed=self.custom_speed.get(),
                    size=self.custom_size.get(),
                ))
            else:
                spawns.append(world_runtime.custom_spawn(
                    self.advanced_plan,
                    anchor=anchor,
                    hp=self.custom_hp.get(),
                    speed=self.custom_speed.get(),
                    size=self.custom_size.get(),
                ))
            self._commit(spawns)
            self.status.configure(
                text="自定义 3D / 语义模型已加入 world-roster/1。",
                fg=self.accent,
            )
        except (TypeError, ValueError) as error:
            messagebox.showerror("无法加入人物", str(error), parent=self.root)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sunfall Vale monster roster console")
    parser.add_argument("--runtime-dir", type=Path)
    args = parser.parse_args(argv)
    runtime_dir = args.runtime_dir or world_runtime.default_runtime_dir()
    root = tk.Tk()
    MonsterConsole(root, runtime_dir)
    root.mainloop()


if __name__ == "__main__":
    main()
