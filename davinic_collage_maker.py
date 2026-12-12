import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from math import ceil
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk, UnidentifiedImageError

from collage_export import FPS, FPS_OPTIONS, SIZE, end_frame, export_composition
from effects import EFFECTS
from effects.spec import Layers, UnsupportedImage
from localization import MESSAGES, Text, load_language, save_language


DEMO_ROOT = Path(__file__).resolve().parent / "demo"
BG = "#1b1b1b"
PANEL = "#252423"
STAGE = "#131312"
TEXT = "#f1ece0"
MUTED = "#c3b9ab"
ACCENT = "#efb77a"
BUTTON = "#33312d"
HOVER = "#454139"


@dataclass
class EffectState:
    paths: dict[str, Path]
    options: dict[str, bool]
    layers: Layers = field(default_factory=dict)
    source_layers: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def set_source(self, name, path, layers):
        for layer in self.source_layers.get(name, ()):
            self.layers.pop(layer, None)
        self.paths[name] = path
        self.layers.update(layers)
        self.source_layers[name] = tuple(layers)


def demo_paths(effect):
    return {source.id: DEMO_ROOT / effect.id / source.demo_file for source in effect.sources}


def load_demo(effect):
    paths = demo_paths(effect)
    options = {option.id: option.default for option in effect.toggles}
    state = EffectState(paths, options)
    warning = None
    for name, path in paths.items():
        layers, source_warning = effect.prepare_source(name, path, options)
        state.set_source(name, path, layers)
        warning = source_warning or warning
    return state, warning


def label(parent, text="", *, background=PANEL, color=TEXT, size=11, bold=False, **options):
    return tk.Label(parent, text=text, background=background, foreground=color,
                    font=("Segoe UI", size, "bold" if bold else "normal"), **options)


def button(parent, text, command, *, primary=False):
    return tk.Button(
        parent, text=text, command=command, background=ACCENT if primary else BUTTON,
        foreground=BG if primary else TEXT, activebackground="#ffd1a0" if primary else HOVER,
        activeforeground=BG if primary else TEXT, disabledforeground="#81796d",
        borderwidth=0, relief="flat", font=("Segoe UI", 10, "bold" if primary else "normal"),
        padx=12, pady=7, cursor="hand2",
    )


def menu(parent, value, choices, command):
    widget = tk.OptionMenu(parent, value, *choices, command=command)
    widget.configure(bg=BUTTON, fg=TEXT, activebackground=HOVER, activeforeground=TEXT,
                     borderwidth=0, highlightthickness=0, font=("Segoe UI", 10), padx=10, pady=5)
    widget["menu"].configure(bg=BUTTON, fg=TEXT, activebackground=HOVER, activeforeground=TEXT)
    return widget


def checkbox(parent, text, value, command=None):
    return tk.Checkbutton(
        parent, text=text, variable=value, command=command, font=("Segoe UI", 10), bg=PANEL, fg=MUTED,
        activebackground=PANEL, activeforeground=TEXT, selectcolor=STAGE, anchor="w",
    )


class CollageWindow:
    def __init__(self, root, fps=FPS):
        self.root = root
        self.language = load_language()
        self.effects = EFFECTS
        self.effect_index = 0
        self.states = {}
        self.preview_layers = {}
        self.tk_image = None
        self.frame = 0
        self.fps = fps
        self.play_from = None
        self.resize_job = None
        self.future = None
        self.done = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.exr = tk.BooleanVar(root, value=False)
        self.output = None
        self.status_message = ("demo_loading", {})

        root.title("Collage Maker")
        root.configure(background=BG)
        root.geometry(f"{min(1160, root.winfo_screenwidth() - 80)}x{min(740, root.winfo_screenheight() - 120)}")
        root.minsize(760, 580)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.build_header()
        body = tk.Frame(root, bg=BG)
        body.grid(row=1, column=0, padx=24, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.build_viewer(body)
        self.build_effects(body)
        self.build_sidebar(body)

        self.status = label(root, background=BG, color=MUTED, anchor="w", justify="left", wraplength=680)
        self.status.grid(row=2, column=0, padx=24, pady=(9, 12), sticky="ew")
        self.activate_effect(0)
        self.refresh_language()

    @property
    def effect(self):
        return self.effects[self.effect_index]

    @property
    def state(self):
        return self.states[self.effect.id]

    @property
    def last_frame(self):
        return end_frame(self.fps, self.effect.duration_seconds)

    def tr(self, key, **values):
        message = self.effect.messages.get(key) or MESSAGES[key]
        return message.for_language(self.language).format(**values)

    def build_header(self):
        header = tk.Frame(self.root, bg=BG)
        header.grid(row=0, column=0, padx=24, pady=(20, 16), sticky="ew")
        label(header, "Collage Maker", background=BG, size=23, bold=True).pack(side="left")
        self.language_label = tk.StringVar(self.root, value=self.language.upper())
        self.language_select = menu(header, self.language_label, ("RU", "EN"), self.change_language)
        self.language_select.pack(side="right", padx=(8, 0))
        self.fps_label = tk.StringVar(self.root, value=f"{self.fps} fps")
        self.fps_select = menu(header, self.fps_label, (f"{rate} fps" for rate in FPS_OPTIONS), self.change_fps)
        self.fps_select.pack(side="right")
        self.format_label = label(header, background=BG, color=MUTED)
        self.format_label.pack(side="right", padx=(0, 14))

    def build_viewer(self, body):
        viewer = tk.Frame(body, bg=PANEL)
        viewer.grid(row=0, column=0, padx=(0, 12), sticky="nsew")
        viewer.rowconfigure(0, weight=1)
        viewer.columnconfigure(0, weight=1)
        self.stage = tk.Canvas(viewer, width=1, height=1, bg=STAGE, highlightthickness=0)
        self.stage.grid(row=0, column=0, padx=12, pady=(12, 0), sticky="nsew")
        self.stage.bind("<Configure>", self.on_resize)
        self.canvas_image = self.stage.create_image(0, 0)
        playback = tk.Frame(viewer, bg=PANEL)
        playback.grid(row=1, column=0, padx=12, pady=12, sticky="ew")
        self.play = button(playback, "", self.toggle_play)
        self.play.pack(side="left")
        self.timecode = label(playback, color=MUTED, size=10)
        self.timecode.pack(side="right")

    def build_effects(self, body):
        panel = tk.Frame(body, bg=PANEL, padx=12, pady=14)
        panel.grid(row=0, column=1, padx=(0, 12), sticky="nsew")
        self.effects_title = label(panel, size=15, bold=True, anchor="w")
        self.effects_title.pack(fill="x", pady=(0, 9))
        self.effect_list = tk.Listbox(
            panel, width=19, height=1, font=("Segoe UI", 11), bg=PANEL, fg=TEXT,
            selectbackground=ACCENT, selectforeground=BG, borderwidth=0, highlightthickness=0,
            exportselection=False, selectmode="browse", activestyle="none",
        )
        self.effect_list.pack(fill="both", expand=True)
        self.effect_list.bind("<<ListboxSelect>>", self.select_effect)

    def build_sidebar(self, body):
        sidebar = tk.Frame(body, bg=PANEL, padx=16, pady=14)
        sidebar.grid(row=0, column=2, sticky="nsew")
        sidebar.columnconfigure(0, weight=1)
        self.sources_title = label(sidebar, size=15, bold=True, anchor="w")
        self.sources_title.grid(row=0, column=0, sticky="ew")
        self.source_panel = tk.Frame(sidebar, bg=PANEL)
        self.source_panel.grid(row=1, column=0, sticky="ew")
        self.source_panel.columnconfigure(0, weight=1)
        self.compatibility = checkbox(sidebar, "", self.exr)
        self.compatibility.grid(row=2, column=0, pady=(8, 0), sticky="w")
        sidebar.rowconfigure(3, weight=1)
        self.open = button(sidebar, "", self.open_export)
        self.open.grid(row=4, column=0, pady=(5, 8), sticky="ew")
        self.export = button(sidebar, "", self.choose_export, primary=True)
        self.export.grid(row=5, column=0, sticky="ew")

    def build_sources(self):
        for widget in self.source_panel.winfo_children():
            widget.destroy()
        self.source_widgets = {}
        self.option_vars = {}
        self.option_widgets = {}
        for row, source in enumerate(self.effect.sources):
            item = tk.Frame(self.source_panel, bg=PANEL)
            item.grid(row=row, column=0, pady=(9, 0), sticky="ew")
            item.columnconfigure(0, weight=1)
            title = label(item, anchor="w")
            title.grid(row=0, column=0, sticky="ew")
            filename = label(item, color=MUTED, size=9, anchor="w", width=20)
            filename.grid(row=1, column=0, sticky="ew", padx=(0, 10))
            choose = button(item, "", lambda selected=source: self.choose_image(selected))
            choose.grid(row=0, column=1, rowspan=2)
            self.source_widgets[source.id] = (title, filename, choose)
            toggles = (option for option in self.effect.toggles if option.source == source.id)
            for option_row, option in enumerate(toggles, start=2):
                variable = tk.BooleanVar(self.root, value=self.state.options[option.id])
                toggle = checkbox(item, "", variable, lambda selected=option: self.change_option(selected))
                toggle.grid(row=option_row, column=0, columnspan=2, pady=(3, 0), sticky="w")
                self.option_vars[option.id] = variable
                self.option_widgets[option.id] = toggle
        self.refresh_source_labels()

    def refresh_source_labels(self):
        defaults = demo_paths(self.effect)
        for source in self.effect.sources:
            title, filename, choose = self.source_widgets[source.id]
            path = self.state.paths[source.id]
            shortened = path.name if len(path.name) <= 22 else path.name[:19] + "…"
            title.configure(text=source.label.for_language(self.language))
            filename.configure(text=self.tr("sample") if path == defaults[source.id] else shortened)
            choose.configure(text=self.tr("replace"))
        for option in self.effect.toggles:
            self.option_widgets[option.id].configure(text=option.label.for_language(self.language))

    def refresh_language(self):
        self.effects_title.configure(text=self.tr("effects"))
        self.sources_title.configure(text=self.tr("sources"))
        self.compatibility.configure(text=self.tr("exr"))
        self.export.configure(text=self.tr("export"))
        self.open.configure(text=self.tr("open_export"))
        self.effect_list.configure(state="normal")
        self.effect_list.delete(0, tk.END)
        # Tk's Listbox has no horizontal padding option for individual rows.
        inset = "\N{EN SPACE}" * 2
        for effect in self.effects:
            self.effect_list.insert(tk.END, f"{inset}{effect.title.for_language(self.language)}{inset}")
        self.effect_list.selection_set(self.effect_index)
        self.effect_list.activate(self.effect_index)
        self.effect_list.configure(state="disabled" if self.future else "normal")
        self.refresh_format()
        self.refresh_play_button()
        self.refresh_source_labels()
        self.refresh_status()

    def change_language(self, value):
        self.language = value.lower()
        self.refresh_language()
        try:
            save_language(self.language)
        except OSError:
            self.set_status("language_unsaved")

    def refresh_format(self):
        self.format_label.configure(text=self.tr("format", width=SIZE[0], height=SIZE[1],
                                                 duration=self.effect.duration_seconds))

    def select_effect(self, _event):
        selection = self.effect_list.curselection()
        if selection and selection[0] != self.effect_index and self.future is None:
            self.activate_effect(selection[0])

    def activate_effect(self, index):
        self.stop_play()
        self.effect_index = index
        self.frame = self.last_frame
        self.preview_layers = {}
        self.tk_image = None
        self.stage.itemconfigure(self.canvas_image, image="")
        self.timecode.configure(text="")
        effect = self.effect
        needs_demo = effect.id not in self.states
        if needs_demo:
            self.states[effect.id] = EffectState(demo_paths(effect), {option.id: option.default for option in effect.toggles})
        self.build_sources()
        self.refresh_format()
        if needs_demo:
            self.start("demo_loading", lambda: load_demo(effect), self.demo_ready)
        else:
            self.set_status("effect_ready")
            self.set_enabled(True)
            self.refresh_preview()

    def inputs_ready(self):
        return all(source.id in self.state.source_layers for source in self.effect.sources)

    def set_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        ready = enabled and self.inputs_ready()
        for _, _, choose in self.source_widgets.values():
            choose.configure(state=state)
        for toggle in self.option_widgets.values():
            toggle.configure(state=state)
        self.effect_list.configure(state=state)
        self.compatibility.configure(state=state)
        self.fps_select.configure(state=state)
        for control in (self.play, self.export):
            control.configure(state="normal" if ready else "disabled")
        self.open.configure(state="normal" if self.output else "disabled")

    def set_status(self, key, **values):
        self.status_message = key, values
        self.refresh_status()

    def refresh_status(self):
        key, values = self.status_message
        translated = {name: value.for_language(self.language) if isinstance(value, Text) else value
                      for name, value in values.items()}
        self.status.configure(text=self.tr(key, **translated))

    def start(self, status, job, done, **values):
        self.set_enabled(False)
        self.set_status(status, **values)
        self.done = done
        self.future = self.worker.submit(job)
        self.root.after(40, self.poll)

    def poll(self):
        if not self.future.done():
            self.root.after(40, self.poll)
            return
        try:
            self.done(self.future.result())
        except Exception as error:
            self.show_error(error)
        finally:
            self.future = None
            self.done = None
            for key, variable in self.option_vars.items():
                variable.set(self.state.options[key])
            self.set_enabled(True)

    def show_error(self, error):
        key = "invalid_source" if isinstance(error, (UnsupportedImage, UnidentifiedImageError)) else "operation_failed"
        self.set_status(key)
        message = self.tr(key)
        if key == "operation_failed" and str(error):
            message = f"{message}\n\n{error}"
        messagebox.showerror("Collage Maker", message, parent=self.root)

    def demo_ready(self, result):
        state, warning = result
        self.states[self.effect.id] = state
        self.set_status(warning or "demo_ready")
        self.refresh_preview()

    def choose_image(self, source):
        selected = filedialog.askopenfilename(
            parent=self.root, title=source.label.for_language(self.language),
            filetypes=[(self.tr("image_files"), "*.png *.jpg *.jpeg")],
        )
        if selected:
            self.replace(source, Path(selected).resolve(), self.state.options.copy())

    def change_option(self, option):
        value = self.option_vars[option.id].get()
        if option.reprepare:
            source = next(source for source in self.effect.sources if source.id == option.source)
            self.replace(source, self.state.paths[source.id], {**self.state.options, option.id: value})
        else:
            self.state.options[option.id] = value
            self.show_frame()

    def replace(self, source, path, options):
        prepare = self.effect.prepare_source
        self.start("source_loading", lambda: prepare(source.id, path, options),
                   lambda result: self.source_ready(source.id, path, options, result), source=source.label)

    def source_ready(self, name, path, options, result):
        layers, warning = result
        self.state.set_source(name, path, layers)
        self.state.options = options
        self.refresh_source_labels()
        self.set_status(warning or "effect_ready")
        self.stop_play()
        self.frame = self.last_frame
        self.refresh_preview()

    def on_resize(self, _event):
        if self.resize_job is not None:
            self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(80, self.resize_preview)

    def resize_preview(self):
        self.resize_job = None
        self.refresh_preview()

    def refresh_preview(self):
        if not self.inputs_ready():
            return
        scale = min(self.stage.winfo_width() / SIZE[0], self.stage.winfo_height() / SIZE[1], 0.5)
        size = (max(1, round(SIZE[0] * scale)), max(1, round(SIZE[1] * scale)))
        self.preview_layers = {name: image.resize(size, Image.Resampling.LANCZOS)
                               for name, image in self.state.layers.items()}
        self.show_frame()

    def show_frame(self):
        if not self.preview_layers:
            return
        image = self.effect.preview_at(self.preview_layers, self.frame, self.fps, self.state.options)
        self.tk_image = ImageTk.PhotoImage(image)
        self.stage.itemconfigure(self.canvas_image, image=self.tk_image)
        self.stage.coords(self.canvas_image, self.stage.winfo_width() / 2, self.stage.winfo_height() / 2)
        self.timecode.configure(text=f"00:{self.frame // self.fps:02d}:{self.frame % self.fps:02d}")

    def change_fps(self, value):
        fps = int(value.partition(" ")[0])
        if fps == self.fps:
            return
        self.stop_play()
        last_frame = end_frame(fps, self.effect.duration_seconds)
        self.frame = last_frame if self.frame == self.last_frame else round(self.frame * fps / self.fps)
        self.fps = fps
        self.show_frame()

    def refresh_play_button(self):
        self.play.configure(text=self.tr("play" if self.play_from is None else "stop"))

    def toggle_play(self):
        if self.play_from is not None:
            self.stop_play()
            return
        self.play_from = time.monotonic()
        self.refresh_play_button()
        self.tick(self.play_from)

    def tick(self, started):
        if self.play_from != started:
            return
        elapsed = time.monotonic() - started
        frame = min(self.last_frame, int(elapsed * self.fps))
        if frame != self.frame:
            self.frame = frame
            self.show_frame()
        if elapsed < self.effect.duration_seconds:
            next_frame = started + (frame + 1) / self.fps
            delay = max(1, ceil((next_frame - time.monotonic()) * 1000))
            self.root.after(delay, self.tick, started)
        else:
            self.stop_play()

    def stop_play(self):
        self.play_from = None
        self.refresh_play_button()

    def choose_export(self):
        parent = filedialog.askdirectory(parent=self.root, title=self.tr("choose_export"))
        if parent:
            effect = self.effect
            layers, options = self.state.layers.copy(), self.state.options.copy()
            fps, exr = self.fps, self.exr.get()

            def export():
                prepared = effect.export_layers(layers, options)
                return export_composition(prepared, parent, effect.composition, exr=exr, fps=fps)

            self.start("exporting", export, self.export_ready)

    def export_ready(self, path):
        self.output = path
        self.set_status("saved", folder=path.parent.name, file=path.name)

    def open_export(self):
        if self.output:
            try:
                os.startfile(self.output.parent)
            except OSError as error:
                self.show_error(error)

    def close(self):
        if self.future is not None:
            self.set_status("wait")
            return
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="Экспорт бумажного коллажа для DaVinci Resolve")
    parser.add_argument("--demo", type=Path, metavar="FOLDER", help="экспортировать пример в существующую папку")
    parser.add_argument("--exr", action="store_true", help="использовать EXR при экспорте примера")
    parser.add_argument("--fps", type=int, choices=FPS_OPTIONS, default=FPS, help="частота кадров таймлайна")
    args = parser.parse_args()
    if args.demo:
        effect = EFFECTS[0]
        state, _ = load_demo(effect)
        layers = effect.export_layers(state.layers, state.options)
        print(export_composition(layers, args.demo, effect.composition, exr=args.exr, fps=args.fps))
    else:
        root = tk.Tk()
        CollageWindow(root, fps=args.fps)
        root.mainloop()


if __name__ == "__main__":
    main()
