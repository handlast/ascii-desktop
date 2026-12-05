"""Local editable character modeler for the aquarium."""

import ctypes
import pprint
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

import aquarium_scene
import ascii_model as model_data
import desktop


class Modeler:
    def __init__(self, root):
        self.root = root
        self.document = model_data.new_document()
        self.path = None
        self.dirty = False
        self.undo_stack = []
        self.stroke = None
        self.previous_point = None
        self.pending = None
        self.surface = None
        self.surface_size = None
        self.photo = None
        self.distance = tk.StringVar(value="near")
        self.species = tk.StringVar(value="blue_whale")
        self.glyph = tk.StringVar(value="·")
        self.color = tk.StringVar(value="#b4d6e2")
        self.opacity = tk.IntVar(value=220)
        self.offset_x = tk.IntVar(value=0)
        self.offset_y = tk.IntVar(value=0)
        self.layer_opacity = tk.IntVar(value=255)
        self.image_width = tk.IntVar(value=120)
        self.remove_background = tk.BooleanVar(value=True)
        self.tolerance = tk.IntVar(value=10)
        self.crop_image = tk.BooleanVar(value=True)
        self.show_grid = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="左键绘制，右键擦除；Ctrl+Z 撤销笔画。")
        self._build()
        self.refresh_layers()
        self.root.after(100, self.render)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    @property
    def model(self):
        return self.document["models"][self.distance.get()]

    def _build(self):
        root = self.root
        root.title("ASCII 字符建模器")
        root.geometry("1320x820")
        root.minsize(980, 620)
        root.configure(bg="#091016")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame", background="#101c23")
        style.configure("TLabel", background="#101c23", foreground="#d2e7e8")
        style.configure("TButton", padding=(6, 4))
        style.configure("TCheckbutton", background="#101c23", foreground="#d2e7e8")
        style.configure("TRadiobutton", background="#101c23", foreground="#d2e7e8")

        bar = ttk.Frame(root, padding=7)
        bar.pack(fill="x")
        for text, command in (("新建", self.new), ("打开", self.open), ("保存", self.save),
                              ("另存为", lambda: self.save(True)), ("导出 Python", self.export_python),
                              ("导出预览图", self.export_preview)):
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=2)
        ttk.Label(bar, text="  景别：").pack(side="left")
        for key, label in (("near", "近"), ("mid", "中"), ("far", "远")):
            ttk.Radiobutton(bar, text=label, value=key, variable=self.distance,
                            command=self.change_distance).pack(side="left")
        ttk.Checkbutton(bar, text="网格", variable=self.show_grid,
                        command=self.render).pack(side="left", padx=8)

        work = ttk.Frame(root)
        work.pack(fill="both", expand=True, padx=7, pady=4)
        left = ttk.Frame(work, padding=8, width=250)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="图片转可编辑字符", font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(5, 0))
        ttk.Label(row, text="近景宽度").pack(side="left")
        ttk.Spinbox(row, from_=12, to=240, textvariable=self.image_width, width=5).pack(side="right")
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Checkbutton(row, text="去左上角背景", variable=self.remove_background).pack(side="left")
        ttk.Spinbox(row, from_=0, to=255, textvariable=self.tolerance, width=4).pack(side="right")
        ttk.Checkbutton(left, text="裁掉空白边缘", variable=self.crop_image).pack(anchor="w")
        ttk.Button(left, text="从图片新建模型…", command=self.import_image).pack(fill="x", pady=5)
        ttk.Label(left, text="或编辑已有鱼种", font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(10, 3))
        ttk.Combobox(left, state="readonly", textvariable=self.species,
                     values=aquarium_scene.ALL_SPECIES).pack(fill="x")
        ttk.Button(left, text="载入鱼种的三套模型", command=self.import_species).pack(fill="x", pady=5)
        ttk.Separator(left).pack(fill="x", pady=10)
        ttk.Label(left, text="字符画笔", font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=5)
        ttk.Label(row, text="字符").pack(side="left")
        ttk.Combobox(row, textvariable=self.glyph, width=4,
                     values=("·", ".", ":", "░", "▒", "/", "\\", "|", "-", "^", "◉", "*", "~")).pack(side="left", padx=4)
        ttk.Button(row, text="颜色…", command=self.choose_color).pack(side="right")
        self.color_label = tk.Label(left, textvariable=self.color, bg=self.color.get(), fg="#ffffff")
        self.color_label.pack(fill="x", pady=(0, 5))
        for title, variable, high in (("字符透明度", self.opacity, 255),
                                      ("水平错位 0–15", self.offset_x, 15),
                                      ("垂直错位 0–15", self.offset_y, 15)):
            row = ttk.Frame(left)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=title).pack(side="left")
            ttk.Spinbox(row, from_=0 if high == 15 else 1, to=high,
                        textvariable=variable, width=5).pack(side="right")
        ttk.Label(left, text="透明度 255 为不透明；错位按\n一个字符宽、高的 1/16 计算。",
                  justify="left").pack(anchor="w", pady=8)
        ttk.Button(left, text="撤销上一笔  Ctrl+Z", command=self.undo).pack(fill="x")

        right = ttk.Frame(work, padding=8, width=220)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        ttk.Label(right, text="图层（上层在前）", font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        layer_area = ttk.Frame(right)
        layer_area.pack(fill="both", expand=True, pady=5)
        layer_scroll = ttk.Scrollbar(layer_area, orient="vertical")
        layer_scroll.pack(side="right", fill="y")
        self.layers = tk.Listbox(layer_area, bg="#091016", fg="#d4e9ea", selectbackground="#376777",
                                 activestyle="none", exportselection=False, yscrollcommand=layer_scroll.set)
        self.layers.pack(side="left", fill="both", expand=True)
        layer_scroll.configure(command=self.layers.yview)
        self.layers.bind("<<ListboxSelect>>", self.select_layer)
        buttons = ttk.Frame(right)
        buttons.pack(fill="x")
        for index, (title, command) in enumerate((
            ("新增", self.add_layer), ("删除", self.delete_layer),
            ("上移", lambda: self.move_layer(1)), ("下移", lambda: self.move_layer(-1)),
            ("显隐", self.toggle_layer), ("改名", self.rename_layer),
        )):
            ttk.Button(buttons, text=title, command=command, width=5).grid(
                row=index // 3, column=index % 3, padx=1, pady=1, sticky="ew")
        row = ttk.Frame(right)
        row.pack(fill="x", pady=8)
        ttk.Label(row, text="图层透明度").pack(side="left")
        entry = ttk.Spinbox(row, from_=0, to=255, textvariable=self.layer_opacity, width=5)
        entry.pack(side="right")
        entry.bind("<Return>", self.set_layer_opacity)
        entry.bind("<FocusOut>", self.set_layer_opacity)
        ttk.Label(right, text="每个景别独立编辑；图层数量\n不限于色层、轮廓和光影。",
                  justify="left").pack(anchor="w")

        middle = ttk.Frame(work)
        middle.pack(side="left", fill="both", expand=True, padx=6)
        self.canvas = tk.Canvas(middle, bg="#000000", highlightthickness=0, cursor="crosshair")
        ybar = ttk.Scrollbar(middle, orient="vertical", command=self.canvas.yview)
        xbar = ttk.Scrollbar(middle, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=xbar.set, yscrollcommand=ybar.set)
        ybar.pack(side="right", fill="y")
        xbar.pack(side="bottom", fill="x")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", lambda event: self.start_stroke(event, False))
        self.canvas.bind("<B1-Motion>", lambda event: self.paint(event, False))
        self.canvas.bind("<Button-3>", lambda event: self.start_stroke(event, True))
        self.canvas.bind("<B3-Motion>", lambda event: self.paint(event, True))
        self.canvas.bind("<ButtonRelease-1>", self.end_stroke)
        self.canvas.bind("<ButtonRelease-3>", self.end_stroke)
        root.bind("<Control-z>", lambda event: self.undo())
        root.bind("<Control-s>", lambda event: self.save())
        tk.Label(root, textvariable=self.status, anchor="w", bg="#091016", fg="#8fbac0",
                 padx=10, pady=4).pack(fill="x")

    def selected_index(self):
        selection = self.layers.curselection()
        return len(self.model["layers"]) - 1 - selection[0] if selection else None

    def refresh_layers(self, selected=None):
        layers = self.model["layers"]
        selected = len(layers) - 1 if selected is None else max(0, min(len(layers) - 1, selected))
        self.layers.delete(0, "end")
        for item in reversed(layers):
            self.layers.insert("end", f"{'●' if item['visible'] else '○'} {item['name']}  ({len(item['cells'])})")
        self.layers.selection_set(len(layers) - 1 - selected)
        self.layer_opacity.set(layers[selected]["opacity"])

    def select_layer(self, _event=None):
        index = self.selected_index()
        if index is not None:
            self.layer_opacity.set(self.model["layers"][index]["opacity"])

    def add_layer(self):
        name = simpledialog.askstring("新增图层", "图层名称：", parent=self.root)
        if not name:
            return
        index = self.selected_index()
        index = len(self.model["layers"]) if index is None else index + 1
        self.model["layers"].insert(index, model_data.layer(name))
        self.dirty = True
        self.refresh_layers(index)
        self.render()

    def delete_layer(self):
        index = self.selected_index()
        if index is None or len(self.model["layers"]) == 1:
            return
        item = self.model["layers"][index]
        if item["cells"] and not messagebox.askyesno("删除图层", f"删除“{item['name']}”及其字符？", parent=self.root):
            return
        self.model["layers"].pop(index)
        self.undo_stack.clear()
        self.dirty = True
        self.refresh_layers(index)
        self.render()

    def move_layer(self, amount):
        index = self.selected_index()
        if index is None or not 0 <= index + amount < len(self.model["layers"]):
            return
        layers = self.model["layers"]
        layers[index], layers[index + amount] = layers[index + amount], layers[index]
        self.dirty = True
        self.refresh_layers(index + amount)
        self.render()

    def toggle_layer(self):
        index = self.selected_index()
        if index is None:
            return
        item = self.model["layers"][index]
        item["visible"] = not item["visible"]
        self.dirty = True
        self.refresh_layers(index)
        self.render()

    def rename_layer(self):
        index = self.selected_index()
        if index is None:
            return
        item = self.model["layers"][index]
        name = simpledialog.askstring("图层名称", "新名称：", initialvalue=item["name"], parent=self.root)
        if name:
            item["name"] = name
            self.dirty = True
            self.refresh_layers(index)

    def set_layer_opacity(self, _event=None):
        index = self.selected_index()
        if index is None:
            return
        try:
            value = max(0, min(255, int(self.layer_opacity.get())))
        except (ValueError, tk.TclError):
            self.layer_opacity.set(self.model["layers"][index]["opacity"])
            return
        self.layer_opacity.set(value)
        item = self.model["layers"][index]
        if item["opacity"] != value:
            item["opacity"] = value
            self.dirty = True
            self.render()

    def change_distance(self):
        self.undo_stack.clear()
        self.refresh_layers()
        self.render()

    def choose_color(self):
        _, color = colorchooser.askcolor(color=self.color.get(), parent=self.root)
        if color:
            self.color.set(color)
            self.color_label.configure(bg=color)

    def start_stroke(self, event, erase):
        self.stroke = {}
        self.previous_point = None
        self.paint(event, erase)

    def paint(self, event, erase):
        index = self.selected_index()
        if index is None or not self.surface:
            return
        x = int(self.canvas.canvasx(event.x) // self.cw)
        y = int(self.canvas.canvasy(event.y) // self.ch)
        if not (0 <= x < self.model["width"] and 0 <= y < self.model["height"]):
            return
        cells = self.model["layers"][index]["cells"]
        try:
            value = None if erase else model_data._valid_cell((
                self.glyph.get(), self.color.get(), int(self.opacity.get()),
                int(self.offset_x.get()), int(self.offset_y.get())))
        except (ValueError, tk.TclError) as error:
            self.status.set(str(error))
            return
        start_x, start_y = self.previous_point or (x, y)
        steps = max(abs(x - start_x), abs(y - start_y), 1)
        for step in range(steps + 1):
            point = (round(start_x + (x - start_x) * step / steps),
                     round(start_y + (y - start_y) * step / steps))
            if point not in self.stroke:
                self.stroke[point] = cells.get(point)
            if value is None:
                cells.pop(point, None)
            else:
                cells[point] = value
        self.previous_point = (x, y)
        self.dirty = True
        if self.pending is None:
            self.pending = self.root.after(70, self.render)

    def end_stroke(self, _event=None):
        if self.stroke:
            self.undo_stack.append((self.model["layers"][self.selected_index()], self.stroke))
            if len(self.undo_stack) > 100:
                self.undo_stack.pop(0)
            self.refresh_layers(self.selected_index())
        self.stroke = None
        self.previous_point = None

    def undo(self):
        if not self.undo_stack:
            return
        item, changes = self.undo_stack.pop()
        for point, old in changes.items():
            if old is None:
                item["cells"].pop(point, None)
            else:
                item["cells"][point] = old
        self.dirty = True
        self.refresh_layers(self.selected_index())
        self.render()

    def _close_surface(self):
        if self.surface:
            bitmap = self.surface.bitmap
            self.surface.close()
            desktop.DeleteObject(bitmap)
            desktop.DeleteObject(self.font)
            self.surface = None

    def _make_surface(self):
        self._close_surface()
        hwnd = self.canvas.winfo_id()
        dc = desktop.GetDC(hwnd)
        memdc = desktop.CreateCompatibleDC(dc)
        self.font = desktop.CreateFontW(-18, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0x31, "Consolas")
        old_font = desktop.SelectObject(memdc, self.font)
        size = desktop.wt.SIZE()
        desktop.GetTextExtentPoint32W(memdc, "M" * 10, 10, ctypes.byref(size))
        self.cw, self.ch = max(1, size.cx // 10), max(1, size.cy)
        desktop.SelectObject(memdc, old_font)
        desktop.DeleteDC(memdc)
        width, height = self.model["width"] * self.cw + self.cw, self.model["height"] * self.ch + self.ch
        self.surface = desktop.CharacterSurface(desktop, dc, width, height)
        self.surface.configure(dc, self.font, self.cw, self.ch, 0, 0)
        desktop.ReleaseDC(hwnd, dc)
        self.surface_size = (self.model["width"], self.model["height"])

    def render(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
        size = (self.model["width"], self.model["height"])
        if not self.surface or self.surface_size != size:
            self._make_surface()
        self.surface.draw_sparse(model_data.iter_glyphs(self.model))
        blue, green, red, _ = self.surface.canvas.split()
        self.picture = Image.merge("RGB", (red, green, blue))
        self.photo = ImageTk.PhotoImage(self.picture, master=self.root)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.configure(scrollregion=(0, 0, *self.picture.size))
        if self.show_grid.get():
            for x in range(0, self.model["width"] + 1):
                self.canvas.create_line(x * self.cw, 0, x * self.cw, self.model["height"] * self.ch,
                                        fill="#18313a")
            for y in range(0, self.model["height"] + 1):
                self.canvas.create_line(0, y * self.ch, self.model["width"] * self.cw, y * self.ch,
                                        fill="#18313a")
        self.status.set(f"{self.document['name']}  ·  {self.distance.get()}  ·  {size[0]}×{size[1]}  ·  "
                        f"{len(self.model['layers'])} 层  ·  左键绘制 / 右键擦除 / Ctrl+Z 撤销")

    def confirm_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("保存模型", "当前模型有未保存的修改，要先保存吗？", parent=self.root)
        return self.save() if answer else answer is False

    def replace_document(self, document, path=None):
        self.document, self.path, self.dirty = document, path, False
        self.undo_stack.clear()
        self.distance.set("near")
        self.refresh_layers()
        self.render()

    def new(self):
        if self.confirm_discard():
            self.replace_document(model_data.new_document())

    def open(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("字符模型", "*.json")])
        if path:
            try:
                self.replace_document(model_data.load(path), path)
            except (OSError, ValueError) as error:
                messagebox.showerror("打开失败", str(error), parent=self.root)

    def save(self, save_as=False):
        path = self.path if self.path and not save_as else filedialog.asksaveasfilename(
            parent=self.root, defaultextension=".json", filetypes=[("字符模型", "*.json")])
        if not path:
            return False
        try:
            model_data.save(self.document, path)
        except (OSError, ValueError) as error:
            messagebox.showerror("保存失败", str(error), parent=self.root)
            return False
        self.path, self.dirty = path, False
        self.status.set(f"已保存：{path}")
        return True

    def import_image(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[
            ("图片", "*.png *.jpg *.jpeg *.bmp *.webp *.gif"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            document = model_data.from_image(path, int(self.image_width.get()),
                                             self.remove_background.get(), int(self.tolerance.get()),
                                             self.crop_image.get())
            self.replace_document(document)
            self.dirty = True
        except (OSError, ValueError, tk.TclError) as error:
            messagebox.showerror("转换失败", str(error), parent=self.root)

    def import_species(self):
        if not self.confirm_discard():
            return
        self.replace_document(model_data.from_species(self.species.get()))
        self.dirty = True

    def export_python(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".py",
                                            filetypes=[("Python 字符模型", "*.py")])
        if path:
            try:
                content = "# Editable ASCII model; load with ascii_model.deserialize(MODEL).\nMODEL = "
                Path(path).write_text(content + pprint.pformat(model_data.serialize(self.document),
                                                               width=100, sort_dicts=False) + "\n", encoding="utf-8")
                self.status.set(f"已导出：{path}")
            except (OSError, ValueError) as error:
                messagebox.showerror("导出失败", str(error), parent=self.root)

    def export_preview(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".png",
                                            filetypes=[("PNG 预览图", "*.png")])
        if path:
            self.render()
            self.picture.save(path)
            self.status.set(f"已导出：{path}")

    def close(self):
        if self.confirm_discard():
            self._close_surface()
            self.root.destroy()


def main():
    desktop.set_dpi_aware()
    root = tk.Tk()
    Modeler(root)
    root.mainloop()


if __name__ == "__main__":
    main()
