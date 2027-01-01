"""Графический интерфейс Avito Hunter (CustomTkinter).

Окно с панелью фильтров слева и результатами справа:
- таблица объявлений (цена, выгода, характеристики),
- детальная карточка с фото и описанием,
- вкладка «Топ выгодных» с рейтингом недооценённых ноутбуков.
"""

import csv
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from io import BytesIO
from tkinter import Menu, filedialog, font as tkfont, messagebox, ttk

import customtkinter as ctk
import requests
from PIL import Image, ImageTk

from . import __version__
from . import browsers as browser_registry
from .avito import AvitoClient, AvitoError, BROWSER_PROFILE_DIR
from .catalog import SERIES_BY_BRAND, models_for
from .cities import ALL_CITIES
from .deals import analyze_market, extract_model_display, model_key
from .export import (
    export_csv as write_csv_file,
    export_html as write_html_file,
    export_xlsx as write_xlsx_file,
)
from .models import Listing, clean_display_title
from .risks import (
    SEVERITY_ICONS,
    assess_listing_risk,
    build_risk_context,
)
from .updates import check_latest_release
from .parts import filter_laptop_listings, is_part_listing
from .yearweb import lookup_year as lookup_web_year
from .power import cpu_power, gpu_power, prefetch_for_listings
from .rank import screen_score
from .specs import apply_item_details, extract_specs
from .suggest import alternatives as model_alternatives
from .years import available_years, extract_year

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
COOKIES_PATH = os.path.join(APP_DIR, "session_cookies.json")
ICON_PATH = os.path.join(APP_DIR, "assets", "icon.png")
AOI_GIRL_PATH = os.path.join(APP_DIR, "assets", "aoi_bg.jpg")
FAVORITES_PATH = os.path.join(APP_DIR, "favorites.json")

BRANDS = [
    "Любой", "Lenovo", "ASUS", "HP", "Dell", "MSI", "Gigabyte", "Acer",
    "Aorus", "Alienware", "Honor", "Huawei", "Apple", "Samsung",
]

# синонимы брендов для фильтрации (латиница + кириллица)
BRAND_ALIASES = {
    "Lenovo": ("lenovo", "леново"),
    "ASUS": ("asus", "асус", "эсус"),
    "HP": ("hp", "hewlett", "хьюлетт", "павильон"),
    "Dell": ("dell", "делл"),
    "MSI": ("msi", "мси"),
    "Gigabyte": ("gigabyte", "гигабайт"),
    "Acer": ("acer", "асер", "эйсер"),
    "Aorus": ("aorus", "аорус"),
    "Alienware": ("alienware", "элиенваре"),
    "Honor": ("honor", "хонор"),
    "Huawei": ("huawei", "хуавей", "хуавэй"),
    "Apple": ("apple", "macbook", "макбук", "эппл"),
    "Samsung": ("samsung", "самсунг"),
}

# популярные размеры экрана для выпадающего списка:
# подпись -> (от, до) — с запасом, чтобы в класс попадали 14 / 14.0 / 14.1
DIAG_PRESET_TOP = "популярные размеры…"
DIAG_PRESET_ANY = "любая (сбросить)"
DIAG_PRESETS = {
    "11.6 дюйма": ("11.5", "11.7"),
    "12.5 дюйма": ("12.4", "12.6"),
    "13.3 дюйма": ("13.1", "13.5"),
    "14 дюймов": ("13.8", "14.3"),
    "14.5 дюймов": ("14.4", "14.6"),
    "15.6 дюйма": ("15.4", "15.8"),
    "16 дюймов": ("15.9", "16.3"),
    "17.3 дюйма": ("17.1", "17.5"),
}
DIAG_PRESET_LABELS = [DIAG_PRESET_TOP] + list(DIAG_PRESETS) + [DIAG_PRESET_ANY]

TREE_COLUMNS = ("benefit", "price", "model", "year", "title", "diag", "ram",
                "cpu", "gpu", "storage", "seller", "date")

# варианты «насколько дешевле рынка» для вкладки «Топ выгодных»
ENRICH_BATCH = 30       # сколько карточек уточняем за один запуск
ENRICH_WORKERS = 1      # последовательно: параллельные запросы ловит Авито

BENEFIT_CHOICES = ["любую выгоду", "от 3%", "от 5%", "от 10%",
                   "от 15%", "от 20%", "от 30%"]
BENEFIT_MAP = {label: 0.0 if "любую" in label else int(label.split("%")[0].split()[-1])
               for label in BENEFIT_CHOICES}

# ---------------------------------------------------------------- оформление
# Три оформления: современное (по умолчанию), классическое (прежний вид)
# и светлое Aoi в духе CrystalDiskInfo Aoi Edition (сакура + голубое небо).
# Переключаются прямо в программе, выбор сохраняется в config.json.

THEMES = {
    "modern": {
        "name": "Современный",
        "key": "modern",
        "bg": "#000000",
        "rail": "#0b0b0d",
        "sidebar": "#111114",
        "surface": "#141417",
        "surface2": "#202025",
        "card": "#16161a",
        "card_hover": "#2a2a31",
        "border": "#2d2d35",
        "border_soft": "#202027",
        "text": "#f4f4f7",
        "muted": "#a8a8b3",
        "subtle": "#7f7f8a",
        "accent": "#f7920f",
        "accent_hover": "#f9a53d",
        "accent_text": "#1f0b01",
        "accent_soft": "#3d2600",
        "tab_selected": "#4a3000",
        "tab_selected_hover": "#664200",
        "success": "#4cc38a",
        "success_hover": "#63d39b",
        "success_text": "#000000",
        "success_soft": "#23392f",
        "success_soft_hover": "#2d4a3d",
        "success_soft_text": "#8be0b6",
        "positive_text": "#8be0b6",
        "danger": "#b23a3e",
        "danger_hover": "#c44a4f",
        "danger_text": "#ffffff",
        "danger_soft_text": "#ff9aa8",
        "gold": "#f7920f",
        "gold_hover": "#f9a53d",
        "gold_text": "#1f0b01",
        "input_bg": "#0b0b0d",
        "input_border": "#30303a",
        "tree_bg": "#0b0b0d",
        "tree_fg": "#e8e8ef",
        "tree_head_bg": "#1a1a1f",
        "tree_head_fg": "#d2d2dc",
        "tree_head_hover": "#26262e",
        "tree_sel_bg": "#5c3a00",
        "tree_sel_fg": "#ffffff",
        "hot_bg": "#1f3a31", "hot_fg": "#82e3b8",
        "good_bg": "#252e4a", "good_fg": "#aac4ff",
        "bad_bg": "#42232d", "bad_fg": "#ff9eab",
        "photo_bg": "#08080a",
        "picker_bg": "#141417",
        "progress": "#f7920f",
        "progress_bg": "#24242a",
        "scrollbar": "#3b3b46",
        "scrollbar_hover": "#545460",
        "rowheight": 31,
    },
    "aoi": {
        "name": "Aoi",
        "key": "aoi",
        "bg": "#f7edf4",
        "rail": "#eaf5ff",
        "sidebar": "#fff5fa",
        "surface": "#ffffff",
        "surface2": "#e4f1ff",
        "card": "#fff7fb",
        "card_hover": "#d3e8ff",
        "border": "#bcd9f4",
        "border_soft": "#ecd8e6",
        "text": "#223247",
        "muted": "#52647c",
        "subtle": "#7a8aa0",
        "accent": "#1f7ad4",
        "accent_hover": "#3894ec",
        "accent_text": "#ffffff",
        "accent_soft": "#e1f0ff",
        "tab_selected": "#1f7ad4",
        "tab_selected_hover": "#3894ec",
        "success": "#22a39b",
        "success_hover": "#2ab5ac",
        "success_text": "#000000",
        "success_soft": "#dff5f4",
        "success_soft_hover": "#c9eeeb",
        "success_soft_text": "#146b66",
        "positive_text": "#117d75",
        "danger": "#d9587a",
        "danger_hover": "#e66b8b",
        "danger_text": "#ffffff",
        "danger_soft_text": "#b23a5c",
        "gold": "#f08bb8",
        "gold_hover": "#e876a8",
        "gold_text": "#3d1428",
        "input_bg": "#ffffff",
        "input_border": "#b9d8f3",
        "tree_bg": "#ffffff",
        "tree_fg": "#26364b",
        "tree_head_bg": "#e1f0ff",
        "tree_head_fg": "#27476b",
        "tree_head_hover": "#cce4ff",
        "tree_sel_bg": "#1f7ad4",
        "tree_sel_fg": "#ffffff",
        "hot_bg": "#def6ef", "hot_fg": "#14705d",
        "good_bg": "#e3f1ff", "good_fg": "#1d5c9c",
        "bad_bg": "#ffe1eb", "bad_fg": "#ad3457",
        "photo_bg": "#e8f4ff",
        "picker_bg": "#ffffff",
        "progress": "#1f7ad4",
        "progress_bg": "#d8eafb",
        "scrollbar": "#b9d5ee",
        "scrollbar_hover": "#9cc3e6",
        "rowheight": 31,
    },
    "classic": {
        "name": "Классический",
        "key": "classic",
        "bg": "#242424",
        "rail": "#2b2b2b",
        "sidebar": "#2b2b2b",
        "surface": "#2b2b2b",
        "surface2": "#3a3f4b",
        "card": "#2b2b2b",
        "card_hover": "#4a5262",
        "border": "#3a3f4b",
        "border_soft": "#3a3a3a",
        "text": "#DCE4EE",
        "muted": "#9a9a9a",
        "subtle": "#8a8a8a",
        "accent": "#1F6AA5",
        "accent_hover": "#144870",
        "accent_text": "#DCE4EE",
        "accent_soft": "#2f4a6b",
        "tab_selected": "#1F6AA5",
        "tab_selected_hover": "#144870",
        "success": "#2e5d34",
        "success_hover": "#3a7342",
        "success_text": "#DCE4EE",
        "success_soft": "#2e5d34",
        "success_soft_hover": "#3a7342",
        "success_soft_text": "#DCE4EE",
        "positive_text": "#7ee2a8",
        "danger": "#5a2d2d",
        "danger_hover": "#6e3a3a",
        "danger_text": "#DCE4EE",
        "danger_soft_text": "#ff9d9d",
        "gold": "#6b5a1e",
        "gold_hover": "#857227",
        "gold_text": "#DCE4EE",
        "input_bg": "#242424",
        "input_border": "#3a3a3a",
        "tree_bg": "#242424",
        "tree_fg": "#d8d8d8",
        "tree_head_bg": "#2f2f2f",
        "tree_head_fg": "#ffffff",
        "tree_head_hover": "#3a3a3a",
        "tree_sel_bg": "#1f5f8b",
        "tree_sel_fg": "#ffffff",
        "hot_bg": "#173a2b", "hot_fg": "#7ee2a8",
        "good_bg": "#1e2b3a", "good_fg": "#9fc8ff",
        "bad_bg": "#3a1b1b", "bad_fg": "#ff9d9d",
        "photo_bg": "#1c1c1c",
        "picker_bg": "#242424",
        "progress": "#4f9cf9",
        "progress_bg": "#2b2b2b",
        "scrollbar": "#4a4a4a",
        "scrollbar_hover": "#5a5a5a",
        "rowheight": 27,
    },
}
THEME_ORDER = ["modern", "classic", "aoi"]
THEME_LABELS = {key: THEMES[key]["name"] for key in THEME_ORDER}
THEME_LABEL_TO_KEY = {label: key for key, label in THEME_LABELS.items()}


class _PopupSelect(ctk.CTkButton):
    """Кнопка-выпадашка с собственной сеткой значений (без нативного меню Tk).

    Надёжно работает для длинных списков (например, годы выпуска):
    один клик открывает сетку, выбор — кликом, закрытие — клик мимо/Esc.
    """

    def __init__(self, master, values, variable, palette_getter,
                 cols=4, item_width=64, item_height=28, font_size=11,
                 **kwargs):
        self._values = list(values)
        self._variable = variable
        self._palette_getter = palette_getter
        self._cols = cols
        self._item_width = item_width
        self._item_height = item_height
        self._font_size = font_size
        self._popup = None
        self._root_bind_id = None
        self._root_esc_bind_id = None
        self._var_trace = self._variable.trace_add("write", self._sync_text)
        super().__init__(master, text=self._text_value(),
                         command=self._toggle, **kwargs)

    def _text_value(self) -> str:
        return f"{self._variable.get()} ▾"

    def _sync_text(self, *_args):
        try:
            self.configure(text=self._text_value())
        except Exception:
            pass

    def _toggle(self):
        if self._popup is not None:
            self.close_popup()
        else:
            self._open_popup()

    def _open_popup(self):
        p = self._palette_getter()
        root = self.winfo_toplevel()
        # это слой внутри главного окна, а не отдельное окно ОС:
        # при переключении в другое приложение уходит вместе с программой
        top = ctk.CTkFrame(root, fg_color=p["border"], corner_radius=12)
        inner = ctk.CTkFrame(top, fg_color=p["picker_bg"], corner_radius=12)
        inner.pack(padx=1, pady=1)
        cols = self._cols
        current = self._variable.get()
        for i, val in enumerate(self._values):
            r, c = divmod(i, cols)
            selected = val == current
            btn = ctk.CTkButton(
                inner, text=val, width=self._item_width,
                height=self._item_height, corner_radius=8,
                fg_color=p["accent"] if selected else p["surface2"],
                hover_color=p["accent_hover"] if selected else p["card_hover"],
                text_color=p["accent_text"] if selected else p["text"],
                font=ctk.CTkFont(size=self._font_size,
                                 weight="bold" if selected else "normal"),
                command=lambda v=val: self._pick(v))
            btn.grid(row=r, column=c, padx=3, pady=3, sticky="ew")
        for c in range(cols):
            inner.grid_columnconfigure(c, weight=1)
        top.update_idletasks()
        w = inner.winfo_reqwidth() + 8
        h = inner.winfo_reqheight() + 8
        rx0, ry0 = root.winfo_rootx(), root.winfo_rooty()
        rw, rh = max(root.winfo_width(), w), max(root.winfo_height(), h)
        x = self.winfo_rootx() - rx0
        y = self.winfo_rooty() - ry0 + self.winfo_height() + 3
        if x + w > rw - 4:
            x = max(4, rw - w - 4)
        if y + h > rh - 4:
            y_above = self.winfo_rooty() - ry0 - h - 3
            y = y_above if y_above >= 4 else max(4, rh - h - 4)
        top.place(x=x, y=y)
        top.lift()
        self._popup = top
        self._root_bind_id = root.bind(
            "<Button-1>", self._main_click, add="+")
        self._root_esc_bind_id = root.bind(
            "<Escape>", lambda *_args: self.close_popup(), add="+")

    def _main_click(self, event):
        """Клик по основному окну: закрыть попап, если клик не по кнопке."""
        top = self._popup
        if top is None:
            return
        try:
            path = str(event.widget)
        except Exception:
            path = ""
        my = str(self)
        tp = str(top)
        if path == my or path.startswith(my + "."):
            return  # повторный клик по самой кнопке закроет её command
        if path == tp or path.startswith(tp + "."):
            return  # клик внутри списка — пусть сработает кнопка варианта
        self.close_popup()

    def _pick(self, value):
        self._variable.set(value)
        self.close_popup()

    def _click_outside(self, event):
        top = self._popup
        if top is None:
            return
        px, py = top.winfo_rootx(), top.winfo_rooty()
        if not (px <= event.x_root <= px + top.winfo_width()
                and py <= event.y_root <= py + top.winfo_height()):
            self.close_popup()

    def close_popup(self):
        top = self._popup
        self._popup = None
        root = None
        try:
            root = self.winfo_toplevel()
        except Exception:
            pass
        if root is not None:
            for attr, seq in (("_root_bind_id", "<Button-1>"),
                              ("_root_esc_bind_id", "<Escape>")):
                bid = getattr(self, attr, None)
                if bid:
                    try:
                        root.unbind(seq, bid)
                    except Exception:
                        pass
                    setattr(self, attr, None)
        if top is not None:
            try:
                top.destroy()
            except Exception:
                pass

    def destroy(self):
        try:
            self._variable.trace_remove("write", self._var_trace)
        except Exception:
            pass
        self.close_popup()
        super().destroy()


class _CityPicker(ctk.CTkFrame):
    """Поле города с кнопкой-стрелкой и широкой сеткой городов (как у везде)."""

    def __init__(self, master, variable, palette_getter, values, **kwargs):
        p = palette_getter()
        super().__init__(master, fg_color="transparent", **kwargs)
        self._variable = variable
        self._palette_getter = palette_getter
        self._all_values = list(values)
        self._values = list(values)
        self._popup = None
        self._root_bind_id = None
        self._root_esc_bind_id = None
        self._multi_popup = None
        self._multi_root_bind_id = None
        self._multi_root_esc_bind_id = None
        self._multi_selected: set[str] = set()
        self._multi_btns: dict = {}
        self.entry = ctk.CTkEntry(
            self, textvariable=variable, height=34, corner_radius=12,
            border_width=1, fg_color=p["input_bg"],
            border_color=p["input_border"], text_color=p["text"],
            placeholder_text="Начни вводить город",
            placeholder_text_color=p["subtle"],
            font=ctk.CTkFont(size=13))
        self.entry.pack(side="left", fill="x", expand=True)
        self.btn = ctk.CTkButton(
            self, text="▾", width=38, height=34, corner_radius=12,
            fg_color=p["surface2"], hover_color=p["card_hover"],
            text_color=p["text"], font=ctk.CTkFont(size=13),
            command=self._toggle)
        self.btn.pack(side="left", padx=(6, 0))
        self.multi_btn = ctk.CTkButton(
            self, text="🌍", width=36, height=34, corner_radius=12,
            fg_color=p["surface2"], hover_color=p["card_hover"],
            text_color=p["text"], font=ctk.CTkFont(size=13),
            command=self._toggle_multi)
        self.multi_btn.pack(side="left", padx=(4, 0))

    def bind_input(self, sequence, func):
        self.entry.bind(sequence, func)

    def _toggle(self):
        if self._popup is not None:
            self.close_popup()
        else:
            self.close_multi_popup()
            self._open_popup()

    def _toggle_multi(self):
        if self._multi_popup is not None:
            self.close_multi_popup()
        else:
            self.close_popup()
            self._open_multi_popup()

    def _current_cities(self) -> list[str]:
        raw = (self._variable.get() or "").replace(";", ",")
        out: list[str] = []
        for part in raw.split(","):
            name = part.strip()
            if name and name not in out:
                out.append(name)
        return out

    def set_filter(self, text: str):
        """Отфильтровать список городов по введённому тексту."""
        raw = text or ""
        # при вводе нескольких городов через запятую фильтруем по последнему
        if "," in raw or ";" in raw:
            raw = raw.replace(";", ",").split(",")[-1]
        q = raw.strip().lower()
        if not q:
            matches = list(self._all_values)
        else:
            matches = [c for c in self._all_values if q in c.lower()]
            if not matches:
                raw = raw.strip()
                matches = [raw] if raw else []
        self._values = matches
        if self._popup is not None:
            self.close_popup()
            self._open_popup()

    def _open_popup(self):
        values = self._values
        if not values:
            return
        p = self._palette_getter()
        root = self.winfo_toplevel()
        cols = 3
        btn_w, btn_h = 200, 28
        rows = (len(values) + cols - 1) // cols
        box_w = cols * (btn_w + 8) + 8
        box_h = min(rows * (btn_h + 6) + 8, 340)
        top = ctk.CTkFrame(root, fg_color=p["border"], corner_radius=14)
        inner = ctk.CTkScrollableFrame(
            top, fg_color=p["picker_bg"], corner_radius=12,
            width=box_w, height=box_h,
            scrollbar_button_color=p["scrollbar"],
            scrollbar_button_hover_color=p["scrollbar_hover"])
        inner.pack(padx=1, pady=1, fill="both", expand=True)
        current = self._variable.get()
        for i, val in enumerate(values):
            r, c = divmod(i, cols)
            selected = val == current
            btn = ctk.CTkButton(
                inner, text=val, width=btn_w, height=btn_h, corner_radius=8,
                fg_color=p["accent"] if selected else p["surface2"],
                hover_color=p["accent_hover"] if selected else p["card_hover"],
                text_color=p["accent_text"] if selected else p["text"],
                font=ctk.CTkFont(size=11,
                                 weight="bold" if selected else "normal"),
                command=lambda v=val: self._pick(v))
            btn.grid(row=r, column=c, padx=3, pady=2, sticky="ew")
        for c in range(cols):
            inner.grid_columnconfigure(c, weight=1)
        top.update_idletasks()
        w = box_w + 8
        h = box_h + 8
        rx0, ry0 = root.winfo_rootx(), root.winfo_rooty()
        rw, rh = max(root.winfo_width(), w), max(root.winfo_height(), h)
        x = self.winfo_rootx() - rx0
        y = self.winfo_rooty() - ry0 + self.winfo_height() + 3
        if x + w > rw - 4:
            x = max(4, rw - w - 4)
        if y + h > rh - 4:
            y_above = self.winfo_rooty() - ry0 - h - 3
            y = y_above if y_above >= 4 else max(4, rh - h - 4)
        top.place(x=x, y=y)
        top.lift()
        self._popup = top
        self._root_bind_id = root.bind(
            "<Button-1>", self._main_click, add="+")
        self._root_esc_bind_id = root.bind(
            "<Escape>", lambda *_args: self.close_popup(), add="+")
        try:
            self.entry.focus_set()
        except Exception:
            pass

    def _main_click(self, event):
        top = self._popup
        if top is None:
            return
        try:
            path = str(event.widget)
        except Exception:
            path = ""
        my = str(self)
        tp = str(top)
        if path == my or path.startswith(my + "."):
            return  # поле ввода или стрелка — работают сами
        if path == tp or path.startswith(tp + "."):
            return  # клик по варианту города
        self.close_popup()

    def _pick(self, value):
        self._variable.set(value)
        self.close_popup()

    def close_popup(self):
        top = self._popup
        self._popup = None
        root = None
        try:
            root = self.winfo_toplevel()
        except Exception:
            pass
        if root is not None:
            for attr, seq in (("_root_bind_id", "<Button-1>"),
                              ("_root_esc_bind_id", "<Escape>")):
                bid = getattr(self, attr, None)
                if bid:
                    try:
                        root.unbind(seq, bid)
                    except Exception:
                        pass
                    setattr(self, attr, None)
        if top is not None:
            try:
                top.destroy()
            except Exception:
                pass

    # ----------------------------------------------- выбор нескольких городов

    def _open_multi_popup(self):
        p = self._palette_getter()
        root = self.winfo_toplevel()
        values = list(self._all_values)
        selected = set(self._current_cities())
        if not selected:
            selected = {"Москва"}
        self._multi_selected = set(selected)
        cols = 3
        btn_w, btn_h = 200, 28
        rows = (len(values) + cols - 1) // cols
        box_w = cols * (btn_w + 8) + 8
        scroll_h = min(rows * (btn_h + 6) + 8, 300)
        top = ctk.CTkFrame(root, fg_color=p["border"], corner_radius=14)
        inner = ctk.CTkFrame(top, fg_color=p["picker_bg"], corner_radius=12)
        inner.pack(padx=1, pady=1, fill="both", expand=True)
        head = ctk.CTkFrame(inner, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 2))
        self._multi_count_lbl = ctk.CTkLabel(
            head, text=f"Города (выбрано: {len(selected)})", anchor="w",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=p["text"])
        self._multi_count_lbl.pack(side="left")
        ctk.CTkButton(
            head, text="Готово", width=82, height=26, corner_radius=8,
            fg_color=p["accent"], hover_color=p["accent_hover"],
            text_color=p["accent_text"],
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._apply_multi).pack(side="right")
        ctk.CTkButton(
            head, text="Сброс", width=64, height=26, corner_radius=8,
            fg_color=p["surface2"], hover_color=p["card_hover"],
            text_color=p["text"], font=ctk.CTkFont(size=11),
            command=self._clear_multi).pack(side="right", padx=(0, 4))
        scroll = ctk.CTkScrollableFrame(
            inner, fg_color=p["picker_bg"], corner_radius=12,
            width=box_w, height=scroll_h,
            scrollbar_button_color=p["scrollbar"],
            scrollbar_button_hover_color=p["scrollbar_hover"])
        scroll.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        self._multi_btns = {}

        def style(val, btn):
            on = val in self._multi_selected
            btn.configure(
                fg_color=p["accent"] if on else p["surface2"],
                hover_color=(p["accent_hover"] if on else p["card_hover"]),
                text_color=(p["accent_text"] if on else p["text"]),
                font=ctk.CTkFont(size=11,
                                 weight="bold" if on else "normal"))

        def toggle(val, btn):
            if val in self._multi_selected:
                self._multi_selected.discard(val)
            else:
                self._multi_selected.add(val)
            style(val, btn)
            try:
                self._multi_count_lbl.configure(
                    text=f"Города (выбрано: {len(self._multi_selected)})")
            except Exception:
                pass

        for i, val in enumerate(values):
            r, c = divmod(i, cols)
            btn = ctk.CTkButton(
                scroll, text=val, width=btn_w, height=btn_h,
                corner_radius=8, fg_color=p["surface2"],
                hover_color=p["card_hover"], text_color=p["text"],
                font=ctk.CTkFont(size=11))
            btn.configure(command=lambda v=val, b=btn: toggle(v, b))
            style(val, btn)
            btn.grid(row=r, column=c, padx=3, pady=2, sticky="ew")
            self._multi_btns[val] = btn
        for c in range(cols):
            scroll.grid_columnconfigure(c, weight=1)
        top.update_idletasks()
        w = box_w + 8
        h = scroll_h + 56
        rx0, ry0 = root.winfo_rootx(), root.winfo_rooty()
        rw, rh = max(root.winfo_width(), w), max(root.winfo_height(), h)
        x = self.winfo_rootx() - rx0
        y = self.winfo_rooty() - ry0 + self.winfo_height() + 3
        if x + w > rw - 4:
            x = max(4, rw - w - 4)
        if y + h > rh - 4:
            y_above = self.winfo_rooty() - ry0 - h - 3
            y = y_above if y_above >= 4 else max(4, rh - h - 4)
        top.place(x=x, y=y)
        top.lift()
        self._multi_popup = top
        self._multi_root_bind_id = root.bind(
            "<Button-1>", self._multi_main_click, add="+")
        self._multi_root_esc_bind_id = root.bind(
            "<Escape>", lambda *_args: self.close_multi_popup(), add="+")

    def _clear_multi(self):
        self._multi_selected.clear()
        for val, btn in getattr(self, "_multi_btns", {}).items():
            try:
                p = self._palette_getter()
                btn.configure(fg_color=p["surface2"],
                              hover_color=p["card_hover"],
                              text_color=p["text"],
                              font=ctk.CTkFont(size=11))
            except Exception:
                pass
        try:
            self._multi_count_lbl.configure(text="Города (выбрано: 0)")
        except Exception:
            pass

    def _apply_multi(self):
        selected = [c for c in self._all_values
                    if c in self._multi_selected]
        for c in self._current_cities():
            if c not in selected and c not in self._all_values:
                selected.append(c)
        if not selected:
            selected = self._current_cities() or ["Москва"]
        self._variable.set(", ".join(selected))
        self.close_multi_popup()

    def _multi_main_click(self, event):
        top = self._multi_popup
        if top is None:
            return
        try:
            path = str(event.widget)
        except Exception:
            path = ""
        my = str(self)
        tp = str(top)
        if path == my or path.startswith(my + "."):
            return
        if path == tp or path.startswith(tp + "."):
            return
        self.close_multi_popup()

    def close_multi_popup(self):
        top = self._multi_popup
        self._multi_popup = None
        root = None
        try:
            root = self.winfo_toplevel()
        except Exception:
            pass
        if root is not None:
            for attr, seq in (("_multi_root_bind_id", "<Button-1>"),
                              ("_multi_root_esc_bind_id", "<Escape>")):
                bid = getattr(self, attr, None)
                if bid:
                    try:
                        root.unbind(seq, bid)
                    except Exception:
                        pass
                    setattr(self, attr, None)
        if top is not None:
            try:
                top.destroy()
            except Exception:
                pass
        self._multi_btns = {}


class _NavTabs:
    """Простые вкладки без верхней панели: переключаются кнопками навигации."""

    def __init__(self, container, on_change=None, frame_kwargs=None):
        self.container = container
        self.on_change = on_change
        self.frame_kwargs = frame_kwargs or {}
        self.frames: dict = {}
        self.current: str | None = None

    def add(self, name: str):
        frame = ctk.CTkFrame(self.container, **self.frame_kwargs)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=1)
        self.frames[name] = frame
        if self.current is None:
            self.current = name
        else:
            frame.lower()
        return frame

    def tab(self, name: str):
        return self.frames[name]

    def get(self):
        return self.current

    def set(self, name: str):
        if name not in self.frames:
            return
        self.current = name
        self.frames[name].tkraise()
        if self.on_change:
            self.on_change(name)


_AOI_GIRL_SRC = None
_AOI_GIRL_TRIED = False


def _load_aoi_girl():
    """Загрузить картинку аниме-девушки для фона таблицы (тема Aoi)."""
    global _AOI_GIRL_SRC, _AOI_GIRL_TRIED
    if not _AOI_GIRL_TRIED:
        _AOI_GIRL_TRIED = True
        try:
            _AOI_GIRL_SRC = Image.open(AOI_GIRL_PATH).convert("RGBA")
        except Exception:
            _AOI_GIRL_SRC = None
    return _AOI_GIRL_SRC


class _AoiTree(tk.Canvas):
    """Таблица для светлой темы Aoi, нарисованная на Canvas.

    Сквозь строки виден фон с аниме-девушкой, а текст таблицы рисуется
    поверх неё. Поддерживает те же методы, что и ttk.Treeview в этом
    приложении: колонки, сортировку по клику на заголовок, выделение
    строк (в т.ч. Ctrl+клик), теги, прокрутку и контекстное меню.
    """

    def __init__(self, parent, palette, columns=(), selectmode="browse"):
        super().__init__(parent, bg=palette["tree_bg"],
                         highlightthickness=0, bd=0)
        self.palette = palette
        self.selectmode = selectmode
        self._header_h = 30
        self._row_h = int(palette.get("rowheight", 31))
        self._columns = list(columns)
        self._col_cfg = {
            c: {"width": 100, "anchor": "w", "stretch": False,
                "text": c, "command": ""}
            for c in self._columns
        }
        self._items: dict[str, dict] = {}
        self._order: list[str] = []
        self._selected: set[str] = set()
        self._anchor: str | None = None
        self._tags: dict[str, dict] = {}
        self._top_row = 0
        self._xoffset = 0
        self._total_w = 0
        self._col_x: list[tuple[str, int, int]] = []
        self._xscrollcommand = None
        self._yscrollcommand = None
        self._last_xfrac = None
        self._last_yfrac = None
        self._redraw_scheduled = False
        self._girl_photo = None
        self._girl_key = None
        self._fonts = {
            "cell": tkfont.Font(family="Segoe UI", size=10),
            "head": tkfont.Font(family="Segoe UI", size=10, weight="bold"),
        }
        self.bind("<Configure>", lambda *_args: self._schedule_redraw(),
                  add="+")
        self.bind("<Button-1>", self._on_click, add="+")
        self.bind("<MouseWheel>", self._on_wheel, add="+")
        self.bind("<Button-4>", lambda *_args: self._scroll_rows(-3), add="+")
        self.bind("<Button-5>", lambda *_args: self._scroll_rows(3), add="+")

    # ---- API, совместимый с используемыми методами ttk.Treeview ----
    def set_xscrollcommand(self, func):
        self._xscrollcommand = func
        self._last_xfrac = None
        self._update_scrollbars()

    def set_yscrollcommand(self, func):
        self._yscrollcommand = func
        self._last_yfrac = None
        self._update_scrollbars()

    def heading(self, col, text=None, command=None):
        cfg = self._col_cfg.setdefault(
            col, {"width": 100, "anchor": "w", "stretch": False,
                  "text": col, "command": ""})
        if text is not None:
            cfg["text"] = text
        if command is not None:
            cfg["command"] = command
        self._schedule_redraw()

    def column(self, col, width=None, anchor=None, stretch=None):
        cfg = self._col_cfg.setdefault(
            col, {"width": 100, "anchor": "w", "stretch": False,
                  "text": col, "command": ""})
        if width is not None:
            cfg["width"] = width
        if anchor is not None:
            cfg["anchor"] = anchor
        if stretch is not None:
            cfg["stretch"] = bool(stretch)
        self._schedule_redraw()
        return dict(cfg)

    def tag_configure(self, tag, background=None, foreground=None):
        cfg = self._tags.setdefault(tag, {})
        if background is not None:
            cfg["background"] = background
        if foreground is not None:
            cfg["foreground"] = foreground
        self._schedule_redraw()

    def insert(self, parent, index, iid=None, values=(), tags=()):
        if iid is None:
            n = len(self._order) + 1
            while f"I{n}" in self._items:
                n += 1
            iid = f"I{n}"
        iid = str(iid)
        if isinstance(values, dict):
            mapping = {c: values.get(c, "") for c in self._columns}
        else:
            vals = list(values or ())
            mapping = {c: (vals[i] if i < len(vals) else "")
                       for i, c in enumerate(self._columns)}
        item = {"values": mapping, "tags": tuple(tags or ())}
        if iid in self._items:
            self._items[iid] = item
        else:
            self._items[iid] = item
            if index in ("end", None, ""):
                self._order.append(iid)
            else:
                try:
                    self._order.insert(int(index), iid)
                except Exception:
                    self._order.append(iid)
        self._schedule_redraw()
        return iid

    def delete(self, *iids):
        if not iids:
            return
        changed = False
        for iid in iids:
            iid = str(iid)
            if iid in self._items:
                del self._items[iid]
                self._selected.discard(iid)
                try:
                    self._order.remove(iid)
                except ValueError:
                    pass
                changed = True
        if changed:
            if self._anchor not in self._items:
                self._anchor = None
            self._schedule_redraw()

    def get_children(self):
        return tuple(self._order)

    def exists(self, iid):
        return str(iid) in self._items

    def set(self, iid, col, value):
        item = self._items.get(str(iid))
        if item is None:
            return
        item["values"][col] = value
        self._schedule_redraw()

    def selection(self):
        return tuple(i for i in self._order if i in self._selected)

    def identify_row(self, y):
        try:
            y = int(y)
        except Exception:
            return ""
        if y < self._header_h:
            return ""
        idx = self._top_row + int((y - self._header_h) // self._row_h)
        if 0 <= idx < len(self._order):
            return self._order[idx]
        return ""

    # ---- прокрутка ----
    def xview(self, *args):
        w = max(1, self.winfo_width())
        total = max(1, self._total_w)
        if not args:
            if self._total_w <= w:
                return (0.0, 1.0)
            return (self._xoffset / total,
                    min(1.0, (self._xoffset + w) / total))
        cmd = args[0]
        if cmd == "moveto" and len(args) > 1:
            self._xoffset = int(float(args[1]) * total)
        elif cmd == "scroll" and len(args) > 1:
            amount = int(args[1])
            what = args[2] if len(args) > 2 else "units"
            step = int(w * 0.8) if what == "pages" else 48
            self._xoffset += amount * step
        self._xoffset = max(0, min(self._xoffset,
                                   max(0, self._total_w - w)))
        self._schedule_redraw()

    def yview(self, *args):
        h = max(1, self.winfo_height())
        vis = max(1, (max(1, h - self._header_h)) // self._row_h)
        n = len(self._order)
        if not args:
            if n <= vis:
                return (0.0, 1.0)
            return (self._top_row / n,
                    min(1.0, (self._top_row + vis) / n))
        cmd = args[0]
        if cmd == "moveto" and len(args) > 1:
            self._top_row = int(round(float(args[1]) * n))
        elif cmd == "scroll" and len(args) > 1:
            amount = int(args[1])
            what = args[2] if len(args) > 2 else "units"
            step = max(1, vis - 1) if what == "pages" else 1
            self._top_row += amount * step
        self._top_row = max(0, min(self._top_row, max(0, n - vis)))
        self._schedule_redraw()

    def xview_moveto(self, fraction):
        return self.xview("moveto", fraction)

    def xview_scroll(self, number, what):
        return self.xview("scroll", number, what)

    def yview_moveto(self, fraction):
        return self.yview("moveto", fraction)

    def yview_scroll(self, number, what):
        return self.yview("scroll", number, what)

    def _scroll_rows(self, delta: int):
        h = max(1, self.winfo_height())
        vis = max(1, (max(1, h - self._header_h)) // self._row_h)
        max_top = max(0, len(self._order) - vis)
        new_top = max(0, min(max_top, self._top_row + delta))
        if new_top != self._top_row:
            self._top_row = new_top
            self._schedule_redraw()
        return "break"

    def _on_wheel(self, event):
        if getattr(event, "delta", 0):
            step = -3 if event.delta > 0 else 3
            return self._scroll_rows(step)
        return "break"

    # ---- клики и выделение ----
    def _on_click(self, event):
        try:
            self.focus_set()
        except Exception:
            pass
        if event.y < self._header_h:
            col = self._col_at(event.x + self._xoffset)
            if col:
                cmd = self._col_cfg.get(col, {}).get("command")
                if callable(cmd):
                    try:
                        cmd()
                    except Exception:
                        pass
            return "break"
        idx = self._top_row + int((event.y - self._header_h) // self._row_h)
        if not (0 <= idx < len(self._order)):
            if self._selected:
                self._selected.clear()
                self._schedule_redraw()
                self._emit_select()
            return "break"
        iid = self._order[idx]
        ctrl = bool(getattr(event, "state", 0) & 0x0004)
        shift = bool(getattr(event, "state", 0) & 0x0001)
        changed = False
        if self.selectmode == "extended":
            if ctrl:
                if iid in self._selected:
                    self._selected.discard(iid)
                else:
                    self._selected.add(iid)
                self._anchor = iid
                changed = True
            elif shift and self._anchor in self._order:
                a = self._order.index(self._anchor)
                b = idx
                lo, hi = min(a, b), max(a, b)
                self._selected = set(self._order[lo:hi + 1])
                changed = True
            else:
                changed = self._selected != {iid}
                self._selected = {iid}
                self._anchor = iid
        else:
            changed = self._selected != {iid}
            self._selected = {iid}
            self._anchor = iid
        if changed:
            self._schedule_redraw()
            self._emit_select()

    def _emit_select(self):
        try:
            self.event_generate("<<TreeviewSelect>>")
        except Exception:
            pass

    def _col_at(self, abs_x):
        for col, x, w in self._col_x:
            if x <= abs_x < x + w:
                return col
        return None

    # ---- рисование ----
    def _schedule_redraw(self):
        if self._redraw_scheduled:
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self._redraw_scheduled = True
        try:
            self.after_idle(self._redraw)
        except Exception:
            self._redraw_scheduled = False

    def _layout_columns(self, w: int):
        cols = [c for c in self._columns if c in self._col_cfg]
        widths = [max(30, int(self._col_cfg[c].get("width", 100)))
                  for c in cols]
        total = sum(widths)
        stretch = [i for i, c in enumerate(cols)
                   if self._col_cfg[c].get("stretch")]
        if stretch and total < w:
            extra = w - total
            share, rem = divmod(extra, len(stretch))
            for j, i in enumerate(stretch):
                widths[i] += share + (1 if j < rem else 0)
            total = sum(widths)
        self._total_w = total
        self._xoffset = max(0, min(self._xoffset, max(0, total - w)))
        x = -self._xoffset
        self._col_x = []
        for c, cw in zip(cols, widths):
            self._col_x.append((c, x, cw))
            x += cw

    def _update_scrollbars(self):
        try:
            w = max(1, self.winfo_width())
            h = max(1, self.winfo_height())
        except Exception:
            return
        if self._xscrollcommand:
            if self._total_w <= w:
                frac = (0.0, 1.0)
            else:
                frac = (self._xoffset / max(1, self._total_w),
                        min(1.0,
                            (self._xoffset + w) / max(1, self._total_w)))
            if frac != self._last_xfrac:
                self._last_xfrac = frac
                try:
                    self._xscrollcommand(*frac)
                except Exception:
                    pass
        if self._yscrollcommand:
            n = len(self._order)
            vis = max(1, (max(1, h - self._header_h)) // self._row_h)
            if n <= vis:
                frac = (0.0, 1.0)
            else:
                frac = (self._top_row / n,
                        min(1.0, (self._top_row + vis) / n))
            if frac != self._last_yfrac:
                self._last_yfrac = frac
                try:
                    self._yscrollcommand(*frac)
                except Exception:
                    pass

    def _fit_text(self, text: str, font, max_w: int) -> str:
        if font.measure(text) <= max_w:
            return text
        ell = "…"
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid] + ell) <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return (text[:lo].rstrip() + ell) if lo > 0 else ell

    def _girl_photo_for(self, w: int, body_h: int):
        """Фон таблицы во всю ширину: официальные обои с Аой и окружением."""
        key = (w, body_h)
        if self._girl_key == key and self._girl_photo is not None:
            return self._girl_photo
        src = _load_aoi_girl()
        if src is None:
            return None
        sw, sh = src.size
        if sw <= 0 or sh <= 0:
            return None
        try:
            # закрываем всю область таблицы (cover), держим Аой по центру
            scale = max(w / sw, body_h / sh)
            nw = max(w, int(round(sw * scale)))
            nh = max(body_h, int(round(sh * scale)))
            img = src.resize((nw, nh), Image.LANCZOS)
            ax = int(nw * 0.5)    # Аой по центру широкой панорамы
            left = max(0, min(nw - w, ax - w // 2))
            top = max(0, min(nh - body_h, (nh - body_h) // 2))
            img = img.crop((left, top, left + w, top + body_h))
            img = img.convert("RGB")
            # слегка осветляем, чтобы текст таблицы оставался читаемым
            white = Image.new("RGB", (w, body_h), (255, 255, 255))
            img = Image.blend(white, img, 0.58)
            photo = ImageTk.PhotoImage(img)
        except Exception:
            return None
        self._girl_photo = photo
        self._girl_key = key
        return photo

    def _redraw(self):
        self._redraw_scheduled = False
        try:
            if not self.winfo_exists():
                return
            w = self.winfo_width()
            h = self.winfo_height()
        except Exception:
            return
        if w < 4 or h < 4:
            return
        self.delete("all")
        p = self.palette
        header_h = self._header_h
        row_h = self._row_h
        body_h = max(0, h - header_h)
        self.create_rectangle(0, 0, w, h, fill=p["tree_bg"], outline="")
        if body_h > 20:
            photo = self._girl_photo_for(w, body_h)
            if photo is not None:
                self.create_image(0, header_h, anchor="nw", image=photo)
        self._layout_columns(w)
        vis = max(1, body_h // row_h)
        max_top = max(0, len(self._order) - vis)
        if self._top_row > max_top:
            self._top_row = max_top
        first = self._top_row
        font = self._fonts["cell"]
        for idx in range(first, min(len(self._order), first + vis + 1)):
            iid = self._order[idx]
            item = self._items.get(iid)
            if item is None:
                continue
            y = header_h + (idx - self._top_row) * row_h
            if y >= h or y + row_h <= header_h:
                continue
            selected = iid in self._selected
            fg = p["tree_fg"]
            bg = None
            for tag in item.get("tags") or ():
                tc = self._tags.get(tag)
                if tc:
                    if tc.get("foreground"):
                        fg = tc["foreground"]
                    if tc.get("background"):
                        bg = tc["background"]
            if selected:
                self.create_rectangle(0, y, w, y + row_h,
                                      fill=p["tree_sel_bg"], outline="")
                fg = p["tree_sel_fg"]
            elif bg:
                self.create_rectangle(0, y, w, y + row_h, fill=bg,
                                      outline="", stipple="gray12")
            values = item["values"]
            for col, cx, cw in self._col_x:
                if cx + cw <= 0 or cx >= w:
                    continue
                cfg = self._col_cfg.get(col, {})
                txt = self._fit_text(str(values.get(col, "")), font,
                                     max(10, cw - 12))
                if cfg.get("anchor") == "center":
                    self.create_text(cx + cw / 2, y + row_h / 2,
                                     text=txt, fill=fg, font=font,
                                     anchor="center")
                else:
                    self.create_text(cx + 6, y + row_h / 2, text=txt,
                                     fill=fg, font=font, anchor="w")
        # шапка таблицы поверх фона
        self.create_rectangle(0, 0, w, header_h,
                              fill=p["tree_head_bg"], outline="")
        self.create_line(0, header_h - 1, w, header_h - 1,
                         fill=p["border"])
        head_font = self._fonts["head"]
        for col, cx, cw in self._col_x:
            if cx + cw <= 0 or cx >= w:
                continue
            cfg = self._col_cfg.get(col, {})
            txt = self._fit_text(str(cfg.get("text", col)), head_font,
                                 max(10, cw - 10))
            if cfg.get("anchor") == "center":
                self.create_text(cx + cw / 2, header_h / 2, text=txt,
                                 fill=p["tree_head_fg"], font=head_font,
                                 anchor="center")
            else:
                self.create_text(cx + 6, header_h / 2, text=txt,
                                 fill=p["tree_head_fg"], font=head_font,
                                 anchor="w")
        self._update_scrollbars()


class App(ctk.CTk):
    """Главное окно программы."""

    def __init__(self):
        super().__init__()
        ctk.set_default_color_theme("blue")
        self.theme_key = self._read_theme_pref()
        self.palette = THEMES[self.theme_key]
        ctk.set_appearance_mode("light" if self.theme_key in ("modern", "aoi")
                                else "dark")

        self.title(f"Avito Hunter {__version__} — поиск выгодных ноутбуков")
        if self.theme_key in ("modern", "aoi"):
            _w = max(1240, min(1740, self.winfo_screenwidth() - 80))
            _h = max(720, min(980, self.winfo_screenheight() - 80))
            self.geometry(f"{_w}x{_h}")
            self.minsize(1240, 720)
        else:
            self.geometry("1460x880")
            self.minsize(1150, 700)
        # иконка окна
        try:
            if os.path.exists(ICON_PATH):
                self._icon_img = ImageTk.PhotoImage(Image.open(ICON_PATH))
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

        self.client = AvitoClient()
        self.listings: list[Listing] = []
        self.stats: dict = {}
        self._q: queue.Queue = queue.Queue()
        self._search_thread = None
        self._cancel = threading.Event()
        self._enrich_cancel = threading.Event()
        self._enriching = False
        self._enrich_seq = 0
        self._resume = threading.Event()
        self._last_search_params = None
        self._photo_cache: dict[int, list] = {}   # id -> [PIL.Image]
        self._photo_index: dict[int, int] = {}
        self._current: Listing | None = None
        self._sort_col = "benefit"
        self._sort_rev = True
        self._searching = False
        self.favorites: dict[int, Listing] = {}
        self._update_info: dict | None = None

        self._init_vars()
        self._build_ui()
        self._load_config()
        self._update_model_choices()
        self._load_favorites()
        self._refresh_favorites()
        self.bind("<Unmap>", self._on_root_unmap)
        n = self._load_session_cookies()
        if n:
            self.lbl_status.configure(
                text=f"Куки сессии Авито загружены ({n} шт.) ✓ — готов к поиску.")
        self.after(120, self._poll_queue)
        # проверка обновлений идёт в фоне и не мешает работе
        self.after(1800, self._start_update_check)

    @staticmethod
    def _read_theme_pref() -> str:
        """Прочитать выбранное оформление из config.json (по умолчанию новое)."""
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg = json.load(f)
            key = cfg.get("theme")
            if key in THEMES:
                return key
        except (OSError, json.JSONDecodeError, TypeError):
            pass
        return "modern"

    def _load_session_cookies(self) -> int:
        """Загрузить куки сессии Авито из файла (если есть)."""
        if os.path.exists(COOKIES_PATH):
            return self.client.load_cookies(COOKIES_PATH)
        return 0

    # ------------------------------------------------------------- построение UI

    def _init_vars(self):
        """Переменные фильтров создаются один раз — переживают смену вида."""
        self.var_city = ctk.StringVar(value="Москва")
        self.var_brand = ctk.StringVar(value="Lenovo")
        self.var_series = ctk.StringVar(value="ThinkPad")
        self.var_model = ctk.StringVar(value="")
        self.var_pmin = ctk.StringVar(value="")
        self.var_pmax = ctk.StringVar(value="")
        self.var_dmin = ctk.StringVar(value="")
        self.var_dmax = ctk.StringVar(value="")
        self.var_diag_preset = ctk.StringVar(value=DIAG_PRESET_TOP)
        self.var_ymin = ctk.StringVar(value="любой")
        self.var_ymax = ctk.StringVar(value="любой")
        self.var_ram = ctk.StringVar(value="Любая")
        self.var_pages = ctk.StringVar(value="3")
        self.var_private = ctk.BooleanVar(value=True)
        self.var_photos = ctk.BooleanVar(value=False)
        self.var_browser = ctk.BooleanVar(value=False)
        self.var_min_benefit = ctk.StringVar(value="от 3%")
        self.var_proxy = ctk.StringVar(value="")
        self.var_theme = ctk.StringVar(value=THEME_LABELS[self.theme_key])
        self._model_picker = None
        self._model_picker_values = []
        self._model_picker_bind_id = None
        self._model_picker_esc_bind_id = None
        self._popup_selects: list = []
        self._login_dialog = None
        self._count_labels = {}
        self.tree_all = self.tree_top = None
        self.btn_update = None

    def _build_ui(self):
        if self.theme_key == "classic":
            self._build_ui_classic()
        else:
            self._build_ui_modern()

    # ------------------------------------------------------- классический вид

    def _build_ui_classic(self):
        self.configure(fg_color=ctk.ThemeManager.theme["CTk"]["fg_color"])
        self.minsize(1150, 700)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ============ левая панель фильтров ============
        left = ctk.CTkScrollableFrame(self, width=330, label_text="🔎 Фильтры поиска")
        left.grid(row=0, column=0, sticky="nsw", padx=(10, 5), pady=10)

        def row(parent, text):
            ctk.CTkLabel(parent, text=text, anchor="w").pack(fill="x", padx=8, pady=(10, 2))

        row(left, "Город")
        self.city_box = ctk.CTkComboBox(left, values=ALL_CITIES,
                                        variable=self.var_city)
        self.city_box.pack(fill="x", padx=8)
        self.city_box.bind("<KeyRelease>", self._on_city_type)
        self.city_box.bind("<Return>", lambda *_args: self.start_search())
        ctk.CTkLabel(left, text="Начни печатать — список отфильтруется. "
                                "Можно вписать любой город или несколько "
                                "через запятую (Москва, Казань).",
                     anchor="w", font=ctk.CTkFont(size=11),
                     text_color="#8a8a8a", wraplength=290).pack(fill="x", padx=10, pady=(2, 0))

        row(left, "Бренд")
        brand_menu = ctk.CTkOptionMenu(left, values=BRANDS, variable=self.var_brand,
                                       command=self._on_brand_change)
        brand_menu.pack(fill="x", padx=8)
        self.brand_menu = brand_menu

        row(left, "Серия (например ThinkPad)")
        self.series_box = ctk.CTkComboBox(
            left, values=SERIES_BY_BRAND.get("Lenovo", ["Любая"]),
            variable=self.var_series, command=self._on_series_change)
        self.series_box.pack(fill="x", padx=8)

        row(left, "Модель (выбери из списка или впиши свою)")
        model_row = ctk.CTkFrame(left, fg_color="transparent")
        model_row.pack(fill="x", padx=8)
        self.model_entry = ctk.CTkEntry(model_row, textvariable=self.var_model,
                                        placeholder_text="Любой (все модели)")
        self.model_entry.pack(side="left", fill="x", expand=True)
        self.model_btn = ctk.CTkButton(model_row, text="▾", width=36,
                                       height=30, command=self._toggle_model_picker)
        self.model_btn.pack(side="left", padx=(4, 0))
        self._model_picker = None
        self._model_picker_values: list[str] = []

        row(left, "Цена, ₽ (от — до)")
        price_frame = ctk.CTkFrame(left, fg_color="transparent")
        price_frame.pack(fill="x", padx=8)
        ctk.CTkEntry(price_frame, textvariable=self.var_pmin, width=100,
                     placeholder_text="от, ₽").pack(side="left", padx=(0, 4))
        ctk.CTkEntry(price_frame, textvariable=self.var_pmax, width=100,
                     placeholder_text="до, ₽").pack(side="left", padx=4)

        row(left, "Диагональ экрана, дюйм (от — до)")
        diag_frame = ctk.CTkFrame(left, fg_color="transparent")
        diag_frame.pack(fill="x", padx=8)
        self.dmin_entry = ctk.CTkEntry(diag_frame, textvariable=self.var_dmin,
                                       width=100, placeholder_text="от, напр. 13.9")
        self.dmin_entry.pack(side="left", padx=(0, 4))
        self.dmax_entry = ctk.CTkEntry(diag_frame, textvariable=self.var_dmax,
                                       width=100, placeholder_text="до, напр. 14.1")
        self.dmax_entry.pack(side="left", padx=4)
        for ent in (self.dmin_entry, self.dmax_entry):
            ent.bind("<KeyRelease>", lambda *_args: self._reset_diag_preset_label())
        self.diag_menu = ctk.CTkOptionMenu(
            left, values=DIAG_PRESET_LABELS, variable=self.var_diag_preset,
            command=self._on_diag_preset, height=28,
            font=ctk.CTkFont(size=12))
        self.diag_menu.pack(fill="x", padx=8, pady=(4, 0))

        row(left, "Год выпуска (от — до)")
        year_frame = ctk.CTkFrame(left, fg_color="transparent")
        year_frame.pack(fill="x", padx=8)
        year_values = available_years()
        p_cls = self.palette
        for _var, _padx in ((self.var_ymin, (0, 4)), (self.var_ymax, (4, 0))):
            _sel = _PopupSelect(
                year_frame, values=year_values, variable=_var,
                palette_getter=lambda: self.palette,
                width=100, height=28, corner_radius=10,
                fg_color=p_cls["surface2"],
                hover_color=p_cls["card_hover"],
                text_color=p_cls["text"],
                font=ctk.CTkFont(size=12))
            _sel.pack(side="left", padx=_padx)
            self._popup_selects.append(_sel)

        row(left, "RAM, минимум (ГБ)")
        ctk.CTkOptionMenu(left, values=["Любая", "4", "8", "16", "32", "64"],
                          variable=self.var_ram).pack(fill="x", padx=8)

        row(left, "Страниц поиска (по 50 объявлений)")
        ctk.CTkOptionMenu(left, values=[str(i) for i in range(1, 31)],
                          variable=self.var_pages).pack(fill="x", padx=8)

        ctk.CTkCheckBox(left, text="Только частные продавцы",
                        variable=self.var_private).pack(anchor="w", padx=10, pady=(14, 0))
        ctk.CTkCheckBox(left, text="Только с фото",
                        variable=self.var_photos).pack(anchor="w", padx=10, pady=(4, 0))
        ctk.CTkCheckBox(left, text="Браузерный режим (если Авито блокирует)",
                        variable=self.var_browser).pack(anchor="w", padx=10, pady=(4, 0))

        ctk.CTkLabel(left, text="Прокси (обход блокировки IP)", anchor="w",
                     font=ctk.CTkFont(size=12)).pack(fill="x", padx=10, pady=(12, 0))
        ctk.CTkEntry(left, textvariable=self.var_proxy,
                     placeholder_text="http://хост:порт  или  socks5://хост:порт").pack(
            fill="x", padx=10, pady=(2, 0))
        ctk.CTkLabel(left, text="Пусто = без прокси", anchor="w",
                     font=ctk.CTkFont(size=11),
                     text_color="#8a8a8a").pack(fill="x", padx=10)

        self.btn_search = ctk.CTkButton(left, text="🔍 Поиск",
                                        height=44, font=ctk.CTkFont(size=15, weight="bold"),
                                        command=self.start_search)
        self.btn_search.pack(fill="x", padx=10, pady=(18, 6))

        self.btn_stop = ctk.CTkButton(left, text="⏹ Стоп", height=32,
                                      fg_color="#7a2d2d", hover_color="#934040",
                                      command=self.stop_search, state="disabled")
        self.btn_stop.pack(fill="x", padx=10, pady=(0, 4))

        ctk.CTkButton(left, text="📄 Экспорт (CSV / XLSX / HTML)", height=32,
                      fg_color="#3a3f4b", command=self.export_data).pack(
            fill="x", padx=10, pady=6)

        ctk.CTkButton(left, text="📐 Уточнить характеристики",
                      height=34, fg_color="#3a3f4b",
                      command=self.start_enrich_details).pack(
            fill="x", padx=10, pady=(0, 6))

        self.btn_login = ctk.CTkButton(
            left, text="👤 Войти в Авито (обновить сессию)", height=36,
            fg_color="#2e5d34", hover_color="#3a7342",
            command=self.start_browser_login)
        self.btn_login.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkLabel(left, text="Запросы идут с твоего аккаунта — "
                                "Авито не блокирует",
                     anchor="w", font=ctk.CTkFont(size=11),
                     text_color="#8a8a8a", wraplength=290).pack(fill="x", padx=10)

        ctk.CTkButton(left, text="🧹 Сбросить данные (для передачи другому)",
                      height=30, fg_color="#5a2d2d", hover_color="#6e3a3a",
                      command=self.reset_data).pack(fill="x", padx=10, pady=(8, 4))

        ctk.CTkButton(left, text="♻ Сбросить фильтры", height=30,
                      fg_color="#3a3f4b", command=self.reset_filters).pack(
            fill="x", padx=10, pady=(0, 4))

        ctk.CTkButton(left, text="❓ Как пользоваться", height=30,
                      fg_color="#3a3f4b", command=self.show_help).pack(
            fill="x", padx=10, pady=(0, 4))

        ctk.CTkLabel(left, text="Оформление", anchor="w",
                     font=ctk.CTkFont(size=12)).pack(fill="x", padx=10,
                                                      pady=(10, 2))
        ctk.CTkOptionMenu(left, values=list(THEME_LABELS.values()),
                          variable=self.var_theme,
                          command=self._on_theme_change).pack(fill="x", padx=10)

        self.lbl_stats = ctk.CTkLabel(left, text="", justify="left", anchor="w",
                                      wraplength=290)
        self.lbl_stats.pack(fill="x", padx=10, pady=10)

        # ============ правая часть ============
        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=0)

        self.tabs = ctk.CTkTabview(right)
        self.tabs.grid(row=0, column=0, sticky="nsew")
        self.tabs.add("Все объявления")
        self.tabs.add("🏆 Топ выгодных")

        self._count_labels = {}
        self.tree_all = self.tree_top = None
        for name in ("Все объявления", "🏆 Топ выгодных"):
            tab = self.tabs.tab(name)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
            tab.grid_rowconfigure(1, weight=0)
            tab.grid_rowconfigure(2, weight=0)
            tree = self._make_tree(tab)
            tree.grid(row=0, column=0, sticky="nsew")
            count_lbl = ctk.CTkLabel(tab, text="", anchor="w")
            if name == "Все объявления":
                self.tree_all = tree
                count_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))
            else:
                self.tree_top = tree
                # понятный переключатель «насколько дешевле рынка» для топа
                bar = ctk.CTkFrame(tab, fg_color="transparent")
                bar.grid(row=1, column=0, sticky="ew", pady=(6, 0))
                ctk.CTkLabel(bar, text="Показывать ноутбуки дешевле рынка минимум на:").pack(
                    side="left", padx=(2, 8))
                ctk.CTkOptionMenu(
                    bar, values=BENEFIT_CHOICES, variable=self.var_min_benefit,
                    width=140,
                    command=lambda _v: self._refresh_tables()).pack(side="left")
                ctk.CTkLabel(bar, text="(«дешевле рынка» = цена ниже средней "
                                        "по такой же модели)",
                             text_color="#8a8a8a").pack(side="left", padx=(8, 0))
                count_lbl.grid(row=2, column=0, sticky="w", pady=(2, 0))
            self._count_labels[name] = count_lbl

        # ============ вкладка «Избранное» ============
        self.tabs.add("⭐ Избранное")
        tab_fav = self.tabs.tab("⭐ Избранное")
        tab_fav.grid_columnconfigure(0, weight=1)
        tab_fav.grid_rowconfigure(0, weight=3)
        tab_fav.grid_rowconfigure(1, weight=0)
        tab_fav.grid_rowconfigure(2, weight=2)

        self.tree_fav = self._make_tree(tab_fav, selectmode="extended",
                                        on_select=self._on_fav_select,
                                        sortable=False)
        self.tree_fav.grid(row=0, column=0, sticky="nsew")

        fav_bar = ctk.CTkFrame(tab_fav, fg_color="transparent")
        fav_bar.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.lbl_fav_count = ctk.CTkLabel(
            fav_bar, text="⭐ Избранное — 0 шт.", anchor="w")
        self.lbl_fav_count.pack(side="left", padx=(2, 8))
        ctk.CTkButton(fav_bar, text="🗑 Убрать выбранные из избранного",
                      height=28, fg_color="#5a2d2d", hover_color="#6e3a3a",
                      command=self._remove_selected_favorites).pack(side="right")

        self.cmp_tree = ttk.Treeview(tab_fav, show="headings", height=10)
        self.cmp_tree.grid(row=2, column=0, sticky="nsew", pady=(6, 0))

        # ============ детальная карточка ============
        detail = ctk.CTkFrame(right, height=240)
        detail.grid(row=1, column=0, sticky="sew", pady=(8, 0))
        detail.grid_columnconfigure(1, weight=1)
        detail.grid_rowconfigure(0, weight=1)

        photo_frame = ctk.CTkFrame(detail, width=240, height=200, fg_color="#1c1c1c")
        photo_frame.grid(row=0, column=0, sticky="nsw", padx=10, pady=10)
        photo_frame.grid_propagate(False)
        self.lbl_photo = ctk.CTkLabel(photo_frame, text="🖼\nфото", width=220, height=180)
        self.lbl_photo.place(relx=0.5, rely=0.5, anchor="center")

        nav_frame = ctk.CTkFrame(photo_frame, fg_color="transparent")
        nav_frame.place(relx=0.5, rely=0.96, anchor="s")
        ctk.CTkButton(nav_frame, text="‹", width=34, height=26,
                      command=lambda: self._nav_photo(-1)).pack(side="left", padx=2)
        ctk.CTkButton(nav_frame, text="›", width=34, height=26,
                      command=lambda: self._nav_photo(1)).pack(side="left", padx=2)

        info_frame = ctk.CTkFrame(detail, fg_color="transparent")
        info_frame.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=10)
        info_frame.grid_columnconfigure(0, weight=1)
        info_frame.grid_rowconfigure(0, weight=1)

        self.txt_detail = ctk.CTkTextbox(info_frame, wrap="word", font=ctk.CTkFont(size=13))
        self.txt_detail.grid(row=0, column=0, sticky="nsew")
        self.txt_detail.configure(state="disabled")

        btns = ctk.CTkFrame(info_frame, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ctk.CTkButton(btns, text="↗ Открыть на Авито", height=32,
                      command=lambda: self._open_current()).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="🔗 Копировать ссылку", height=32,
                      fg_color="#3a3f4b",
                      command=lambda: self._copy_link()).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="📥 Характеристики с Авито", height=32,
                      fg_color="#3a3f4b",
                      command=self.fetch_current_details).pack(side="left", padx=(0, 8))
        self.btn_fav = ctk.CTkButton(btns, text="⭐ В избранное", height=32,
                                     fg_color="#6b5a1e", hover_color="#857227",
                                     command=self.toggle_current_favorite)
        self.btn_fav.pack(side="left")

        # ============ строка статуса ============
        status = ctk.CTkFrame(self, fg_color="transparent")
        status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))
        status.grid_columnconfigure(0, weight=1)
        self.lbl_status = ctk.CTkLabel(status, text="Готов к работе. Выбери фильтры и жми «Найти».",
                                       anchor="w")
        self.lbl_status.grid(row=0, column=0, sticky="ew")
        self.btn_resume = ctk.CTkButton(
            status, text="▶ Продолжить запросы", width=180, height=28,
            fg_color="#2e5d34", hover_color="#3a7342",
            command=self._on_resume_clicked, state="disabled")
        self.btn_resume.grid(row=0, column=1, padx=(8, 0))
        self.btn_update = ctk.CTkButton(
            status, text="", width=1, height=26,
            fg_color="#3a3f4b", hover_color="#4a4f5b",
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self._open_update_page)

        # ============ пульсирующая полоска внизу ============
        self.progress = ctk.CTkProgressBar(self, height=6, corner_radius=0,
                                           progress_color="#4f9cf9")
        self.progress.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.progress.set(0)

    # --------------------------------------------------------- современный вид

    def _ui_btn(self, parent, text, command=None, variant="secondary",
                height=34, size=13, bold=None, **kwargs):
        p = self.palette
        if variant == "primary":
            fg, hv, tc = p["accent"], p["accent_hover"], p["accent_text"]
        elif variant == "success":
            fg, hv, tc = p["success"], p["success_hover"], p["success_text"]
        elif variant == "success_soft":
            fg, hv, tc = (p["success_soft"], p["success_soft_hover"],
                          p["success_soft_text"])
        elif variant == "danger":
            fg, hv, tc = p["danger"], p["danger_hover"], p["danger_text"]
        elif variant == "danger_soft":
            fg, hv, tc = p["surface2"], p["card_hover"], p["danger_soft_text"]
        elif variant == "gold":
            fg, hv, tc = p["gold"], p["gold_hover"], p["gold_text"]
        elif variant == "ghost":
            fg, hv, tc = "transparent", p["surface2"], p["muted"]
        else:
            fg, hv, tc = p["surface2"], p["card_hover"], p["text"]
        if bold is None:
            bold = variant in ("primary",)
        radius = max(10, height // 2) if self.theme_key == "aoi" else 10
        opts = dict(
            text=text, command=command, height=height, corner_radius=radius,
            fg_color=fg, hover_color=hv, text_color=tc,
            font=ctk.CTkFont(size=size,
                             weight="bold" if bold else "normal"))
        opts.update(kwargs)
        return ctk.CTkButton(parent, **opts)

    def _ui_entry(self, parent, **kwargs):
        p = self.palette
        radius = 12 if self.theme_key == "aoi" else 10
        opts = dict(
            height=34, corner_radius=radius, border_width=1,
            fg_color=p["input_bg"], border_color=p["input_border"],
            text_color=p["text"], placeholder_text_color=p["subtle"],
            font=ctk.CTkFont(size=13))
        opts.update(kwargs)
        return ctk.CTkEntry(parent, **opts)

    def _ui_combo(self, parent, **kwargs):
        p = self.palette
        radius = 12 if self.theme_key == "aoi" else 10
        opts = dict(
            height=34, corner_radius=radius, border_width=1,
            fg_color=p["input_bg"], border_color=p["input_border"],
            button_color=p["surface2"], button_hover_color=p["card_hover"],
            text_color=p["text"], dropdown_fg_color=p["surface"],
            dropdown_hover_color=p["accent_soft"],
            dropdown_text_color=p["text"],
            font=ctk.CTkFont(size=13), dropdown_font=ctk.CTkFont(size=12))
        opts.update(kwargs)
        return ctk.CTkComboBox(parent, **opts)

    def _ui_option(self, parent, **kwargs):
        p = self.palette
        radius = 12 if self.theme_key == "aoi" else 10
        opts = dict(
            height=34, corner_radius=radius,
            fg_color=p["surface2"], button_color=p["surface2"],
            button_hover_color=p["card_hover"], text_color=p["text"],
            dropdown_fg_color=p["surface"],
            dropdown_hover_color=p["accent_soft"],
            dropdown_text_color=p["text"],
            font=ctk.CTkFont(size=12), dropdown_font=ctk.CTkFont(size=12))
        opts.update(kwargs)
        return ctk.CTkOptionMenu(parent, **opts)

    def _ui_check(self, parent, text, variable, **kwargs):
        p = self.palette
        opts = dict(
            text=text, variable=variable,
            font=ctk.CTkFont(size=12), text_color=p["text"],
            fg_color=p["accent"], hover_color=p["accent_hover"],
            border_color=p["input_border"], border_width=2,
            corner_radius=6, checkbox_width=20, checkbox_height=20,
            checkmark_color="#ffffff")
        opts.update(kwargs)
        return ctk.CTkCheckBox(parent, **opts)

    def _draw_aoi_background(self, event=None):
        """Нежный градиент «сакура → небо» для оформления Aoi."""
        canvas = getattr(self, "_aoi_bg_canvas", None)
        if canvas is None:
            return
        try:
            if not canvas.winfo_exists():
                return
            w = int(event.width) if event is not None else canvas.winfo_width()
            h = int(event.height) if event is not None else canvas.winfo_height()
            if w < 4 or h < 4:
                return
            if getattr(self, "_aoi_bg_size", None) == (w, h):
                return
            self._aoi_bg_size = (w, h)
            canvas.delete("all")
            top = (253, 232, 243)      # розовая сакура
            bottom = (216, 236, 255)   # светло-голубое небо
            bands = max(24, min(160, h // 8))
            for i in range(bands):
                t = i / max(1, bands - 1)
                r = int(top[0] + (bottom[0] - top[0]) * t)
                g = int(top[1] + (bottom[1] - top[1]) * t)
                b = int(top[2] + (bottom[2] - top[2]) * t)
                y0 = int(h * i / bands)
                y1 = int(h * (i + 1) / bands) + 1
                canvas.create_rectangle(
                    0, y0, w, y1, outline="",
                    fill=f"#{r:02x}{g:02x}{b:02x}")
            # мягкие лепестки/облака по углам, чтобы фон не был плоским
            for cx, cy, rx, ry, color in (
                (0.04, 0.10, 0.10, 0.10, "#fbd3e5"),
                (0.97, 0.08, 0.09, 0.09, "#d9edff"),
                (0.96, 0.92, 0.12, 0.12, "#fbd9e9"),
                (0.03, 0.94, 0.10, 0.10, "#dcefff"),
            ):
                x, y = w * cx, h * cy
                canvas.create_oval(
                    x - w * rx, y - h * ry, x + w * rx, y + h * ry,
                    outline="", fill=color)
        except Exception:
            pass

    def _build_ui_modern(self):
        p = self.palette
        self.configure(fg_color=p["bg"])
        self._aoi_bg_canvas = None
        self._aoi_bg_size = None
        if self.theme_key == "aoi":
            canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=p["bg"])
            canvas.place(x=0, y=0, relwidth=1, relheight=1)
            tk.Misc.lower(canvas)
            canvas.bind("<Configure>", self._draw_aoi_background)
            self._aoi_bg_canvas = canvas
            self.after_idle(self._draw_aoi_background)
        self.minsize(1240, 720)
        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(2, minsize=300)
        self.grid_rowconfigure(0, weight=1)

        # ============ компактная навигация над таблицей ============
        self._nav_buttons: dict = {}

        def style_nav(active_name):
            for n, b in self._nav_buttons.items():
                if n == active_name:
                    b.configure(fg_color=p["accent"],
                                hover_color=p["accent_hover"],
                                text_color=p["accent_text"])
                else:
                    b.configure(fg_color="transparent",
                                hover_color=p["surface2"],
                                text_color=p["muted"])

        right_wrap = ctk.CTkFrame(self, fg_color="transparent")
        right_wrap.grid(row=0, column=1, sticky="nsew", padx=(8, 0),
                        pady=12)
        right_wrap.grid_columnconfigure(0, weight=1)
        right_wrap.grid_rowconfigure(1, weight=1)

        nav_bar = ctk.CTkFrame(right_wrap, fg_color=p["rail"], height=46,
                               corner_radius=14, border_width=1,
                               border_color=p["border_soft"])
        nav_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        nav_bar.grid_propagate(False)

        is_aoi = self.theme_key == "aoi"
        logo = ctk.CTkFrame(nav_bar, width=28, height=28, corner_radius=14,
                            fg_color=p["gold"] if is_aoi else p["accent"])
        logo.pack(side="left", padx=(10, 7), pady=9)
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="🌸" if is_aoi else "💻",
                     font=ctk.CTkFont(size=13),
                     text_color=(p["gold_text"] if is_aoi
                                 else p["accent_text"])).place(
            relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(nav_bar, text="Avito Hunter", anchor="w",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=p["text"]).pack(side="left", padx=(0, 12))

        def nav_btn(name, icon, label, width=88):
            b = ctk.CTkButton(
                nav_bar, text=f"{icon}  {label}", width=width, height=32,
                corner_radius=16 if is_aoi else 10,
                fg_color="transparent",
                hover_color=p["surface2"], text_color=p["muted"],
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda n=name: self.tabs.set(n))
            b.pack(side="left", padx=3, pady=7)
            self._nav_buttons[name] = b

        nav_btn("Все объявления", "📋", "Все", 84)
        nav_btn("🏆 Топ выгодных", "🏆", "Топ", 84)
        nav_btn("⭐ Избранное", "⭐", "Избранное", 116)
        self.btn_update = ctk.CTkButton(
            nav_bar, text="", width=1, height=28,
            corner_radius=14 if is_aoi else 9,
            fg_color=p["accent_soft"], hover_color=p["card_hover"],
            text_color=p["accent"],
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self._open_update_page)

        main_container = ctk.CTkFrame(right_wrap, fg_color="transparent")
        main_container.grid(row=1, column=0, sticky="nsew")
        main_container.grid_columnconfigure(0, weight=1)
        main_container.grid_rowconfigure(0, weight=1)
        self.tabs = _NavTabs(
            main_container, on_change=style_nav,
            frame_kwargs=dict(fg_color=p["surface"], corner_radius=16,
                              border_width=1, border_color=p["border_soft"]))

        def tree_box(parent):
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.grid_columnconfigure(0, weight=1)
            box.grid_rowconfigure(0, weight=1)
            return box

        def attach_scroll(box, tree):
            tree.grid(row=0, column=0, sticky="nsew")
            if isinstance(tree, _AoiTree):
                # для Aoi — лёгкие ttk-полосы прокрутки (без вложенных
                # update_idletasks у CTkScrollbar при перерисовке Canvas)
                xsb = ttk.Scrollbar(
                    box, orient="horizontal", command=tree.xview,
                    style="Aoi.Horizontal.TScrollbar")
                xsb.grid(row=1, column=0, sticky="ew", pady=(2, 0))
                tree.set_xscrollcommand(xsb.set)
                ysb = ttk.Scrollbar(
                    box, orient="vertical", command=tree.yview,
                    style="Aoi.Vertical.TScrollbar")
                ysb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
                tree.set_yscrollcommand(ysb.set)
                return tree
            xsb = ctk.CTkScrollbar(
                box, orientation="horizontal", command=tree.xview,
                height=12, corner_radius=6, fg_color=p["surface"],
                button_color=p["scrollbar"],
                button_hover_color=p["scrollbar_hover"])
            xsb.grid(row=1, column=0, sticky="ew", pady=(2, 0))
            tree.configure(xscrollcommand=xsb.set)
            return tree

        # ============ панель фильтров (аккордеон) ============
        left = ctk.CTkScrollableFrame(
            self, width=320, corner_radius=16, fg_color=p["sidebar"],
            border_width=1, border_color=p["border_soft"],
            scrollbar_fg_color=p["sidebar"],
            scrollbar_button_color=p["scrollbar"],
            scrollbar_button_hover_color=p["scrollbar_hover"])
        left.grid(row=0, column=0, sticky="nsew", padx=(12, 0), pady=12)

        top_row = ctk.CTkFrame(left, fg_color="transparent")
        top_row.pack(fill="x", padx=10, pady=(10, 4))
        top_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top_row, text="⚙  Фильтры", anchor="w",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=p["text"]).grid(row=0, column=0, sticky="w")
        self._ui_option(top_row, values=list(THEME_LABELS.values()),
                        variable=self.var_theme,
                        command=self._on_theme_change, width=140,
                        height=28, font=ctk.CTkFont(size=10)).grid(
            row=0, column=1, sticky="e")

        self.btn_search = self._ui_btn(
            left, "🔍  Поиск", command=self.start_search,
            variant="primary", height=44, size=15, bold=True)
        self.btn_search.pack(fill="x", padx=8, pady=(6, 4))

        action_row = ctk.CTkFrame(left, fg_color="transparent")
        action_row.pack(fill="x", padx=8, pady=(0, 4))
        action_row.grid_columnconfigure(0, weight=1)
        action_row.grid_columnconfigure(1, weight=1)
        self.btn_stop = self._ui_btn(
            action_row, "⏹  Стоп", command=self.stop_search,
            variant="danger", height=32, size=11, state="disabled")
        self.btn_stop.grid(row=0, column=0, sticky="ew", padx=(0, 3))
        self.btn_export = self._ui_btn(
            action_row, "📄  Экспорт",
            command=self.export_data, variant="secondary",
            height=32, size=11)
        self.btn_export.grid(row=0, column=1, columnspan=1, sticky="ew",
                             padx=(3, 0))
        running = bool(self._searching or self._enriching)
        if running:
            self.btn_search.configure(state="disabled")
            self.btn_stop.configure(state="normal")
        self._set_stop_visible(running)

        self.btn_login = self._ui_btn(
            left, "👤  Войти в Авито (обновить сессию)",
            command=self.start_browser_login, variant="success_soft",
            height=36, size=12)
        self.btn_login.pack(fill="x", padx=8, pady=(4, 2))
        ctk.CTkLabel(left, text="Запросы идут с твоего аккаунта — "
                                "Авито не блокирует",
                     anchor="w", font=ctk.CTkFont(size=10),
                     text_color=p["subtle"], wraplength=270,
                     justify="left").pack(fill="x", padx=12)

        def acc_section(title, opened=True):
            wrap = ctk.CTkFrame(left, fg_color="transparent")
            wrap.pack(fill="x", padx=8, pady=(8, 0))
            header_btn = ctk.CTkButton(
                wrap, text=f"▾  {title}", anchor="w", height=32,
                corner_radius=9, fg_color=p["surface2"],
                hover_color=p["card_hover"], text_color=p["accent"],
                font=ctk.CTkFont(size=12, weight="bold"))
            header_btn.pack(fill="x")
            body = ctk.CTkFrame(wrap, fg_color=p["card"], corner_radius=10,
                                border_width=1, border_color=p["border_soft"])
            body.pack(fill="x", pady=(4, 0))
            state = {"open": True}

            def toggle():
                if state["open"]:
                    body.pack_forget()
                    header_btn.configure(text=f"▸  {title}")
                    state["open"] = False
                else:
                    body.pack(fill="x", pady=(4, 0))
                    header_btn.configure(text=f"▾  {title}")
                    state["open"] = True

            header_btn.configure(command=toggle)
            if not opened:
                toggle()
            return body

        def field(parent, text):
            ctk.CTkLabel(parent, text=text, anchor="w",
                         font=ctk.CTkFont(size=11),
                         text_color=p["muted"]).pack(
                fill="x", padx=10, pady=(7, 2))

        body1 = acc_section("Основное")
        field(body1, "Город")
        self.city_box = _CityPicker(
            body1, values=ALL_CITIES, variable=self.var_city,
            palette_getter=lambda: self.palette)
        self.city_box.pack(fill="x", padx=10)
        self.city_box.bind_input("<KeyRelease>", self._on_city_type)
        self.city_box.bind_input("<Return>", lambda *_args: self.start_search())
        ctk.CTkLabel(body1, text="Начни печатать — список отфильтруется. "
                                 "Можно вписать город или несколько через "
                                 "запятую; 🌍 — выбрать несколько.",
                     anchor="w", font=ctk.CTkFont(size=10),
                     text_color=p["subtle"], wraplength=260,
                     justify="left").pack(fill="x", padx=10, pady=(3, 0))

        field(body1, "Бренд")
        brand_menu = self._ui_option(body1, values=BRANDS,
                                     variable=self.var_brand,
                                     command=self._on_brand_change)
        brand_menu.pack(fill="x", padx=10)
        self.brand_menu = brand_menu

        field(body1, "Серия")
        self.series_box = self._ui_combo(
            body1, values=SERIES_BY_BRAND.get("Lenovo", ["Любая"]),
            variable=self.var_series, command=self._on_series_change)
        self.series_box.pack(fill="x", padx=10)

        field(body1, "Модель")
        model_row = ctk.CTkFrame(body1, fg_color="transparent")
        model_row.pack(fill="x", padx=10, pady=(0, 10))
        self.model_entry = self._ui_entry(
            model_row, textvariable=self.var_model,
            placeholder_text="Любой (все модели)")
        self.model_entry.pack(side="left", fill="x", expand=True)
        self.model_btn = self._ui_btn(
            model_row, "▾", command=self._toggle_model_picker,
            variant="secondary", width=36, height=34)
        self.model_btn.pack(side="left", padx=(6, 0))

        body2 = acc_section("Цена и экран")
        field(body2, "Цена, ₽ (от — до)")
        price_frame = ctk.CTkFrame(body2, fg_color="transparent")
        price_frame.pack(fill="x", padx=10)
        self._ui_entry(price_frame, textvariable=self.var_pmin, width=90,
                       placeholder_text="от, ₽").pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        self._ui_entry(price_frame, textvariable=self.var_pmax, width=90,
                       placeholder_text="до, ₽").pack(
            side="left", fill="x", expand=True, padx=(4, 0))

        field(body2, "Диагональ экрана, дюйм")
        diag_frame = ctk.CTkFrame(body2, fg_color="transparent")
        diag_frame.pack(fill="x", padx=10)
        self.dmin_entry = self._ui_entry(
            diag_frame, textvariable=self.var_dmin, width=90,
            placeholder_text="от, напр. 13.9")
        self.dmin_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.dmax_entry = self._ui_entry(
            diag_frame, textvariable=self.var_dmax, width=90,
            placeholder_text="до, напр. 14.1")
        self.dmax_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))
        for ent in (self.dmin_entry, self.dmax_entry):
            ent.bind("<KeyRelease>",
                     lambda *_args: self._reset_diag_preset_label())
        self.diag_menu = self._ui_option(
            body2, values=DIAG_PRESET_LABELS,
            variable=self.var_diag_preset,
            command=self._on_diag_preset, height=30,
            font=ctk.CTkFont(size=11))
        self.diag_menu.pack(fill="x", padx=10, pady=(5, 0))

        field(body2, "Год выпуска (от — до)")
        year_frame = ctk.CTkFrame(body2, fg_color="transparent")
        year_frame.pack(fill="x", padx=10)
        year_values = available_years()
        for _var, _padx in ((self.var_ymin, (0, 4)), (self.var_ymax, (4, 0))):
            _sel = _PopupSelect(
                year_frame, values=year_values, variable=_var,
                palette_getter=lambda: self.palette,
                width=90, height=30, corner_radius=10,
                fg_color=p["surface2"], hover_color=p["card_hover"],
                text_color=p["text"], font=ctk.CTkFont(size=11))
            _sel.pack(side="left", fill="x", expand=True, padx=_padx)
            self._popup_selects.append(_sel)

        mini_row = ctk.CTkFrame(body2, fg_color="transparent")
        mini_row.pack(fill="x", padx=10, pady=(7, 10))
        mini_row.grid_columnconfigure(0, weight=1)
        mini_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(mini_row, text="RAM, минимум", anchor="w",
                     font=ctk.CTkFont(size=11),
                     text_color=p["muted"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(mini_row, text="Страниц поиска", anchor="w",
                     font=ctk.CTkFont(size=11),
                     text_color=p["muted"]).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        self._ui_option(mini_row,
                        values=["Любая", "4", "8", "16", "32", "64"],
                        variable=self.var_ram).grid(
            row=1, column=0, sticky="ew", pady=(3, 0))
        self.pages_box = _PopupSelect(
            mini_row, values=[str(i) for i in range(1, 31)],
            variable=self.var_pages,
            palette_getter=lambda: self.palette,
            cols=6, item_width=62, item_height=30, font_size=12,
            width=90, height=34, corner_radius=10,
            fg_color=p["surface2"], hover_color=p["card_hover"],
            text_color=p["text"], font=ctk.CTkFont(size=12))
        self.pages_box.grid(row=1, column=1, sticky="ew",
                            padx=(8, 0), pady=(3, 0))
        self._popup_selects.append(self.pages_box)

        body3 = acc_section("Дополнительно")
        self._ui_check(body3, "Только частные продавцы",
                       self.var_private).pack(anchor="w", padx=10,
                                              pady=(8, 0))
        self._ui_check(body3, "Только с фото",
                       self.var_photos).pack(anchor="w", padx=10, pady=(4, 0))
        self._ui_check(body3, "Браузерный режим",
                       self.var_browser).pack(anchor="w", padx=10, pady=(4, 0))
        field(body3, "Прокси (обход блокировки IP)")
        self._ui_entry(
            body3, textvariable=self.var_proxy,
            placeholder_text="http://хост:порт  или  socks5://хост:порт").pack(
            fill="x", padx=10)
        ctk.CTkLabel(body3, text="Пусто = без прокси", anchor="w",
                     font=ctk.CTkFont(size=10),
                     text_color=p["subtle"]).pack(fill="x", padx=10,
                                                  pady=(3, 10))

        self._ui_btn(left, "📐  Уточнить характеристики",
                     command=self.start_enrich_details,
                     variant="secondary", height=34, size=12).pack(
            fill="x", padx=8, pady=(0, 6))

        bottom_row = ctk.CTkFrame(left, fg_color="transparent")
        bottom_row.pack(fill="x", padx=8, pady=(8, 4))
        bottom_row.grid_columnconfigure(0, weight=1)
        bottom_row.grid_columnconfigure(1, weight=1)
        self._ui_btn(left, "♻  Сбросить фильтры",
                     command=self.reset_filters, variant="secondary",
                     height=32, size=11).pack(fill="x", padx=8,
                                              pady=(10, 0))
        self._ui_btn(bottom_row, "🧹  Сбросить данные",
                     command=self.reset_data, variant="danger_soft",
                     height=32, size=11).grid(
            row=0, column=0, sticky="ew", padx=(0, 3))
        self._ui_btn(bottom_row, "❓  Как пользоваться",
                     command=self.show_help, variant="secondary",
                     height=32, size=11).grid(
            row=0, column=1, sticky="ew", padx=(3, 0))

        stats_box = ctk.CTkFrame(left, fg_color=p["accent_soft"],
                                 corner_radius=12)
        stats_box.pack(fill="x", padx=8, pady=(4, 12))
        self.lbl_stats = ctk.CTkLabel(stats_box, text="", justify="left",
                                      anchor="w", wraplength=270,
                                      font=ctk.CTkFont(size=11),
                                      text_color=p["text"])
        self.lbl_stats.pack(fill="x", padx=10, pady=8)

        # ============ страница «Все объявления» ============
        self._count_labels = {}
        page_all = self.tabs.add("Все объявления")
        page_all.grid_columnconfigure(0, weight=1)
        page_all.grid_rowconfigure(0, weight=0)
        page_all.grid_rowconfigure(1, weight=1)
        page_all.grid_rowconfigure(2, weight=0)
        bar = ctk.CTkFrame(page_all, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(6, 2))
        bar.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(bar, text="Все объявления", anchor="w",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=p["text"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(bar, text="клик по столбцу — сортировка",
                     font=ctk.CTkFont(size=10),
                     text_color=p["subtle"]).grid(row=0, column=1, sticky="e")
        box_all = tree_box(page_all)
        box_all.grid(row=1, column=0, sticky="nsew", padx=10)
        self.tree_all = attach_scroll(box_all, self._make_tree(box_all))
        lbl_all = ctk.CTkLabel(page_all, text="", anchor="w",
                               font=ctk.CTkFont(size=10),
                               text_color=p["muted"])
        lbl_all.grid(row=2, column=0, sticky="w", padx=12, pady=(2, 4))
        self._count_labels["Все объявления"] = lbl_all

        # ============ страница «Топ выгодных» ============
        page_top = self.tabs.add("🏆 Топ выгодных")
        page_top.grid_columnconfigure(0, weight=1)
        page_top.grid_rowconfigure(0, weight=0)
        page_top.grid_rowconfigure(1, weight=0)
        page_top.grid_rowconfigure(2, weight=1)
        page_top.grid_rowconfigure(3, weight=0)
        bar_top = ctk.CTkFrame(page_top, fg_color="transparent")
        bar_top.grid(row=0, column=0, sticky="ew", padx=12, pady=(6, 0))
        bar_top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(bar_top, text="🏆 Топ выгодных", anchor="w",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=p["text"]).grid(row=0, column=0, sticky="w")
        filt = ctk.CTkFrame(bar_top, fg_color="transparent")
        filt.grid(row=0, column=1, sticky="e")
        ctk.CTkLabel(filt, text="мин. выгода:", font=ctk.CTkFont(size=10),
                     text_color=p["muted"]).pack(side="left", padx=(0, 6))
        self._ui_option(filt, values=BENEFIT_CHOICES,
                        variable=self.var_min_benefit, width=130, height=28,
                        font=ctk.CTkFont(size=10),
                        command=lambda _v: self._refresh_tables()).pack(
            side="left")
        ctk.CTkLabel(page_top,
                     text="Цена ниже средней по такой же модели; при равной "
                          "выгоде выше — мощнее процессор и лучше экран.",
                     anchor="w", font=ctk.CTkFont(size=10),
                     text_color=p["subtle"], justify="left").grid(
            row=1, column=0, sticky="w", padx=12, pady=(0, 2))
        box_top = tree_box(page_top)
        box_top.grid(row=2, column=0, sticky="nsew", padx=10)
        self.tree_top = attach_scroll(box_top, self._make_tree(box_top))
        lbl_top = ctk.CTkLabel(page_top, text="", anchor="w",
                               font=ctk.CTkFont(size=10),
                               text_color=p["muted"])
        lbl_top.grid(row=3, column=0, sticky="w", padx=12, pady=(2, 4))
        self._count_labels["🏆 Топ выгодных"] = lbl_top

        # ============ страница «Избранное» ============
        page_fav = self.tabs.add("⭐ Избранное")
        page_fav.grid_columnconfigure(0, weight=1)
        page_fav.grid_rowconfigure(0, weight=0)
        page_fav.grid_rowconfigure(1, weight=3)
        page_fav.grid_rowconfigure(2, weight=0)
        page_fav.grid_rowconfigure(3, weight=2)
        bar_fav = ctk.CTkFrame(page_fav, fg_color="transparent")
        bar_fav.grid(row=0, column=0, sticky="ew", padx=12, pady=(6, 2))
        self.lbl_fav_count = ctk.CTkLabel(
            bar_fav, text="⭐ Избранное — 0 шт.", anchor="w",
            justify="left", wraplength=380,
            font=ctk.CTkFont(size=11), text_color=p["muted"])
        self.lbl_fav_count.pack(side="left", padx=(0, 8))
        self._ui_btn(bar_fav, "🗑  Убрать выбранные",
                     command=self._remove_selected_favorites,
                     variant="danger", height=28, size=10).pack(side="right")
        fav_box = tree_box(page_fav)
        fav_box.grid(row=1, column=0, sticky="nsew", padx=10)
        self.tree_fav = attach_scroll(
            fav_box,
            self._make_tree(fav_box, selectmode="extended",
                            on_select=self._on_fav_select, sortable=False))
        ctk.CTkLabel(page_fav, text="Сравнение выбранных",
                     anchor="w", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=p["accent"]).grid(
            row=2, column=0, sticky="w", padx=12, pady=(6, 0))
        cmp_box = tree_box(page_fav)
        cmp_box.grid(row=3, column=0, sticky="nsew", padx=10, pady=(0, 8))
        self.cmp_tree = ttk.Treeview(cmp_box, show="headings", height=8)
        attach_scroll(cmp_box, self.cmp_tree)

        # ============ инспектор объявления (справа) ============
        inspector = ctk.CTkFrame(self, width=300, fg_color=p["surface"],
                                 corner_radius=16, border_width=1,
                                 border_color=p["border_soft"])
        inspector.grid(row=0, column=2, sticky="nsew", padx=(8, 12),
                       pady=12)
        inspector.pack_propagate(False)

        ctk.CTkLabel(inspector, text="КАРТОЧКА ОБЪЯВЛЕНИЯ", anchor="w",
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=p["accent"]).pack(fill="x", padx=12,
                                                  pady=(12, 6))
        photo_frame = ctk.CTkFrame(inspector, fg_color=p["photo_bg"],
                                   corner_radius=14, height=196)
        photo_frame.pack(fill="x", padx=12)
        photo_frame.pack_propagate(False)
        self.lbl_photo = ctk.CTkLabel(photo_frame, text="🖼\nфото",
                                      width=248, height=150,
                                      text_color=p["subtle"],
                                      font=ctk.CTkFont(size=14))
        self.lbl_photo.place(relx=0.5, rely=0.42, anchor="center")
        nav_frame = ctk.CTkFrame(photo_frame, fg_color="transparent")
        nav_frame.place(relx=0.5, rely=0.96, anchor="s")
        self._ui_btn(nav_frame, "‹", command=lambda: self._nav_photo(-1),
                     variant="secondary", width=36, height=26,
                     size=14).pack(side="left", padx=2)
        self._ui_btn(nav_frame, "›", command=lambda: self._nav_photo(1),
                     variant="secondary", width=36, height=26,
                     size=14).pack(side="left", padx=2)

        btns = ctk.CTkFrame(inspector, fg_color="transparent")
        btns.pack(side="bottom", fill="x", padx=12, pady=(0, 12))
        self._ui_btn(btns, "↗  Открыть на Авито",
                     command=lambda: self._open_current(),
                     variant="primary", height=34, size=12).pack(
            fill="x", pady=(0, 4))
        self._ui_btn(btns, "🔗  Копировать ссылку",
                     command=lambda: self._copy_link(),
                     variant="secondary", height=32, size=12).pack(
            fill="x", pady=(0, 4))
        self._ui_btn(btns, "📥  Характеристики с Авито",
                     command=self.fetch_current_details,
                     variant="secondary", height=32, size=12).pack(
            fill="x", pady=(0, 4))
        self.btn_fav = self._ui_btn(
            btns, "⭐  В избранное",
            command=self.toggle_current_favorite,
            variant="gold", height=34, size=12)
        self.btn_fav.pack(fill="x")

        self.txt_detail = ctk.CTkTextbox(
            inspector, wrap="word", font=ctk.CTkFont(size=12),
            fg_color=p["input_bg"], border_width=1,
            border_color=p["border_soft"], corner_radius=12,
            text_color=p["text"],
            scrollbar_button_color=p["scrollbar"],
            scrollbar_button_hover_color=p["scrollbar_hover"])
        self.txt_detail.pack(fill="both", expand=True, padx=12,
                             pady=(10, 8))
        self.txt_detail.configure(state="disabled")

        # ============ строка статуса + прогресс ============
        status = ctk.CTkFrame(self, fg_color=p["surface"], corner_radius=14,
                              border_width=1, border_color=p["border_soft"])
        status.grid(row=1, column=0, columnspan=3, sticky="ew",
                    padx=(12, 12), pady=(0, 12))
        status.grid_columnconfigure(0, weight=1)
        self.lbl_status = ctk.CTkLabel(
            status, text="Готов к работе — выбери фильтры и нажми «🔍 Поиск».",
            anchor="w", font=ctk.CTkFont(size=12), text_color=p["muted"])
        self.lbl_status.grid(row=0, column=0, sticky="ew", padx=14,
                             pady=(8, 4))
        self.btn_resume = self._ui_btn(
            status, "▶  Продолжить запросы",
            command=self._on_resume_clicked, variant="success",
            width=180, height=30, size=12, state="disabled",
            text_color="#000000", text_color_disabled="#000000")
        self.btn_resume.grid(row=0, column=1, padx=(8, 12), pady=(6, 4))
        self.progress = ctk.CTkProgressBar(
            status, height=4, corner_radius=2, fg_color=p["progress_bg"],
            progress_color=p["progress"])
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew",
                           padx=14, pady=(0, 8))
        self.progress.set(0)
        style_nav(self.tabs.get())

    def _make_tree(self, parent, selectmode="browse", on_select=None,
                   sortable=True) -> tk.Widget:
        p = self.palette
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background=p["tree_bg"],
                        fieldbackground=p["tree_bg"], foreground=p["tree_fg"],
                        borderwidth=0, rowheight=p.get("rowheight", 27),
                        font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background=p["tree_head_bg"],
                        foreground=p["tree_head_fg"], relief="flat",
                        font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", p["tree_sel_bg"])],
                  foreground=[("selected", p["tree_sel_fg"])])
        style.map("Treeview.Heading",
                  background=[("active", p.get("tree_head_hover",
                                               p["tree_head_bg"]))])
        for orient in ("Horizontal", "Vertical"):
            style.configure(
                f"Aoi.{orient}.TScrollbar",
                troughcolor=p["surface"], background=p["scrollbar"],
                bordercolor=p["surface"], darkcolor=p["scrollbar"],
                lightcolor=p["scrollbar"], arrowcolor=p["text"],
                borderwidth=0, relief="flat", arrowsize=11)
            style.map(
                f"Aoi.{orient}.TScrollbar",
                background=[("active", p["scrollbar_hover"]),
                            ("pressed", p["scrollbar_hover"])],
                arrowcolor=[("active", p["accent"])])

        headers = {
            "benefit": ("Выгода", 80), "price": ("Цена ₽", 90),
            "model": ("Модель", 130), "year": ("Год", 48),
            "title": ("Название", 260), "diag": ("Экран", 110), "ram": ("RAM", 60),
            "cpu": ("Процессор", 145), "gpu": ("Видеокарта", 115),
            "storage": ("SSD", 70), "seller": ("Продавец", 140),
            "date": ("Дата", 100),
        }
        if self.theme_key == "aoi":
            tree = _AoiTree(parent, p, columns=TREE_COLUMNS,
                            selectmode=selectmode)
        else:
            tree = ttk.Treeview(parent, columns=TREE_COLUMNS,
                                show="headings", selectmode=selectmode)
        for col, (text, width) in headers.items():
            cmd = (lambda c=col: self._sort_by(c)) if sortable else ""
            tree.heading(col, text=text, command=cmd)
            tree.column(col, width=width, anchor="w", stretch=(col == "title"))
        for col in ("benefit", "price", "year", "diag", "ram", "storage"):
            tree.column(col, anchor="center")
        tree.tag_configure("hot", background=p["hot_bg"],
                           foreground=p["hot_fg"])
        tree.tag_configure("good", background=p["good_bg"],
                           foreground=p["good_fg"])
        tree.tag_configure("bad", background=p["bad_bg"],
                           foreground=p["bad_fg"])
        tree.bind("<<TreeviewSelect>>", on_select or self._on_select)
        tree.bind("<Double-1>", lambda *_args: self._open_current())
        tree.bind("<Return>", lambda *_args: self._open_current())
        tree.bind("<Button-3>", self._on_tree_right_click)
        return tree

    # ------------------------------------------------------------- смена вида

    def _on_theme_change(self, label: str):
        key = THEME_LABEL_TO_KEY.get(label)
        if not key or key == self.theme_key:
            return
        if self._searching or self._enriching:
            self.var_theme.set(THEME_LABELS[self.theme_key])
            try:
                self.lbl_status.configure(
                    text="Дождись окончания поиска/уточнения — потом можно "
                         "сменить оформление.")
            except Exception:
                pass
            return
        self._switch_theme(key)

    def _switch_theme(self, key: str):
        """Пересобрать интерфейс в выбранном оформлении (данные сохраняются)."""
        if key not in THEMES:
            return
        status_text = ""
        try:
            status_text = self.lbl_status.cget("text")
        except Exception:
            pass
        tab_name = None
        try:
            tab_name = self.tabs.get()
        except Exception:
            pass
        resume_enabled = False
        try:
            resume_enabled = str(self.btn_resume.cget("state")) == "normal"
        except Exception:
            pass
        current_id = self._current.id if self._current else None
        self.theme_key = key
        self.palette = THEMES[key]
        ctk.set_appearance_mode("light" if key in ("modern", "aoi") else "dark")
        self.var_theme.set(THEME_LABELS[key])
        self._close_all_popups()
        for w in list(self.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        for r in range(6):
            try:
                self.grid_rowconfigure(r, weight=0, minsize=0)
            except Exception:
                pass
        for c in range(5):
            try:
                self.grid_columnconfigure(c, weight=0, minsize=0)
            except Exception:
                pass
        self._model_picker = None
        self._popup_selects = []
        self._login_dialog = None
        self.tree_all = self.tree_top = None
        self.tree_fav = None
        self.cmp_tree = None
        self.btn_export = None
        self.btn_update = None
        self._aoi_bg_canvas = None
        self._aoi_bg_size = None
        self._build_ui()
        if tab_name:
            try:
                self.tabs.set(tab_name)
            except Exception:
                pass
        self._refresh_favorites()
        self._refresh_tables()
        self._update_stats_label()
        if current_id is not None:
            if any(x.id == current_id for x in self.listings):
                self._show_detail(current_id)
            else:
                self._current = None
        if status_text:
            self.lbl_status.configure(text=status_text)
        if resume_enabled:
            self._set_resume_enabled(True)
        self._apply_update_badge()
        self._save_config()

    # ------------------------------------------------ фоновая проверка обновлений

    def _start_update_check(self):
        """Запустить фоновую проверку новой версии (не блокирует GUI)."""
        if os.environ.get("AVITO_HUNTER_NO_UPDATE_CHECK"):
            return
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self):
        try:
            info = check_latest_release(__version__)
        except Exception:
            info = None
        if info:
            self._q.put(("update_available", info))

    def _apply_update_badge(self):
        btn = getattr(self, "btn_update", None)
        if btn is None:
            return
        info = getattr(self, "_update_info", None)
        try:
            if info and info.get("version"):
                btn.configure(text=f"⬆ Доступна {info['version']}")
                if self.theme_key == "classic":
                    btn.grid(row=0, column=2, padx=(8, 0))
                elif btn.winfo_manager() != "pack":
                    btn.pack(side="right", padx=(4, 10), pady=8)
            else:
                if self.theme_key == "classic":
                    btn.grid_remove()
                else:
                    btn.pack_forget()
        except Exception:
            pass

    def _open_update_page(self):
        info = getattr(self, "_update_info", None) or {}
        url = (info.get("url")
               or "https://github.com/Papper21/avito-hunter/releases/latest")
        try:
            webbrowser.open(url)
            ver = info.get("version")
            self.lbl_status.configure(
                text=(f"Открываю страницу загрузки версии {ver}…"
                      if ver else "Открываю страницу релизов…"))
        except Exception:
            pass

    # ------------------------------------------------------------- логика фильтров

    def _on_brand_change(self, brand: str):
        series = SERIES_BY_BRAND.get(brand, ["Любая"])
        self.series_box.configure(values=series)
        self.var_series.set("Любая")
        self.var_model.set("")
        self._update_model_choices()

    def _on_series_change(self, _value=None):
        self.var_model.set("")
        self._update_model_choices()

    def _update_model_choices(self):
        """Обновить список моделей под выбранные бренд и серию."""
        brand = self.var_brand.get()
        series = self.var_series.get()
        models = models_for(brand, series)
        self._model_picker_values = (["Любой"] + models) if models else []
        self._close_model_picker()

    def _toggle_model_picker(self):
        if self._model_picker is not None:
            self._close_model_picker()
        else:
            self._open_model_picker()

    def _open_model_picker(self):
        """Сетка моделей в несколько колонок под полем «Модель»."""
        values = self._model_picker_values
        if not values:
            return
        cols = 3
        btn_w, btn_h = 128, 28
        has_any = values[0] == "Любой"
        models = values[1:] if has_any else list(values)
        rows = (len(models) + cols - 1) // cols + (1 if has_any else 0)
        # фиксируем желаемый размер до отрисовки: у скрытого
        # CTkScrollableFrame winfo_reqheight() завышен на высоту всего списка
        box_w = cols * (btn_w + 8) + 8
        box_h = min(rows * (btn_h + 6) + 8, 340)
        p = self.palette
        root = self.winfo_toplevel()
        # встроенный слой внутри главного окна: при переключении в другое
        # приложение не остаётся отдельным окном поверх него
        top = ctk.CTkFrame(root, fg_color=p["border"], corner_radius=14)
        inner = ctk.CTkScrollableFrame(
            top, fg_color=p["picker_bg"], corner_radius=12,
            width=box_w, height=box_h,
            scrollbar_button_color=p["scrollbar"],
            scrollbar_button_hover_color=p["scrollbar_hover"])
        inner.pack(padx=1, pady=1, fill="both", expand=True)
        row_offset = 0
        if has_any:
            self._ui_btn(
                inner, "Любой (все модели)",
                command=lambda: self._pick_model("Любой"),
                variant="success", height=btn_h, size=12, bold=True
            ).grid(row=0, column=0, columnspan=cols, sticky="ew",
                   padx=3, pady=2)
            row_offset = 1
        for i, val in enumerate(models):
            r, c = divmod(i, cols)
            self._ui_btn(
                inner, val, command=lambda v=val: self._pick_model(v),
                variant="secondary", width=btn_w, height=btn_h, size=12
            ).grid(row=r + row_offset, column=c, padx=3, pady=2, sticky="ew")
        for c in range(cols):
            inner.grid_columnconfigure(c, weight=1)

        top.update_idletasks()
        w = box_w + 8
        h = box_h + 8
        rx0, ry0 = root.winfo_rootx(), root.winfo_rooty()
        rw, rh = max(root.winfo_width(), w), max(root.winfo_height(), h)
        x = self.model_entry.winfo_rootx() - rx0
        y = (self.model_entry.winfo_rooty() - ry0
             + self.model_entry.winfo_height() + 3)
        if x + w > rw - 6:
            x = max(6, rw - w - 6)
        if y + h > rh - 6:
            y_above = self.model_entry.winfo_rooty() - ry0 - h - 3
            y = y_above if y_above >= 6 else max(6, rh - h - 6)
        top.place(x=x, y=y)
        top.lift()
        self._model_picker = top
        self._model_picker_bind_id = root.bind(
            "<Button-1>", self._picker_main_click, add="+")
        self._model_picker_esc_bind_id = root.bind(
            "<Escape>", lambda *_args: self._close_model_picker(), add="+")

    def _picker_main_click(self, event):
        """Клик по основному окну: закрыть пикер, если клик не по стрелке."""
        top = self._model_picker
        if top is None:
            return
        try:
            path = str(event.widget)
        except Exception:
            path = ""
        btn = str(self.model_btn)
        tp = str(top)
        if path == btn or path.startswith(btn + "."):
            return  # повторный клик по стрелке закроет сам пикер
        if path == tp or path.startswith(tp + "."):
            return  # клик внутри панели — пусть сработает кнопка модели
        self._close_model_picker()

    def _picker_click_outside(self, event):
        top = self._model_picker
        if top is None:
            return
        px, py = top.winfo_rootx(), top.winfo_rooty()
        if not (px <= event.x_root <= px + top.winfo_width()
                and py <= event.y_root <= py + top.winfo_height()):
            self._close_model_picker()

    def _pick_model(self, value: str):
        self.var_model.set("" if value == "Любой" else value)
        self._close_model_picker()

    def _close_model_picker(self):
        top = self._model_picker
        self._model_picker = None
        root = None
        try:
            root = self.winfo_toplevel()
        except Exception:
            pass
        if root is not None:
            for attr, seq in (("_model_picker_bind_id", "<Button-1>"),
                              ("_model_picker_esc_bind_id", "<Escape>")):
                bid = getattr(self, attr, None)
                if bid:
                    try:
                        root.unbind(seq, bid)
                    except Exception:
                        pass
                    setattr(self, attr, None)
        if top is not None:
            try:
                top.destroy()
            except Exception:
                pass

    def _close_all_popups(self):
        """Закрыть все открытые выпадающие списки."""
        self._close_model_picker()
        for sel in getattr(self, "_popup_selects", []):
            try:
                sel.close_popup()
            except Exception:
                pass
        city = getattr(self, "city_box", None)
        if isinstance(city, _CityPicker):
            try:
                city.close_popup()
            except Exception:
                pass
            try:
                city.close_multi_popup()
            except Exception:
                pass
            city = None
        for widget in (getattr(self, "brand_menu", None),
                       getattr(self, "series_box", None), city):
            try:
                if widget is not None and widget._dropdown_menu.is_open():
                    widget._dropdown_menu.close()
            except Exception:
                pass

    def _on_root_unmap(self, event):
        # сворачивание/скрытие главного окна — убираем висящие попапы
        if event.widget is self:
            self._close_all_popups()

    def _on_city_type(self, _event=None):
        """Фильтрация списка городов по мере ввода."""
        if isinstance(getattr(self, "city_box", None), _CityPicker):
            self.city_box.set_filter(self.var_city.get() or "")
            return
        text = (self.var_city.get() or "").strip().lower()
        if not text:
            matches = ALL_CITIES[:60]
        else:
            matches = [c for c in ALL_CITIES if text in c.lower()]
            if not matches:
                # города нет в списке — оставляем как ввели (сработает
                # транслитерация), показываем подсказку
                matches = [self.var_city.get().strip()]
        self.city_box.configure(values=matches[:60])

    def _on_diag_preset(self, label: str):
        """Выбор популярного размера экрана из выпадающего списка."""
        if label == DIAG_PRESET_TOP:
            return
        if label == DIAG_PRESET_ANY:
            self.var_dmin.set("")
            self.var_dmax.set("")
            return
        rng = DIAG_PRESETS.get(label)
        if rng:
            self.var_dmin.set(rng[0])
            self.var_dmax.set(rng[1])

    def _reset_diag_preset_label(self):
        """Ручной ввод в поля диагонали сбрасывает подпись пресета."""
        if self.var_diag_preset.get() != DIAG_PRESET_TOP:
            self.var_diag_preset.set(DIAG_PRESET_TOP)

    def _build_query(self) -> str:
        parts = []
        brand = self.var_brand.get().strip()
        series = self.var_series.get().strip()
        model = self.var_model.get().strip()
        if brand and brand != "Любой":
            parts.append(brand)
        if series and series not in ("Любая", ""):
            parts.append(series)
        if model and model[:5].lower() != "любой":
            parts.append(model)
        return " ".join(parts)

    @staticmethod
    def _to_int(s: str) -> int | None:
        s = (s or "").strip().replace(" ", "")
        if not s:
            return None
        try:
            return int(float(s))
        except ValueError:
            return None

    @staticmethod
    def _to_float(s: str) -> float | None:
        s = (s or "").strip().replace(" ", "").replace(",", ".")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    def _filters_pass(self, l: Listing) -> bool:
        title = l.title.lower()
        brand = self.var_brand.get().strip()
        if brand and brand != "Любой":
            aliases = BRAND_ALIASES.get(brand, (brand.lower(),))
            if not any(a in title for a in aliases):
                return False
        series = self.var_series.get().strip()
        if series and series not in ("Любая", ""):
            if series.lower() not in title:
                return False
        model = self.var_model.get().strip()
        if model and model[:5].lower() != "любой":
            if model.lower() not in title and model.lower() not in l.description.lower():
                return False
        pmin, pmax = self._to_int(self.var_pmin.get()), self._to_int(self.var_pmax.get())
        if pmin is not None and l.price < pmin:
            return False
        if pmax is not None and l.price > pmax:
            return False
        diag = l.specs.get("diagonal")
        dmin, dmax = self._to_float(self.var_dmin.get()), self._to_float(self.var_dmax.get())
        if (dmin is not None or dmax is not None) and diag is None:
            return False
        if dmin is not None and (diag or 0) < dmin:
            return False
        if dmax is not None and (diag or 0) > dmax:
            return False
        ymin, ymax = (self._to_int(self.var_ymin.get()),
                      self._to_int(self.var_ymax.get()))
        if ymin is not None or ymax is not None:
            year = l.specs.get("year")
            if year is None:
                return False
            if ymin is not None and year < ymin:
                return False
            if ymax is not None and year > ymax:
                return False
        ram_min = self._to_int(self.var_ram.get())
        if ram_min is not None:
            if not l.specs.get("ram") or l.specs["ram"] < ram_min:
                return False
        if self.var_photos.get() and not l.images:
            return False
        if self.var_private.get() and l.is_company:
            return False
        return True

    def _filtered(self) -> list[Listing]:
        return [l for l in self.listings if self._filters_pass(l)]

    def _year_filter_active(self) -> bool:
        return (self._to_int(self.var_ymin.get()) is not None
                or self._to_int(self.var_ymax.get()) is not None)

    def reset_filters(self):
        """Сбросить все фильтры поиска (кроме города/прокси/браузера)."""
        self.var_brand.set("Любой")
        self._on_brand_change("Любой")
        self.var_series.set("Любая")
        self.var_model.set("")
        self.var_pmin.set("")
        self.var_pmax.set("")
        self.var_dmin.set("")
        self.var_dmax.set("")
        self.var_diag_preset.set(DIAG_PRESET_TOP)
        self.var_ymin.set("любой")
        self.var_ymax.set("любой")
        self.var_ram.set("Любая")
        self.var_pages.set("3")
        self.var_private.set(False)
        self.var_photos.set(False)
        self._update_model_choices()
        self._save_config()
        self._refresh_tables()
        self._update_stats_label()
        if self.listings:
            self.lbl_status.configure(
                text=f"Фильтры сброшены — показано "
                     f"{len(self._filtered())} из {len(self.listings)} "
                     f"загруженных объявлений.")
        else:
            self.lbl_status.configure(text="Фильтры сброшены — можно искать.")

    def _rejection_breakdown(self) -> list:
        """Сколько объявлений проходит каждый включённый фильтр (для подсказок)."""
        items = self.listings
        rows = []
        brand = self.var_brand.get().strip()
        if brand and brand != "Любой":
            aliases = BRAND_ALIASES.get(brand, (brand.lower(),))
            n = sum(1 for l in items
                    if any(a in l.title.lower() for a in aliases))
            rows.append((f"бренд «{brand}»", n))
        series = self.var_series.get().strip()
        if series and series not in ("Любая", ""):
            n = sum(1 for l in items if series.lower() in l.title.lower())
            rows.append((f"серия «{series}»", n))
        model = self.var_model.get().strip()
        if model and model[:5].lower() != "любой":
            n = sum(1 for l in items
                    if model.lower() in l.title.lower()
                    or model.lower() in l.description.lower())
            rows.append((f"модель «{model}»", n))
        pmin, pmax = (self._to_int(self.var_pmin.get()),
                      self._to_int(self.var_pmax.get()))
        if pmin is not None or pmax is not None:
            n = sum(1 for l in items
                    if (pmin is None or l.price >= pmin)
                    and (pmax is None or l.price <= pmax))
            rows.append(("диапазон цены", n))
        dmin, dmax = (self._to_float(self.var_dmin.get()),
                      self._to_float(self.var_dmax.get()))
        if dmin is not None or dmax is not None:
            n = sum(1 for l in items if l.specs.get("diagonal") is not None)
            rows.append(("диагональ (у скольких вообще распознана)", n))
        ymin, ymax = (self._to_int(self.var_ymin.get()),
                      self._to_int(self.var_ymax.get()))
        if ymin is not None or ymax is not None:
            n = sum(1 for l in items if l.specs.get("year") is not None)
            rows.append(("год выпуска (у скольких определён)", n))
        ram_min = self._to_int(self.var_ram.get())
        if ram_min is not None:
            n = sum(1 for l in items if l.specs.get("ram"))
            rows.append((f"RAM от {ram_min} ГБ", n))
        if self.var_photos.get():
            n = sum(1 for l in items if l.images)
            rows.append(("наличие фото", n))
        if self.var_private.get():
            n = sum(1 for l in items if not l.is_company)
            rows.append(("только частные продавцы", n))
        return rows

    # ------------------------------------------------------------- поиск

    def start_search(self):
        if self._searching:
            return
        city = self.var_city.get().strip()
        if not city:
            messagebox.showwarning("Город", "Введите название города")
            return
        pages = self._to_int(self.var_pages.get()) or 3
        brand = self.var_brand.get().strip()
        if brand == "Любой":
            brand = ""
        series = self.var_series.get().strip()
        if series == "Любая":
            series = ""
        params = dict(
            query=self._build_query(),
            city=city,
            brand=brand,
            series=series,
            price_min=self._to_int(self.var_pmin.get()),
            price_max=self._to_int(self.var_pmax.get()),
            pages=pages,
            private_only=self.var_private.get(),
            browser_mode=self.var_browser.get(),
        )
        self._save_config()
        self._cancel.clear()
        self._enrich_cancel.set()  # останавливаем старое фоновое уточнение
        self._resume = threading.Event()
        self._last_search_params = params
        self._set_resume_enabled(False)
        self._set_searching(True)
        # применяем прокси (если задан); куки берём из файла только
        # если в сессии их ещё нет (иначе используем более свежие)
        self.client.set_proxy(self.var_proxy.get())
        if not self.client.has_cookies():
            self._load_session_cookies()
        self._search_thread = threading.Thread(
            target=self._search_worker, args=(params,), daemon=True)
        self._search_thread.start()

    def stop_search(self):
        self._cancel.set()
        self._enrich_cancel.set()
        self.lbl_status.configure(text="Останавливаю…")

    def _set_resume_enabled(self, on: bool):
        btn = getattr(self, "btn_resume", None)
        if btn is None:
            return
        try:
            btn.configure(state="normal" if on else "disabled")
        except Exception:
            pass

    def _on_resume_clicked(self):
        """Кнопка «Продолжить запросы»: пропустить паузу или повторить поиск."""
        if self._searching:
            self._resume.set()
            self._set_resume_enabled(False)
            self.lbl_status.configure(text="Продолжаю без ожидания…")
        elif self._last_search_params is not None:
            self._set_resume_enabled(False)
            self.start_search()

    def _set_stop_visible(self, visible: bool):
        """Показать/скрыть кнопку «Стоп» (в современном виде)."""
        btn = getattr(self, "btn_stop", None)
        exp = getattr(self, "btn_export", None)
        if btn is None or exp is None:
            return
        try:
            if not btn.winfo_exists() or not exp.winfo_exists():
                return
            if visible:
                btn.grid(row=0, column=0, sticky="ew", padx=(0, 3))
                exp.grid(row=0, column=1, columnspan=1, sticky="ew",
                         padx=(3, 0))
            else:
                btn.grid_remove()
                exp.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
        except Exception:
            pass

    def _set_searching(self, on: bool):
        self._searching = on
        self.btn_search.configure(state="disabled" if on else "normal")
        self.btn_stop.configure(state="normal" if on else "disabled")
        self._set_stop_visible(on)
        if on:
            self.progress.set(0)
            self.progress.start()   # полоска пульсирует
        else:
            self.progress.stop()

    def _search_worker(self, params: dict):
        t0 = time.time()
        processed: list[Listing] = []
        seen_processed: set[int] = set()
        parts_excluded = 0

        def process_page(new_items, page, last_page, total_count):
            nonlocal parts_excluded
            fresh: list[Listing] = []
            for l in new_items or []:
                try:
                    lid = int(l.id)
                except (TypeError, ValueError):
                    lid = 0
                if lid and lid in seen_processed:
                    continue
                if lid:
                    seen_processed.add(lid)
                l.specs = extract_specs(l.title, l.description)
                l.model_key = model_key(l.title, params.get("brand", ""),
                                        params.get("series", ""))
                l.model_name = extract_model_display(l.title, l.description)
                l.specs["year"] = extract_year(l.title, l.description,
                                               l.specs, l.model_name)
                if is_part_listing(l.title, l.description):
                    parts_excluded += 1
                    continue
                fresh.append(l)
            processed.extend(fresh)
            if processed:
                stats = analyze_market(processed)
            else:
                stats = {"total": 0, "groups": 0, "global_median": 0,
                         "avg_price": 0, "min_price": 0, "max_price": 0}
            stats["parts_excluded"] = parts_excluded
            self._q.put(("page", list(processed), stats, page, last_page,
                         total_count, time.time() - t0))

        try:
            raw_listings = self.client.search(
                query=params["query"], city=params["city"],
                price_min=params["price_min"], price_max=params["price_max"],
                pages=params["pages"], private_only=params["private_only"],
                browser_mode=params["browser_mode"],
                progress=lambda msg, done, total: self._q.put(("progress", msg, done, total)),
                cancel=self._cancel,
                resume=self._resume,
                on_page=process_page,
            )
            if self._cancel.is_set():
                self._q.put(("stopped",))
                return
            if not seen_processed and raw_listings:
                process_page(raw_listings, 1, 1, None)
            listings = processed
            self._q.put(("status", "Анализирую рынок и считаю выгоду…"))
            try:
                prefetch_for_listings(listings)
            except Exception:
                pass
            stats = analyze_market(listings)
            stats["parts_excluded"] = parts_excluded
            # сохраняем обновлённые сессией куки (Авито их периодически меняет)
            try:
                if self.client.has_cookies():
                    self.client.save_cookies(COOKIES_PATH)
            except Exception:
                pass
            self._q.put(("done", listings, stats, time.time() - t0))
        except AvitoError as exc:
            self._q.put(("error", str(exc)))
        except Exception as exc:  # noqa: BLE001
            self._q.put(("error", f"Неожиданная ошибка: {exc}"))

    # ------------------------------------------------------------- очередь событий

    def _poll_queue(self):
        try:
            while True:
                msg = self._q.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    _, text, done, total = msg
                    self.lbl_status.configure(text=text)
                    if "притормозил" in text:
                        self._set_resume_enabled(True)
                    elif self._searching:
                        self._set_resume_enabled(False)
                elif kind == "status":
                    self.lbl_status.configure(text=msg[1])
                elif kind == "page":
                    _, partial, stats, page, last_page, total_count, elapsed = msg
                    self.listings = partial
                    self.stats = stats
                    self._refresh_tables()
                    self._update_stats_label()
                    try:
                        self.progress.stop()
                        if last_page:
                            self.progress.set(min(1.0, page / last_page))
                    except Exception:
                        pass
                    parts_n = int(stats.get("parts_excluded") or 0)
                    parts_txt = (f" · отсеяно запчастей: {parts_n}"
                                 if parts_n else "")
                    shown_n = len(self._filtered())
                    self.lbl_status.configure(
                        text=f"Страница {page}/{last_page} загружена — "
                             f"загружено: {len(partial)}, под фильтры "
                             f"подходит: {shown_n}{parts_txt} "
                             f"({elapsed:.0f} сек)…")
                elif kind == "done":
                    _, listings, stats, elapsed = msg
                    self._set_resume_enabled(False)
                    self._finish_search(listings, stats, elapsed)
                elif kind == "error":
                    self._set_searching(False)
                    self.progress.stop()
                    self.progress.set(0)
                    self.lbl_status.configure(text="Ошибка поиска")
                    err_text = msg[1]
                    if ("ограничил доступ" in err_text
                            or "блокировку" in err_text):
                        self._set_resume_enabled(True)
                        err_text += ("\n\nМожно нажать «▶ Продолжить запросы» "
                                     "внизу окна — поиск повторится.")
                    messagebox.showerror("Ошибка", err_text)
                elif kind == "stopped":
                    self._set_searching(False)
                    self.progress.stop()
                    self.progress.set(0)
                    self._set_resume_enabled(False)
                    self.lbl_status.configure(text="Поиск остановлен")
                elif kind == "photo":
                    _, listing_id, images, index = msg
                    self._show_photo(listing_id, images, index)
                elif kind == "details":
                    _, lid, details = msg
                    l = (next((x for x in self.listings if x.id == lid), None)
                         or self.favorites.get(lid))
                    if l is not None and details:
                        full_desc = details.get("description") or l.description
                        if is_part_listing(l.title, full_desc):
                            self._drop_part_listing(l)
                            self.lbl_status.configure(
                                text="Это объявление — запчасть/деталь, "
                                     "убрано из списка.")
                        else:
                            l._details_loaded = True
                            l._details_data = details
                            apply_item_details(l, details)
                            new_model = extract_model_display(
                                l.title, l.description)
                            if new_model and new_model != "—":
                                l.model_name = new_model
                                try:
                                    l.model_key = model_key(
                                        f"{l.title} {new_model}")
                                except Exception:
                                    pass
                            if lid in self.favorites:
                                self._save_favorites()
                            self._recalc_market()
                            self.lbl_status.configure(
                                text="Характеристики с Авито загружены ✓")
                    else:
                        self.lbl_status.configure(
                            text="Не удалось загрузить характеристики "
                                 "(Авито ограничил или страница недоступна)")
                elif kind == "found_part":
                    l = (next((x for x in self.listings if x.id == msg[1]), None)
                         or self.favorites.get(msg[1]))
                    if l is not None and self._drop_part_listing(l):
                        self.lbl_status.configure(
                            text="Объявление оказалось запчастью — "
                                 "убрано из списка.")
                elif kind == "enrich_progress":
                    if not self._searching:
                        self.lbl_status.configure(text=msg[1])
                elif kind == "enrich_item_done":
                    l = (next((x for x in self.listings if x.id == msg[1]), None)
                         or self.favorites.get(msg[1]))
                    if l is not None:
                        if int(l.id) in self.favorites:
                            self._save_favorites()
                        if self._year_filter_active():
                            self._refresh_tables()
                        else:
                            self._update_row_cells(l)
                        if self._current and self._current.id == l.id:
                            self._show_detail(l.id)
                elif kind == "enrich_done":
                    _, ok, total, *rest = msg
                    seq = rest[0] if rest else None
                    if seq is not None and seq != self._enrich_seq:
                        pass  # завершился старый (отменённый) запуск
                    else:
                        self._enriching = False
                        if not self._searching:
                            self._set_searching(False)
                            self._recalc_market()
                            self.progress.stop()
                            self.progress.set(1)
                            self.after(1400, lambda: self.progress.set(0))
                            text = (f"Готово: характеристики уточнены у {ok} "
                                    f"из {total} объявлений.")
                            if getattr(self, "_parts_dropped_late", 0):
                                text += (f" Убрано запчастей: "
                                         f"{self._parts_dropped_late}.")
                            need_y = self._year_filter_active()
                            remaining = sum(
                                1 for x in self.listings
                                if not getattr(x, "_details_loaded", False)
                                and self._needs_details(x, need_y))
                            if remaining:
                                text += (f" Осталось ещё {remaining} — "
                                         f"нажми «Уточнить характеристики».")
                            self.lbl_status.configure(text=text)
                elif kind == "update_available":
                    self._update_info = msg[1]
                    self._apply_update_badge()
                elif kind == "login_status":
                    self.lbl_status.configure(text=msg[1])
                elif kind == "login_ask_ready":
                    self._show_login_dialog()
                elif kind == "login_done":
                    self._set_searching(False)
                    if self._login_dialog:
                        self._login_dialog.destroy()
                        self._login_dialog = None
                    n = msg[1]
                    self._reload_session_cookies()
                    self.lbl_status.configure(
                        text=f"Сессия сохранена ({n} кук) ✓ — теперь поиск "
                             f"идёт с твоего аккаунта Авито.")
                    messagebox.showinfo(
                        "Вход в Авито",
                        f"Готово! Сессия сохранена ({n} кук).\n"
                        f"Теперь все запросы программы идут с твоего аккаунта.")
                elif kind == "login_error":
                    self._set_searching(False)
                    if self._login_dialog:
                        self._login_dialog.destroy()
                        self._login_dialog = None
                    self.lbl_status.configure(text="Вход в Авито не завершён")
                    messagebox.showerror("Вход в Авито", msg[1])
        except queue.Empty:
            pass
        self.after(120, self._poll_queue)

    def _finish_search(self, listings: list[Listing], stats: dict, elapsed: float):
        self._set_searching(False)
        self.progress.stop()
        self.progress.set(1)   # мгновение полная полоска = «готово»
        self.after(1400, lambda: self.progress.set(0))
        self.listings = listings
        self.stats = stats
        self._parts_excluded = int(stats.get("parts_excluded") or 0)
        self._parts_dropped_late = 0
        self._photo_cache.clear()
        self._photo_index.clear()
        # связываем избранное со свежими объектами выдачи
        changed = False
        for l in listings:
            if int(l.id) in self.favorites:
                self.favorites[int(l.id)] = l
                changed = True
        if changed:
            self._save_favorites()
        self._refresh_favorites()
        self._refresh_tables()
        self._start_auto_enrich()
        filtered = self._filtered()

        parts_ex = int(stats.get("parts_excluded") or 0)
        if not listings:
            if parts_ex:
                self.lbl_status.configure(
                    text=f"Все найденные объявления ({parts_ex} шт.) — "
                         f"запчасти/детали, а не ноутбуки.")
                self._update_stats_label()
                self._show_no_results_dialog(
                    f"Авито нашёл {parts_ex} объявлений, но все они — "
                    f"запчасти или детали, а не целые ноутбуки.",
                    "Попробуй изменить запрос, выбрать другой бренд/модель "
                    "или увеличить число страниц.",
                    breakdown=None)
            else:
                self.lbl_status.configure(
                    text="Авито не нашёл объявлений по такому запросу.")
                self._update_stats_label()
                self._show_no_results_dialog(
                    f"Авито не нашёл ни одного объявления по запросу "
                    f"«{self._build_query()}».",
                    "Попробуй ослабить фильтры: расширить цену, упростить "
                    "модель, увеличить число страниц.",
                    breakdown=None)
            return

        if not filtered:
            rows = self._rejection_breakdown()
            self.lbl_status.configure(
                text=f"Найдено {len(listings)}, но фильтры отсеяли всё — "
                     f"ослабь фильтры.")
            self._update_stats_label()
            self._show_no_results_dialog(
                f"Авито нашёл {len(listings)} объявлений, "
                f"но твои фильтры отсеяли все.",
                "Проверь фильтры цены, диагонали и «только частные».",
                breakdown=rows)
            return

        parts_note = (f" (отсеяно запчастей: {parts_ex})"
                      if parts_ex else "")
        self.lbl_status.configure(
            text=f"Готово: {len(listings)} объявлений{parts_note}, "
                 f"под фильтры подошло {len(filtered)} ({elapsed:.0f} сек).")
        self._update_stats_label()

    # ------------------------------------------------------------- таблицы

    @staticmethod
    def _fmt_price(p) -> str:
        return f"{p:,}".replace(",", " ")

    def _benefit_tag(self, dev: float) -> str:
        if dev >= 15:
            return "hot"
        if dev >= 7:
            return "good"
        if dev <= -10:
            return "bad"
        return ""

    def _recalc_market(self):
        """Пересчитать рыночные цены после уточнения характеристик."""
        if not self.listings:
            return
        self.stats = analyze_market(self.listings)
        parts_ex = int(getattr(self, "_parts_excluded", 0) or 0)
        if parts_ex:
            self.stats["parts_excluded"] = parts_ex
        self._refresh_tables()
        self._refresh_favorites()
        self._update_stats_label()
        if (self._current
                and any(x.id == self._current.id for x in self.listings)):
            self._show_detail(self._current.id)

    def _refresh_tables(self):
        for tree in (self.tree_all, self.tree_top):
            tree.delete(*tree.get_children())

        all_items = self._filtered()
        benefit_min = BENEFIT_MAP.get(self.var_min_benefit.get(), 0.0)
        top_items = [l for l in all_items
                     if l.market_price and l.deviation >= benefit_min]
        # при равной выгоде: мощнее процессор и лучше экран — выше
        top_items.sort(key=lambda l: (
            -round(l.deviation, 1),
            -cpu_power(l.specs),
            -(screen_score(l.specs) or 0),
            -gpu_power(l.specs),
            l.price,
        ))
        self._sort_list(all_items)

        for tree, items in ((self.tree_all, all_items), (self.tree_top, top_items)):
            for l in items:
                tree.insert("", "end", iid=str(l.id),
                            values=self._row_values(l),
                            tags=(self._benefit_tag(l.deviation),))
        loaded = len(self.listings)
        cut = max(0, loaded - len(all_items))
        all_text = f"Все объявления — {len(all_items)} шт."
        if cut:
            all_text += (f"  (загружено {loaded}, фильтры отсеяли {cut})")
        elif loaded:
            all_text += f"  (загружено {loaded})"
        self._count_labels["Все объявления"].configure(text=all_text)
        top_text = f"Топ выгодных — {len(top_items)} шт."
        if len(top_items) < len(all_items):
            top_text += f"  (из {len(all_items)} подходящих)"
        self._count_labels["🏆 Топ выгодных"].configure(text=top_text)

    @staticmethod
    def _diag_cell(specs: dict) -> str:
        s = specs or {}
        if not s.get("diagonal"):
            return "—"
        cell = str(s["diagonal"]).replace(".0", "")
        if s.get("matrix"):
            cell += " " + str(s["matrix"]).upper()
        if s.get("brightness"):
            cell += f" {s['brightness']}н"
        return cell

    def _row_values(self, l: Listing) -> tuple:
        s = l.specs or {}
        return (
            f"{l.deviation:+.1f}%" if l.market_price else "—",
            self._fmt_price(l.price),
            l.model_name or "—",
            str(s["year"]) if s.get("year") else "—",
            clean_display_title(l.title),
            self._diag_cell(s),
            str(s["ram"]) if s.get("ram") else "—",
            s.get("cpu", "—"),
            s.get("gpu", "—"),
            str(s["storage"]) if s.get("storage") else "—",
            l.seller_name or ("Частное лицо" if not l.is_company else "—"),
            l.date_text,
        )

    def _update_row_cells(self, l: Listing):
        """Обновить строку объявления во всех таблицах (после уточнения данных)."""
        vals = self._row_values(l)
        trees = [self.tree_all, self.tree_top]
        fav_tree = getattr(self, "tree_fav", None)
        if fav_tree is not None:
            trees.append(fav_tree)
        for tree in trees:
            iid = str(l.id)
            try:
                if tree.exists(iid):
                    for col, v in zip(TREE_COLUMNS, vals):
                        tree.set(iid, col, v)
            except Exception:
                pass

    def _sort_list(self, items: list[Listing]):
        col = self._sort_col
        if col == "benefit":
            # при равной выгоде: выше ноут с мощнее процессором,
            # затем — с лучшим экраном, затем — с лучшей видеокартой,
            # затем дешевле
            items.sort(key=lambda l: (
                -round(l.deviation, 1),
                -cpu_power(l.specs),
                -(screen_score(l.specs) or 0),
                -gpu_power(l.specs),
                l.price,
            ), reverse=False)
            return
        key_map = {
            "price": lambda l: l.price,
            "model": lambda l: l.model_name.lower(),
            "year": lambda l: l.specs.get("year") or 0,
            "title": lambda l: l.title.lower(),
            "diag": lambda l: l.specs.get("diagonal") or 0,
            "ram": lambda l: l.specs.get("ram") or 0,
            "storage": lambda l: l.specs.get("storage") or 0,
            "cpu": lambda l: cpu_power(l.specs),
            "gpu": lambda l: gpu_power(l.specs),
            "seller": lambda l: l.seller_name.lower(),
            "date": lambda l: l.date_text,
        }
        items.sort(key=key_map.get(col, lambda l: l.price), reverse=self._sort_rev)

    def _sort_by(self, col: str):
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col = col
            self._sort_rev = col in ("benefit", "price", "cpu", "gpu")
        self._refresh_tables()

    def _update_stats_label(self):
        s = self.stats
        if not s:
            self.lbl_stats.configure(text="")
            return
        text = (
            f"📊 Статистика рынка:\n"
            f"Объявлений: {s['total']}\n"
            f"Распознано моделей: {s['groups']}\n"
            f"Медианная цена: {self._fmt_price(s['global_median'])} ₽\n"
            f"Средняя цена: {self._fmt_price(s['avg_price'])} ₽\n"
            f"Разброс: {self._fmt_price(s['min_price'])} — "
            f"{self._fmt_price(s['max_price'])} ₽"
        )
        if s.get("parts_excluded"):
            text += f"\n🚫 Отсеяно запчастей: {s['parts_excluded']}"
        self.lbl_stats.configure(text=text)

    def _drop_part_listing(self, l: Listing) -> bool:
        """Убрать объявление, оказавшееся запчастью (по полному описанию)."""
        removed = False
        if l in self.listings:
            self.listings.remove(l)
            removed = True
        if int(l.id) in self.favorites:
            self.favorites.pop(int(l.id), None)
            self._save_favorites()
        if not removed:
            return False
        parts_ex = int(getattr(self, "_parts_excluded", 0)) + 1
        self._parts_excluded = parts_ex
        if self.listings:
            self.stats = analyze_market(self.listings)
            self.stats["parts_excluded"] = parts_ex
        else:
            self.stats = {
                "total": 0, "groups": 0, "global_median": 0,
                "avg_price": 0, "min_price": 0, "max_price": 0,
                "parts_excluded": parts_ex,
            }
        self._parts_dropped_late = int(
            getattr(self, "_parts_dropped_late", 0)) + 1
        if self._current is l:
            self._current = None
        self._refresh_favorites()
        self._refresh_tables()
        self._update_stats_label()
        return True

    # ------------------------------------------------------------- детали

    def _on_select(self, _event=None):
        for tree in (self.tree_all, self.tree_top):
            sel = tree.selection()
            if sel:
                self._show_detail(int(sel[0]))
                return

    def _show_detail(self, listing_id: int):
        l = next((x for x in self.listings if x.id == listing_id), None)
        if not l:
            l = self.favorites.get(int(listing_id))
        if not l:
            return
        self._current = l
        self._update_fav_button()
        lines = [
            f"📌 {clean_display_title(l.title)}",
            "",
            f"💵 Цена: {self._fmt_price(l.price)} ₽"
            + (f"   (было {self._fmt_price(l.old_price)} ₽, −{l.discount_percent}%)"
               if l.old_price and l.discount_percent else ""),
        ]
        if l.market_price:
            arrow = "🔻 дешевле рынка" if l.deviation > 0 else "🔺 дороже рынка"
            lines.append(
                f"📉 Выгода: {l.deviation:+.1f}% {arrow} — "
                f"рыночная цена этой модели ~{self._fmt_price(l.market_price)} ₽ "
                f"(по {l.group_count} похожим объявлениям)")
        else:
            lines.append(
                "📉 Выгода: недостаточно похожих объявлений для оценки")
        # проверка на риски
        risk = self._risk_for(l)
        lines.append("")
        lines.append(f"🛡 Проверка на риски: {risk.headline}")
        if risk.flags:
            for flag in risk.flags:
                icon = SEVERITY_ICONS.get(flag.severity, "•")
                lines.append(f"   {icon} {flag.text}")
        else:
            facts = [
                f"Фото: {risk.photo_count}",
                f"Описание: {risk.description_length} симв.",
                "компания" if l.is_company else "частный продавец",
            ]
            if l.seller_reviews is not None:
                facts.append(f"отзывов: {l.seller_reviews}")
            lines.append("   " + " · ".join(facts))
        lines += [
            "",
            f"⚙️ Характеристики: {l.specs_text()}",
            "",
            f"📝 Описание: {l.description if l.description else 'нет описания'}",
            "",
            f"📍 {l.location} — {l.address}" if l.location or l.address else "📍 Город не указан (возможно, доставка)",
            f"🕒 {l.date_text}" if l.date_text else "",
            f"👤 Продавец: {l.seller_name or 'не указан'}"
            + (" (компания)" if l.is_company else " (частное лицо)")
            + (f", рейтинг {l.seller_rating}, отзывов {l.seller_reviews}"
               if l.seller_rating is not None else ""),
        ]
        self.txt_detail.configure(state="normal")
        self.txt_detail.delete("1.0", "end")
        self.txt_detail.insert("1.0", "\n".join(lines))
        self.txt_detail.configure(state="disabled")

        # фото
        self._clear_photo("🖼\nфото")
        if l.id not in self._photo_cache:
            # ограничиваем кэш фото, чтобы не жрал память
            if len(self._photo_cache) >= 20:
                oldest = next(iter(self._photo_cache))
                self._photo_cache.pop(oldest, None)
                self._photo_index.pop(oldest, None)
            self._photo_cache[l.id] = []
        if l.images and not self._photo_cache[l.id]:
            threading.Thread(target=self._photo_worker, args=(l,), daemon=True).start()
        elif self._photo_cache[l.id]:
            self._show_photo(l.id, self._photo_cache[l.id], 0)

    def _photo_worker(self, l: Listing):
        images = []
        for url in l.images[:5]:
            data = self.client.download_image(url)
            if data:
                try:
                    img = Image.open(BytesIO(data))
                    img.thumbnail((440, 440))
                    images.append(img)
                except Exception:
                    continue
        self._q.put(("photo", l.id, images, 0))

    def _clear_photo(self, text: str = "🖼\nфото"):
        """Сбросить фото в карточке (обход бага CTkLabel с удалённым image)."""
        try:
            self.lbl_photo._label.configure(image="")
        except Exception:
            pass
        try:
            self.lbl_photo.configure(image=None, text=text)
        except Exception:
            pass

    def _show_photo(self, listing_id: int, images: list, index: int):
        if not images:
            self._clear_photo("нет фото")
            return
        self._photo_cache[listing_id] = images
        index = index % len(images)
        self._photo_index[listing_id] = index
        img = images[index]
        try:
            self.lbl_photo._label.configure(image="")
        except Exception:
            pass
        if self.theme_key in ("modern", "aoi"):
            iw, ih = img.size
            max_w, max_h = 248, 140
            if iw > 0 and ih > 0:
                scale = min(max_w / iw, max_h / ih)
                _size = (max(1, int(round(iw * scale))),
                         max(1, int(round(ih * scale))))
            else:
                _size = (max_w, max_h)
        else:
            _size = (260, 220)
        self._photo_image = ctk.CTkImage(light_image=img, dark_image=img,
                                         size=_size)
        self.lbl_photo.configure(image=self._photo_image, text="")

    def _nav_photo(self, step: int):
        if not self._current:
            return
        l = self._current
        images = self._photo_cache.get(l.id) or []
        if not images:
            return
        idx = self._photo_index.get(l.id, 0) + step
        self._show_photo(l.id, images, idx)

    def _open_current(self):
        if self._current:
            webbrowser.open(self._current.url)

    def _copy_link(self):
        if not self._current:
            return
        self.clipboard_clear()
        self.clipboard_append(self._current.url)
        self.lbl_status.configure(text="Ссылка скопирована в буфер обмена")

    # ------------------------------------------------------------- экспорт

    def _risk_context(self) -> dict:
        """Контекст рисков по текущей выдаче и избранному."""
        known = list(self.listings)
        ids = {int(getattr(x, "id", 0) or 0) for x in known}
        for fav in self.favorites.values():
            fid = int(getattr(fav, "id", 0) or 0)
            if fid not in ids:
                known.append(fav)
                ids.add(fid)
        return build_risk_context(known)

    def _risk_for(self, l, context=None):
        return assess_listing_risk(
            l, context if context is not None else self._risk_context())

    def _save_exported(self, path: str, count: int):
        self.lbl_status.configure(
            text=f"Экспортировано {count} объявлений → {path}")
        messagebox.showinfo("Экспорт", f"Сохранено: {path}")

    def _run_export(self, path: str, fmt: str, items: list):
        ctx = self._risk_context()
        if fmt == "csv":
            count = write_csv_file(path, items, ctx)
        elif fmt == "html":
            params = self._last_search_params or {}
            meta = {
                "query": params.get("query") or "",
                "city": self.var_city.get().strip(),
                "stats": self.stats,
            }
            count = write_html_file(path, items, ctx, meta)
        else:
            count = write_xlsx_file(path, items, ctx)
        self._save_exported(path, count)

    def export_data(self):
        """Экспорт в Excel (XLSX), HTML-отчёт или CSV на выбор."""
        items = self._filtered()
        if not items:
            messagebox.showinfo("Экспорт", "Сначала выполните поиск")
            return
        path = filedialog.asksaveasfilename(
            title="Экспорт результатов",
            defaultextension=".xlsx",
            filetypes=[
                ("Excel (XLSX) — оформление и ссылки", "*.xlsx"),
                ("HTML-отчёт — фото, ссылки, риски", "*.html"),
                ("CSV — таблица", "*.csv"),
            ],
            initialfile="avito_notebooks.xlsx")
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            fmt = "csv"
        elif ext in (".html", ".htm"):
            fmt = "html"
        elif ext == ".xlsx":
            fmt = "xlsx"
        else:
            path = path + ".xlsx"
            fmt = "xlsx"
        try:
            self._run_export(path, fmt, items)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Экспорт",
                                 f"Не удалось сохранить файл: {exc}")

    def export_csv(self):
        """Прямой экспорт CSV (оставлен для совместимости)."""
        items = self._filtered()
        if not items:
            messagebox.showinfo("Экспорт", "Сначала выполните поиск")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV файл", "*.csv")],
            initialfile="avito_notebooks.csv")
        if not path:
            return
        try:
            self._run_export(path, "csv", items)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Экспорт",
                                 f"Не удалось сохранить файл: {exc}")

    def _show_no_results_dialog(self, head: str, hint: str, breakdown=None):
        """Диалог «ничего не нашлось» с предложением прошлых поколений."""
        model = self.var_model.get().strip()
        alts = model_alternatives(model) if model else []

        p = self.palette
        dlg = ctk.CTkToplevel(self)
        dlg.title("Ничего не нашлось")
        dlg.geometry("620x460")
        dlg.attributes("-topmost", True)
        dlg.configure(fg_color=p["bg"])
        frame = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ctk.CTkLabel(frame, text=head, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=p["text"], wraplength=560,
                     justify="left").pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(frame, text=hint, wraplength=560, justify="left",
                     text_color=p["muted"]).pack(anchor="w", pady=(0, 8))

        if alts:
            ctk.CTkLabel(
                frame,
                text="Может, глянуть прошлые поколения этой модели?",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=p["positive_text"]).pack(anchor="w", pady=(6, 4))
            for alt in alts:
                self._ui_btn(
                    frame, f"🔎 Искать «{alt}»",
                    command=lambda a=alt: self._search_alternative(dlg, a),
                    variant="success", height=36
                ).pack(fill="x", pady=3)
            ctk.CTkLabel(frame, text="").pack()

        if breakdown:
            def show_breakdown():
                lines = ["Сколько объявлений проходит каждый фильтр:"]
                for name, n in breakdown:
                    lines.append(f"  • {name}: {n}")
                messagebox.showinfo("Разбор фильтров", "\n".join(lines))
            self._ui_btn(
                frame, "Почему так вышло? (разбор фильтров)",
                command=show_breakdown, variant="secondary",
                height=32).pack(fill="x", pady=3)

        self._ui_btn(frame, "Закрыть", command=dlg.destroy,
                     variant="danger", height=32).pack(fill="x", pady=(8, 0))

    def _search_alternative(self, dlg, new_model: str):
        """Подставить прошлое поколение модели и сразу искать."""
        dlg.destroy()
        self.var_model.set(new_model)
        self.start_search()

    # ------------------------------------------------------------- избранное

    def _load_favorites(self):
        try:
            with open(FAVORITES_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        items = data if isinstance(data, list) else data.get("items", [])
        valid = set(Listing.__dataclass_fields__.keys())
        for d in items:
            if not isinstance(d, dict):
                continue
            try:
                l = Listing(**{k: v for k, v in d.items() if k in valid})
                self.favorites[int(l.id)] = l
            except Exception:
                continue

    def _save_favorites(self):
        try:
            data = [asdict(l) for l in self.favorites.values()]
            with open(FAVORITES_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _refresh_favorites(self):
        tree = getattr(self, "tree_fav", None)
        if tree is None:
            return
        tree.delete(*tree.get_children())
        items = list(self.favorites.values())
        items.sort(key=lambda l: (-(l.deviation or 0), l.price))
        for l in items:
            try:
                tree.insert("", "end", iid=str(l.id),
                            values=self._row_values(l),
                            tags=(self._benefit_tag(l.deviation),))
            except Exception:
                continue
        lbl = getattr(self, "lbl_fav_count", None)
        if lbl is not None:
            lbl.configure(text=f"⭐ Избранное — {len(items)} шт. "
                               f"(выбери 2–4 объявления через Ctrl+клик — "
                               f"появится сравнение)")
        self._update_comparison()

    def _update_fav_button(self):
        btn = getattr(self, "btn_fav", None)
        if btn is None:
            return
        l = self._current
        if l and int(l.id) in self.favorites:
            btn.configure(text="💔 Убрать из избранного")
        else:
            btn.configure(text="⭐ В избранное")

    def _add_favorite(self, l: Listing):
        self.favorites[int(l.id)] = l
        self._save_favorites()
        self._refresh_favorites()
        self._update_fav_button()
        self.lbl_status.configure(
            text="Добавлено в избранное ⭐ (вкладка «Избранное»).")

    def _remove_favorite(self, lid: int):
        self.favorites.pop(int(lid), None)
        self._save_favorites()
        self._refresh_favorites()
        self._update_fav_button()
        self.lbl_status.configure(text="Убрано из избранного.")

    def toggle_current_favorite(self):
        l = self._current
        if not l:
            return
        if int(l.id) in self.favorites:
            self._remove_favorite(l.id)
        else:
            self._add_favorite(l)

    def _remove_selected_favorites(self):
        sel = [int(i) for i in self.tree_fav.selection()
               if int(i) in self.favorites]
        if not sel:
            return
        for lid in sel:
            self.favorites.pop(lid, None)
        self._save_favorites()
        self._refresh_favorites()
        self._update_fav_button()
        self.lbl_status.configure(text=f"Убрано из избранного: {len(sel)}")

    def _on_tree_right_click(self, event):
        tree = event.widget
        try:
            iid = tree.identify_row(event.y)
        except Exception:
            return
        if not iid:
            return
        try:
            lid = int(iid)
        except ValueError:
            return
        l = self.favorites.get(lid) or next(
            (x for x in self.listings if x.id == lid), None)
        if l is None:
            return
        menu = Menu(self, tearoff=0)
        if lid in self.favorites:
            menu.add_command(label="💔 Убрать из избранного",
                             command=lambda: self._remove_favorite(lid))
        else:
            menu.add_command(label="⭐ В избранное",
                             command=lambda: self._add_favorite(l))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _on_fav_select(self, _event=None):
        sel = self.tree_fav.selection()
        if sel:
            first = next((int(i) for i in sel if int(i) in self.favorites),
                         None)
            if first is not None:
                try:
                    self._show_detail(first)
                except Exception:
                    pass
        self._update_comparison()

    @staticmethod
    def _best_marks(values, mode="max"):
        pairs = [(v, i) for i, v in enumerate(values) if v is not None]
        if not pairs:
            return set()
        best = min(pairs)[0] if mode == "min" else max(pairs)[0]
        return {i for v, i in pairs if v == best}

    def _update_comparison(self):
        tree = getattr(self, "cmp_tree", None)
        if tree is None:
            return
        try:
            ids = [int(i) for i in self.tree_fav.selection()
                   if int(i) in self.favorites]
        except Exception:
            ids = []
        items = [self.favorites[i] for i in ids if i in self.favorites][:4]
        tree.delete(*tree.get_children())
        if len(items) < 2:
            cols = ("hint",)
            tree.configure(columns=cols, displaycolumns=cols)
            tree.heading("hint", text="Выбери 2–4 объявления в избранном "
                                      "(Ctrl+клик по строкам) — здесь "
                                      "появится сравнение характеристик")
            tree.column("hint", width=600, anchor="w", stretch=True)
            return

        cols = ["attr"] + [f"c{i}" for i in range(len(items))]
        tree.configure(columns=cols, displaycolumns=cols)
        tree.heading("attr", text="Характеристика")
        tree.column("attr", width=160, anchor="w", stretch=False)
        for i, l in enumerate(items):
            name = (l.model_name or clean_display_title(l.title))[:22]
            tree.heading(f"c{i}", text=f"{i + 1}. {name}")
            tree.column(f"c{i}", width=200, anchor="w", stretch=True)

        specs = [l.specs or {} for l in items]
        fmt = self._fmt_price
        risk_ctx = self._risk_context()
        risks = [assess_listing_risk(l, risk_ctx) for l in items]

        def fmtv(v, suf=""):
            return f"{v}{suf}" if v else "—"

        prices = [l.price for l in items]
        devs = [round(l.deviation, 1) if l.market_price else None for l in items]
        mats = [screen_score({"matrix": s.get("matrix")})
                if s.get("matrix") else None for s in specs]
        cpus = [cpu_power(s) if s.get("cpu") else None for s in specs]
        gpus = [gpu_power(s) if s.get("gpu") else None for s in specs]
        brights = [s.get("brightness") for s in specs]
        ratings = [l.seller_rating for l in items]
        reviews = [l.seller_reviews for l in items]
        photos = [len(l.images or []) for l in items]

        best = {
            "price": self._best_marks(prices, "min"),
            "dev": self._best_marks(devs, "max"),
            "mat": self._best_marks(mats, "max"),
            "bright": self._best_marks(brights, "max"),
            "cpu": self._best_marks(cpus if any(cpus) else [], "max"),
            "gpu": self._best_marks(gpus if any(gpus) else [], "max"),
            "ram": self._best_marks([s.get("ram") for s in specs], "max"),
            "storage": self._best_marks([s.get("storage") for s in specs],
                                        "max"),
            "rating": self._best_marks(ratings, "max"),
            "reviews": self._best_marks(reviews, "max"),
            "photos": self._best_marks(photos, "max"),
            "risk": self._best_marks([r.score for r in risks], "min"),
        }

        def verdicts_for(i: int, l: Listing, s: dict, r) -> str:
            out: list[str] = []
            if l.market_price and l.deviation >= 5:
                if r.level == "high":
                    out.append("цена ниже рынка, но есть риски")
                else:
                    out.append(f"дешевле рынка на {l.deviation:.0f}%")
            if len(best["price"]) == 1 and i in best["price"]:
                out.append("самая низкая цена")
            if (len(best["dev"]) == 1 and i in best["dev"]
                    and l.market_price):
                out.append("лучшая выгода")
            if len(best["cpu"]) == 1 and i in best["cpu"]:
                out.append("мощнее процессор")
            if len(best["gpu"]) == 1 and i in best["gpu"]:
                out.append("мощнее видеокарта")
            if len(best["ram"]) == 1 and i in best["ram"]:
                out.append("больше RAM")
            if len(best["storage"]) == 1 and i in best["storage"]:
                out.append("больше SSD")
            if len(best["mat"]) == 1 and i in best["mat"]:
                out.append("лучше матрица")
            if len(best["bright"]) == 1 and i in best["bright"]:
                out.append("ярче экран")
            if (len(best["risk"]) == 1 and i in best["risk"]
                    and any(x.score for x in risks)):
                out.append("меньше рисков")
            if r.level == "clean":
                out.append("без явных рисков")
            if not l.is_company and not r.reseller:
                out.append("частный продавец")
            return "; ".join(out[:4]) if out else "—"

        def short_flag(f) -> str:
            if f.code == "reseller":
                return "признаки перекупа/магазина"
            text = f.text
            return text if len(text) <= 58 else text[:57] + "…"

        def risk_reasons(r) -> str:
            if not r.flags:
                return "—"
            picked = [short_flag(f) for f in r.flags[:2]]
            if r.reseller and "признаки перекупа/магазина" not in picked:
                picked.append("признаки перекупа/магазина")
            text = "; ".join(picked)
            return text if len(text) <= 150 else text[:149] + "…"

        rows = [
            ("Цена", [f"{fmt(l.price)} ₽" for l in items], best["price"]),
            ("Выгода (дешевле рынка)",
             [f"{l.deviation:+.1f}%" if l.market_price else "—"
              for l in items], best["dev"]),
            ("🛡 Риск", [r.short_label for r in risks], best["risk"]),
            ("Что насторожило", [risk_reasons(r) for r in risks], set()),
            ("Сильные стороны",
             [verdicts_for(i, l, specs[i], risks[i])
              for i, l in enumerate(items)], set()),
            ("Рыночная цена",
             [f"{fmt(l.market_price)} ₽" if l.market_price else "—"
              for l in items], set()),
            ("Модель", [l.model_name or "—" for l in items], set()),
            ("Город", [l.location or "—" for l in items], set()),
            ("Год", [str(s.get("year") or "—") for s in specs],
             self._best_marks([s.get("year") for s in specs], "max")),
            ("Диагональ",
             [f"{s['diagonal']}\"" if s.get("diagonal") else "—"
              for s in specs], set()),
            ("Матрица",
             [str(s["matrix"]).upper() if s.get("matrix") else "—"
              for s in specs], best["mat"]),
            ("Яркость", [fmtv(s.get("brightness"), " нит") for s in specs],
             best["bright"]),
            ("Разрешение", [s.get("resolution") or "—" for s in specs], set()),
            ("Процессор", [s.get("cpu") or "—" for s in specs], best["cpu"]),
            ("RAM", [fmtv(s.get("ram"), " ГБ") for s in specs],
             best["ram"]),
            ("Накопитель", [fmtv(s.get("storage"), " ГБ") for s in specs],
             best["storage"]),
            ("Видеокарта", [s.get("gpu") or "—" for s in specs],
             best["gpu"]),
            ("Продавец",
             [(l.seller_name or "—")
              + (" (компания)" if l.is_company else " (частное)")
              for l in items], set()),
            ("Рейтинг", [fmtv(l.seller_rating) for l in items],
             best["rating"]),
            ("Отзывы", [fmtv(l.seller_reviews) for l in items],
             best["reviews"]),
            ("Фото", [str(n) for n in photos], best["photos"]),
            ("Дата", [l.date_text or "—" for l in items], set()),
        ]
        for label, vals, best_set in rows:
            shown = []
            for i, v in enumerate(vals):
                if i in best_set and 0 < len(best_set) < len(items):
                    shown.append("★ " + v)
                else:
                    shown.append(v)
            tree.insert("", "end", values=[label] + shown)

    # ------------------------------------------- уточнение характеристик с Авито

    def fetch_current_details(self):
        """Загрузить полные характеристики выбранного объявления."""
        l = self._current
        if not l:
            return
        self.lbl_status.configure(text="Загружаю характеристики с Авито…")
        threading.Thread(target=self._details_worker, args=(l,),
                         daemon=True).start()

    def _details_worker(self, l):
        cached = getattr(l, "_details_data", None)
        if cached is not None:
            self._q.put(("details", l.id, cached))
            return
        details = self.client.fetch_item_details(l.url)
        if details is not None:
            l._details_loaded = True
            l._details_data = details
        self._q.put(("details", l.id, details))

    @staticmethod
    def _needs_details(l, need_year: bool = False) -> bool:
        s = l.specs or {}
        return (not s.get("cpu") or not s.get("gpu")
                or not s.get("diagonal")
                or (need_year and not s.get("year")))

    def start_enrich_details(self):
        """Уточнить характеристики у объявлений, где их не хватает."""
        if self._searching:
            return
        if not self.listings:
            messagebox.showinfo("Характеристики", "Сначала выполните поиск.")
            return
        need_year = self._year_filter_active()
        candidates = [l for l in self.listings
                      if not getattr(l, "_details_loaded", False)
                      and self._needs_details(l, need_year)]
        if not candidates:
            if any(self._needs_details(l, need_year) for l in self.listings):
                messagebox.showinfo(
                    "Характеристики",
                    "Полные карточки уже загружены — недостающих "
                    "характеристик в них не нашлось.")
            else:
                messagebox.showinfo(
                    "Характеристики",
                    "У всех объявлений нужные характеристики уже известны.")
            return
        # сначала те, что видны в таблице, потом остальные
        visible = {id(l) for l in self._filtered()}
        candidates.sort(key=lambda l: (0 if id(l) in visible else 1, l.price))
        targets = candidates[:ENRICH_BATCH]
        self._enrich_cancel.set()   # отменяем старое фоновое уточнение
        self._enrich_cancel = threading.Event()
        self._enrich_seq += 1
        seq = self._enrich_seq
        self._cancel.clear()
        self._enriching = True
        self.btn_search.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self._set_stop_visible(True)
        self.progress.set(0)
        self.progress.start()
        self.lbl_status.configure(
            text=f"📐 Уточняю характеристики: 0/{len(targets)}…")
        threading.Thread(
            target=self._enrich_worker,
            args=(targets, self._enrich_cancel, need_year, seq),
            daemon=True).start()

    def _start_auto_enrich(self):
        """Автоматически уточнить характеристики для объявлений, где их нет."""
        need_year = self._year_filter_active()
        targets = [l for l in self.listings
                   if not getattr(l, "_details_loaded", False)
                   and self._needs_details(l, need_year)]
        targets.sort(key=lambda l: (-(l.deviation or 0), l.price))
        targets = targets[:ENRICH_BATCH]
        if not targets:
            return
        self._enrich_cancel = threading.Event()
        self._enrich_seq += 1
        seq = self._enrich_seq
        self._enriching = True
        self.btn_stop.configure(state="normal")
        self._set_stop_visible(True)
        threading.Thread(
            target=self._enrich_worker,
            args=(targets, self._enrich_cancel, need_year, seq),
            daemon=True).start()

    def _enrich_worker(self, targets, cancel_event=None, need_year=False,
                       seq=None):
        cancel = cancel_event or self._cancel
        total = len(targets)
        ok = 0
        fails = 0
        processed = 0

        def fetch_one(l):
            if cancel.is_set():
                return l, None
            cached = getattr(l, "_details_data", None)
            if cached is not None:
                return l, cached
            try:
                return l, self.client.fetch_item_details(l.url)
            except Exception:
                return l, None

        if not targets:
            self._q.put(("enrich_done", 0, 0, seq))
            return
        workers = min(ENRICH_WORKERS, max(1, total))
        executor = None
        try:
            executor = ThreadPoolExecutor(
                max_workers=workers, thread_name_prefix="avito-detail")
            futures = [executor.submit(fetch_one, l) for l in targets]
            pending = set(futures)
            for fut in as_completed(futures):
                if cancel.is_set() or (seq is not None
                                       and seq != self._enrich_seq):
                    for f in pending:
                        f.cancel()
                    break
                pending.discard(fut)
                try:
                    l, details = fut.result()
                except Exception:
                    continue
                processed += 1
                self._q.put(("enrich_progress",
                             f"📐 Уточняю характеристики {processed}/{total}: "
                             f"{clean_display_title(l.title)[:40]}…",
                             processed, total))
                if details is None:
                    fails += 1
                    if fails >= 2:
                        for f in pending:
                            f.cancel()
                        break  # Авито притормозил — прекращаем уточнение
                    continue
                fails = 0
                l._details_loaded = True
                l._details_data = details
                full_desc = details.get("description") or ""
                if is_part_listing(l.title, full_desc or l.description):
                    self._q.put(("found_part", l.id))
                    continue
                apply_item_details(l, details)
                new_model = extract_model_display(l.title, l.description)
                if new_model and new_model != "—":
                    l.model_name = new_model
                    try:
                        l.model_key = model_key(f"{l.title} {new_model}")
                    except Exception:
                        pass
                if need_year and not (l.specs or {}).get("year"):
                    self._q.put(("enrich_progress",
                                 f"🔎 Ищу год выпуска: "
                                 f"{clean_display_title(l.title)[:35]}…",
                                 processed, total))
                    try:
                        y = lookup_web_year(
                            l.model_name, l.title, l.description,
                            (l.specs or {}).get("cpu") or "")
                    except Exception:
                        y = None
                    if y:
                        l.specs["year"] = y
                if ((l.specs or {}).get("diagonal")
                        or (l.specs or {}).get("gpu")
                        or (l.specs or {}).get("cpu")
                        or (need_year and (l.specs or {}).get("year"))):
                    ok += 1
                self._q.put(("enrich_item_done", l.id))
        finally:
            if executor is not None:
                executor.shutdown(wait=False, cancel_futures=True)
        self._q.put(("enrich_done", ok, total, seq))

    # ------------------------------------------------------------- вход в Авито

    def start_browser_login(self):
        """Выбор браузера и вход в Авито с сохранением сессии."""
        if self._searching:
            return
        installed = browser_registry.detect_installed()
        if not installed:
            messagebox.showerror(
                "Вход в Авито",
                "Не найден ни один поддерживаемый браузер.\n"
                "Поддерживаются: Chrome, Chromium, Vivaldi, Brave, Edge, "
                "Яндекс Браузер, Opera, Firefox.")
            return
        self._show_browser_chooser(installed)

    def _show_browser_chooser(self, installed):
        p = self.palette
        dlg = ctk.CTkToplevel(self)
        dlg.title("Вход в Авито — выбор браузера")
        dlg.geometry(f"460x{160 + 46 * len(installed)}")
        dlg.attributes("-topmost", True)
        dlg.configure(fg_color=p["bg"])
        ctk.CTkLabel(dlg, text="В каком браузере войти в Авито?",
                     font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=p["text"]).pack(padx=20, pady=(16, 4))
        ctk.CTkLabel(dlg, text="Для Chrome и подобных браузер их нужно закрыть.\n"
                               "Firefox можно не закрывать — возьмём сессию из него.",
                     font=ctk.CTkFont(size=12), text_color=p["muted"],
                     justify="center").pack(padx=20, pady=(0, 8))
        for b in installed:
            suffix = "  ·  взять сессию из профиля" if b.family == "firefox" else ""
            self._ui_btn(
                dlg, f"{b.title}{suffix}",
                command=lambda br=b: self._choose_browser(dlg, br),
                variant="primary", height=36
            ).pack(fill="x", padx=24, pady=3)
        self._ui_btn(dlg, "Отмена", command=dlg.destroy,
                     variant="secondary", height=30).pack(padx=24, pady=(8, 12))

    def _choose_browser(self, dlg, browser):
        dlg.destroy()
        if browser.family == "chromium":
            self._begin_chromium_login(browser)
        else:
            self._begin_firefox_login(browser)

    # -------------------------------------------------- Chromium-семейство

    def _begin_chromium_login(self, browser):
        if browser.is_running():
            messagebox.showinfo(
                "Вход в Авито",
                f"Сначала закрой {browser.title} (все его окна), "
                "затем нажми «Войти в Авито» ещё раз.\n\n"
                "Так куки твоей сессии будут актуальными.")
            return
        profile = browser.config_dir()
        if not profile:
            messagebox.showinfo(
                "Вход в Авито",
                f"Профиль {browser.title} не найден.\n"
                f"Запусти {browser.title} хотя бы раз и повтори.")
            return
        self._login_browser = browser
        self._login_browser_title = browser.title
        self._login_ready = threading.Event()
        self._login_dialog = None
        self._cancel.clear()
        self._set_searching(True)
        threading.Thread(target=self._login_worker, args=(browser, profile),
                         daemon=True).start()

    def _login_worker(self, browser, profile_src):
        browser_proc = None
        profile_tmp = None
        try:
            self._q.put(("login_status",
                         f"Готовлю {browser.title} для входа в Авито…"))
            exe = browser.find_binary()
            if not exe:
                self._q.put(("login_error",
                             f"{browser.title} не найден в системе."))
                return
            if not os.path.isdir(profile_src):
                self._q.put(("login_error",
                             f"Профиль {browser.title} не найден: {profile_src}"))
                return
            profile_tmp = os.path.join(tempfile.gettempdir(),
                                       f"avito-hunter-{browser.key}-copy")
            if os.path.exists(profile_tmp):
                shutil.rmtree(profile_tmp, ignore_errors=True)
            shutil.copytree(profile_src, profile_tmp,
                            ignore=shutil.ignore_patterns(
                                "Cache", "Code Cache", "GPUCache",
                                "Service Worker", "DawnCache", "GrShaderCache",
                                "Crashpad", "component_crx_cache",
                                "BrowserMetrics", "CertificateRevocation",
                                "Sessions", "Current Session", "Last Session",
                                "Current Tabs", "Last Tabs"))
            if os.name != "nt":
                subprocess.run(["pkill", "-f", "remote-debugging-port=9222"])
            time.sleep(1)
            browser_proc = subprocess.Popen(
                [exe, "--remote-debugging-port=9222",
                 f"--user-data-dir={profile_tmp}", "--no-first-run",
                 "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            ready = False
            for _ in range(60):
                try:
                    requests.get("http://127.0.0.1:9222/json/version", timeout=2)
                    ready = True
                    break
                except Exception:
                    time.sleep(0.5)
            if not ready:
                self._q.put(("login_error",
                             f"Не удалось запустить {browser.title}."))
                return

            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            cdp = pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
            try:
                page = cdp.contexts[0].new_page()
                page.goto("https://www.avito.ru/", wait_until="domcontentloaded",
                          timeout=60000)
                page.wait_for_timeout(3000)
                self._q.put(("login_status",
                             "Войди в Авито в открывшемся окне и нажми «Готово»."))
                self._q.put(("login_ask_ready",))
                deadline = time.time() + 600  # 10 минут на вход
                while time.time() < deadline and not self._login_ready.is_set():
                    if self._cancel.is_set():
                        self._q.put(("login_error", "Вход отменён."))
                        return
                    time.sleep(2)
                    try:
                        html = page.content()
                        if ("Вход и регистрация" not in html
                                and "captcha" not in html.lower()):
                            time.sleep(2)  # даём странице дорисоваться
                            break
                    except Exception:
                        pass
                cookies = cdp.contexts[0].cookies()
                avito = [c for c in cookies
                         if "avito" in (c.get("domain") or "")]
                n = self._save_session_cookies(avito)
                self._q.put(("login_done", n))
            finally:
                cdp.close()
                pw.stop()
        except Exception as exc:  # noqa: BLE001
            self._q.put(("login_error", f"Ошибка входа: {exc}"))
        finally:
            if browser_proc:
                try:
                    browser_proc.terminate()
                except Exception:
                    pass
            # не оставляем копию профиля с куками на диске
            if profile_tmp and os.path.isdir(profile_tmp):
                shutil.rmtree(profile_tmp, ignore_errors=True)

    # -------------------------------------------------------------- Firefox

    def _begin_firefox_login(self, browser):
        # 1) если в профиле Firefox уже есть сессия Авито — берём её
        found = browser_registry.find_firefox_session()
        if found:
            _prof, cookies = found
            n = self._save_session_cookies(cookies)
            self._reload_session_cookies()
            self.lbl_status.configure(
                text=f"Сессия взята из Firefox ({n} кук) ✓ — "
                     f"поиск идёт с твоего аккаунта Авито.")
            messagebox.showinfo(
                "Вход в Авито",
                f"Сессия взята из твоего Firefox ({n} кук).\n"
                "Firefox можно не закрывать. Теперь поиск идёт с твоего "
                "аккаунта Авито.")
            return
        # 2) сессии нет — предлагаем открыть Firefox и войти
        if not messagebox.askyesno(
                "Вход в Авито через Firefox",
                "В профиле Firefox не нашлось входа в Авито.\n"
                "Открыть Firefox, чтобы войти в аккаунт?"):
            return
        self._login_browser = browser
        self._login_browser_title = browser.title
        self._login_ready = threading.Event()
        self._login_dialog = None
        self._cancel.clear()
        self._set_searching(True)
        threading.Thread(target=self._firefox_login_worker, args=(browser,),
                         daemon=True).start()

    def _firefox_login_worker(self, browser):
        proc = None
        prof = None
        try:
            self._q.put(("login_status",
                         "Запускаю Firefox для входа в Авито…"))
            exe = browser.find_binary()
            if not exe:
                self._q.put(("login_error", "Firefox не найден в системе."))
                return
            prof = browser_registry.firefox_temp_profile()
            proc = subprocess.Popen(
                [exe, "--no-remote", "--profile", prof,
                 "https://www.avito.ru/"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(6)
            self._q.put(("login_status",
                         "Войди в Авито в открывшемся Firefox и нажми «Готово»."))
            self._q.put(("login_ask_ready",))
            deadline = time.time() + 600
            while time.time() < deadline and not self._login_ready.is_set():
                if self._cancel.is_set():
                    self._q.put(("login_error", "Вход отменён."))
                    return
                time.sleep(1)
            time.sleep(1.5)  # даём Firefox дописать cookies.sqlite
            cookies = []
            for _ in range(5):
                cookies = browser_registry.read_firefox_cookies(prof)
                if cookies:
                    break
                time.sleep(1)
            if not cookies:
                self._q.put(("login_error",
                             "Не удалось найти куки Авито в Firefox.\n"
                             "Попробуй ещё раз и убедись, что вошёл в аккаунт."))
                return
            n = self._save_session_cookies(cookies)
            self._q.put(("login_done", n))
        except Exception as exc:  # noqa: BLE001
            self._q.put(("login_error", f"Ошибка входа: {exc}"))
        finally:
            if proc:
                try:
                    proc.terminate()
                except Exception:
                    pass
            if prof and os.path.isdir(prof):
                shutil.rmtree(prof, ignore_errors=True)

    # ------------------------------------------------------------ общее

    def _save_session_cookies(self, avito_cookies: list) -> int:
        with open(COOKIES_PATH, "w", encoding="utf-8") as f:
            json.dump(avito_cookies, f, ensure_ascii=False, indent=1)
        os.chmod(COOKIES_PATH, 0o600)
        return len(avito_cookies)

    def _reload_session_cookies(self) -> int:
        try:
            self.client.session.cookies.clear()
        except Exception:
            pass
        return self._load_session_cookies()

    def _show_login_dialog(self):
        if self._login_dialog:
            return
        title = getattr(self, "_login_browser_title", "браузере")
        p = self.palette
        dlg = ctk.CTkToplevel(self)
        dlg.title("Вход в Авито")
        dlg.geometry("460x200")
        dlg.attributes("-topmost", True)
        dlg.configure(fg_color=p["bg"])
        ctk.CTkLabel(
            dlg, text=f"В открывшемся окне {title} войди в Авито\n"
                      f"(если ещё не вошёл), затем нажми «Готово».",
            font=ctk.CTkFont(size=14), text_color=p["text"]).pack(
            padx=20, pady=(24, 12))
        self._ui_btn(dlg, "✅ Готово — сохранить сессию",
                     command=self._login_finish, variant="primary",
                     height=40).pack(padx=20, pady=6)
        self._login_dialog = dlg

    def _login_finish(self):
        if self._login_dialog:
            self._login_dialog.destroy()
            self._login_dialog = None
        self._login_ready.set()

    def reset_data(self):
        """Удалить сессию и настройки (перед передачей программы другому)."""
        if not messagebox.askyesno(
                "Сбросить данные",
                "Будут удалены:\n"
                "• сессия входа в Авито (session_cookies.json)\n"
                "• сохранённые фильтры и прокси (config.json)\n"
                "• избранные объявления (favorites.json)\n"
                "• профиль браузерного режима (browser_profile/)\n\n"
                "После этого программу можно безопасно передавать другому "
                "человеку — твой аккаунт Авито ему не достанется.\n\n"
                "Продолжить?"):
            return
        for path in (COOKIES_PATH, CONFIG_PATH, FAVORITES_PATH):
            try:
                os.remove(path)
            except OSError:
                pass
        try:
            shutil.rmtree(BROWSER_PROFILE_DIR, ignore_errors=True)
        except Exception:
            pass
        self.favorites.clear()
        self._refresh_favorites()
        _tmpdir = tempfile.gettempdir()
        shutil.rmtree(os.path.join(_tmpdir, "avito-hunter-firefox-profile"),
                      ignore_errors=True)
        try:
            import glob as _glob
            for d in _glob.glob(os.path.join(_tmpdir, "avito-hunter-*-copy")):
                shutil.rmtree(d, ignore_errors=True)
        except Exception:
            pass
        self.client.session.cookies.clear()
        self.lbl_status.configure(
            text="Данные удалены ✓ — программа чистая, можно передавать.")

    def show_help(self):
        """Краткая инструкция для новичка."""
        messagebox.showinfo(
            "Как пользоваться Avito Hunter",
            "1. Выбери город, бренд, серию (и модель, если нужно).\n"
            "   Несколько городов: кнопка 🌍 или через запятую\n"
            "   (Москва, Санкт-Петербург, Казань).\n"
            "2. Задай фильтры: цена, диагональ, RAM.\n"
            "3. Нажми «🔍 Поиск».\n\n"
            "Что покажет программа:\n"
            "• Вкладка «Все объявления» — полный список.\n"
            "• Вкладка «🏆 Топ выгодных» — самые недооценённые:\n"
            "  насколько цена ниже средней по такой же модели.\n"
            "  При равной выгоде выше стоит ноут с процессором\n"
            "  мощнее, затем — с экраном лучше (матрица + яркость).\n"
            "• Клик по строке — фото, описание, характеристики и\n"
            "  проверка на риски: мало фото, дефекты, предоплата,\n"
            "  подозрительное описание, признаки перекупа/магазина.\n"
            "• «📄 Экспорт» — CSV, Excel (XLSX) или HTML-отчёт.\n"
            "• В избранном выбери 2–4 объявления (Ctrl+клик) —\n"
            "  появится подробное сравнение с рисками и плюсами.\n"
            "• «↗ Открыть на Авито» — перейти на само объявление.\n\n"
            "Оформление (Современный / Классический / Aoi) можно\n"
            "сменить в панели фильтров — выбор сохраняется.\n"
            "Новая версия проверяется в фоне; если она есть, сверху\n"
            "появится кнопка «⬆ Доступна …».\n\n"
            "Если Авито начнёт блокировать — нажми\n"
            "«👤 Войти в Авито (обновить сессию)».")

    # ------------------------------------------------------------- конфиг

    def _save_config(self):
        cfg = {
            "city": self.var_city.get(),
            "brand": self.var_brand.get(),
            "series": self.var_series.get(),
            "model": self.var_model.get(),
            "pmin": self.var_pmin.get(),
            "pmax": self.var_pmax.get(),
            "dmin": self.var_dmin.get(),
            "dmax": self.var_dmax.get(),
            "ymin": self.var_ymin.get(),
            "ymax": self.var_ymax.get(),
            "ram": self.var_ram.get(),
            "pages": self.var_pages.get(),
            "private": self.var_private.get(),
            "photos": self.var_photos.get(),
            "browser": self.var_browser.get(),
            "min_benefit": self.var_min_benefit.get(),
            "proxy": self.var_proxy.get(),
            "theme": self.theme_key,
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.chmod(CONFIG_PATH, 0o600)
        except OSError:
            pass

    def _load_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        for key, var in (
            ("city", self.var_city), ("brand", self.var_brand),
            ("series", self.var_series), ("model", self.var_model),
            ("pmin", self.var_pmin), ("pmax", self.var_pmax),
            ("dmin", self.var_dmin), ("dmax", self.var_dmax),
            ("ymin", self.var_ymin), ("ymax", self.var_ymax),
            ("ram", self.var_ram), ("pages", self.var_pages),
            ("proxy", self.var_proxy),
        ):
            if cfg.get(key):
                var.set(str(cfg[key]))
        # «Мин. выгода»: новый формат — подпись («от 5%»), старый — число
        mb = cfg.get("min_benefit")
        if mb:
            label = str(mb)
            if label not in BENEFIT_MAP and label.isdigit():
                label = f"от {label}%"
            if label in BENEFIT_MAP:
                self.var_min_benefit.set(label)
        self.var_private.set(bool(cfg.get("private", True)))
        self.var_photos.set(bool(cfg.get("photos", False)))
        self.var_browser.set(bool(cfg.get("browser", False)))
        # синхронизируем список серий под загруженный бренд
        brand = self.var_brand.get()
        if brand in SERIES_BY_BRAND:
            self.series_box.configure(values=SERIES_BY_BRAND[brand])
        self._update_model_choices()


def run():
    app = App()
    app.mainloop()
