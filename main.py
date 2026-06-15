r"""
LaunchPad v4.3 — анимация появления, .lnk через pythoncom, автооткрытие после смены темы.

Features:
- Fade-in анимация при открытии окна настроек (0.3 сек)
- Смена темы без перезапуска процесса и без повторного запуска программ
- Окно настроек автоматически открывается после смены темы
- resolve_shortcut() для .lnk → .exe при добавлении, иконке и запуске
- Улучшенная иконка приложения с градиентом
- CtkTheme с (light, dark) + авто-адаптация
- ComboBox для темы (Авто/Светлая/Тёмная)
- Синий акцент #3390ec
- Cards с border, скруглениями
- Mutex single instance
- Drag & drop (tkinterDnD2)
- Профили, админ-режим, toast-уведомления
- HD иконки через SHGetFileInfoW
- By DiscoD3979
"""

import os, sys, time, json, logging, threading, queue, configparser, subprocess, ctypes, winreg
from pathlib import Path
from typing import Optional, Any

import pystray  # type: ignore[import-untyped]
from PIL import Image, ImageDraw, ImageTk
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as ctk
import win32gui, win32ui, win32con
from tkinterdnd2 import DND_FILES, TkinterDnD

from ctk_theme import CtkTheme, ctk_theme_for_platform
from win32_theme import is_windows_dark_theme

# Single instance
MUTEX_NAME = "LaunchPad_DiscoD3979_Mutex"
_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
if _mutex and ctypes.windll.kernel32.GetLastError() == 183:
    ctypes.windll.user32.MessageBoxW(None, "LaunchPad уже запущен!\nПроверьте системный трей.", "LaunchPad", 0)
    sys.exit(0)

APP_NAME = "LaunchPad"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home() / ".config")) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "launchpad.ini"
LOG_FILE = CONFIG_DIR / "launchpad.log"
ICON_PATH = Path(__file__).parent / "icon.png"
CUSTOM_ICON_PATH = CONFIG_DIR / "custom_icon.png"
AUTOSTART_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Run"

DEFAULT_CONFIG = """[Settings]
AutoExitSeconds = 120
FirstRun = true
Appearance = auto
Autostart = false
ActiveProfile = Default

[Profile_Default]
count = 0
"""

# Globals
_tk_images: list[Any] = []
_config: Optional["Config"] = None
_tray: Any = None
_exit_timer: Optional[threading.Timer] = None
_settings_queue: queue.Queue = queue.Queue()
_win: Any = None
_theme: CtkTheme = ctk_theme_for_platform()
_shell32 = ctypes.windll.shell32
_recreate_requested: bool = False
_window_gen: int = 0

def _tc(colors: tuple) -> str:
    """Return light or dark color from tuple based on current appearance."""
    return colors[0] if ctk.get_appearance_mode() == "Light" else colors[1]

CONFIG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"), logging.StreamHandler(sys.stdout)])
log = logging.getLogger(APP_NAME)

# ===== Theme =====
def _apply_theme(mode: str):
    global _theme
    if mode == "auto":
        ctk.set_appearance_mode("system" if is_windows_dark_theme() else "Light")
    elif mode == "light":
        ctk.set_appearance_mode("Light")
    else:
        ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")
    _theme = ctk_theme_for_platform()

def _set_autostart(enabled: bool):
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE)
        if enabled:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" "{Path(__file__).resolve()}"')
        else:
            try: winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError: pass
        winreg.CloseKey(k)
    except Exception as e: log.error("Autostart failed: %s", e)

# ===== Config =====
APPEARANCE_OPTIONS = ["Авто", "Светлая", "Тёмная"]
APPEARANCE_MAP = {"auto": "Авто", "light": "Светлая", "dark": "Тёмная"}
APPEARANCE_REV = {"Авто": "auto", "Светлая": "light", "Тёмная": "dark"}

class Config:
    def __init__(self):
        self._config = configparser.ConfigParser()
        self.auto_exit_seconds: int = 120
        self.first_run: bool = True
        self.appearance: str = "auto"
        self.autostart: bool = False
        self.active_profile: str = "Default"
        self.profiles: dict[str, list[tuple[str, bool]]] = {"Default": []}
        self._ensure_file(); self.load()
    def _ensure_file(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if not CONFIG_FILE.exists(): CONFIG_FILE.write_text(DEFAULT_CONFIG, encoding="utf-8")
    def load(self):
        self._config.read(CONFIG_FILE, encoding="utf-8")
        r = self._config.get("Settings", "AutoExitSeconds", fallback="120")
        try: self.auto_exit_seconds = max(10, min(600, int(r)))
        except: self.auto_exit_seconds = 120
        self.first_run = self._config.getboolean("Settings", "FirstRun", fallback=True)
        self.appearance = self._config.get("Settings", "Appearance", fallback="auto")
        self.autostart = self._config.getboolean("Settings", "Autostart", fallback=False)
        self.active_profile = self._config.get("Settings", "ActiveProfile", fallback="Default")
        self.profiles.clear()
        for s in self._config.sections():
            if s.startswith("Profile_"):
                name = s[8:]; progs = []
                for i in range(self._config.getint(s, "count", fallback=0)):
                    p = self._config.get(s, f"program_{i}", fallback="")
                    a = self._config.getboolean(s, f"admin_{i}", fallback=False)
                    if p.strip(): progs.append((p.strip(), a))
                self.profiles[name] = progs
        if "Default" not in self.profiles: self.profiles["Default"] = []
        log.info("Config: %d profiles, active=%s, appearance=%s", len(self.profiles), self.active_profile, self.appearance)
    def save(self):
        self._config.clear()
        self._config["Settings"] = {"AutoExitSeconds": str(self.auto_exit_seconds), "FirstRun": str(self.first_run).lower(),
            "Appearance": self.appearance, "Autostart": str(self.autostart).lower(), "ActiveProfile": self.active_profile}
        for n, p in self.profiles.items():
            s = f"Profile_{n}"; self._config[s] = {"count": str(len(p))}
            for i, (pa, a) in enumerate(p):
                self._config[s][f"program_{i}"] = pa; self._config[s][f"admin_{i}"] = str(a).lower()
        with open(CONFIG_FILE, "w", encoding="utf-8") as f: self._config.write(f)
    def get_active_programs(self): return self.profiles.get(self.active_profile, [])
    def set_active_programs(self, progs): self.profiles[self.active_profile] = progs
    def rename_profile(self, old, new):
        if old in self.profiles and new not in self.profiles: self.profiles[new] = self.profiles.pop(old)
        if self.active_profile == old: self.active_profile = new
    def delete_profile(self, name):
        if name in self.profiles and name != "Default": del self.profiles[name]
        if self.active_profile == name: self.active_profile = "Default"
    def add_profile(self, name):
        if name not in self.profiles: self.profiles[name] = []

# ===== .lnk resolve =====
def resolve_shortcut(path: str) -> str:
    if not path or not path.lower().endswith(".lnk"):
        return path
    try:
        import pythoncom  # type: ignore[import-untyped]
        pythoncom.CoInitialize()
        try:
            import win32com.client  # type: ignore[import-untyped]
            shell = win32com.client.Dispatch("WScript.Shell")
            shortcut = shell.CreateShortcut(path)
            target = str(shortcut.TargetPath or "").strip()
            return target if target else path
        finally:
            pythoncom.CoUninitialize()
    except Exception as e:
        log.warning("Failed to resolve shortcut %s: %s", path, e)
        return path

def _add_path_resolved(paths: list) -> list:
    result = []
    for p in paths:
        p_clean = p.strip().strip('"')
        if p_clean.lower().endswith(('.exe', '.lnk')):
            result.append((p_clean, False))
    return result

# ===== HD icons =====
class _SHFILEINFOW(ctypes.Structure):
    _fields_ = [("hIcon", ctypes.c_void_p), ("iIcon", ctypes.c_int),
                ("dwAttributes", ctypes.c_uint), ("szDisplayName", ctypes.c_wchar * 260),
                ("szTypeName", ctypes.c_wchar * 80)]

def _get_hires_icon(path: str, size: int = 256):
    try:
        sfi = _SHFILEINFOW()
        gfi = ctypes.windll.shell32.SHGetFileInfoW
        gfi.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.POINTER(_SHFILEINFOW), ctypes.c_uint, ctypes.c_uint]
        gfi.restype = ctypes.c_void_p
        ret = gfi(path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x100 | 0x0)
        if ret and sfi.hIcon:
            hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
            hbmp = win32ui.CreateBitmap(); hbmp.CreateCompatibleBitmap(hdc, size, size)
            hdc_mem = hdc.CreateCompatibleDC(); hdc_mem.SelectObject(hbmp)
            win32gui.DrawIconEx(hdc_mem.GetHandleOutput(), 0, 0, sfi.hIcon, size, size, 0, None, win32con.DI_NORMAL)
            info = hbmp.GetInfo(); bits = hbmp.GetBitmapBits(True)
            img = Image.frombuffer("RGBA", (info["bmWidth"], info["bmHeight"]), bits, "raw", "BGRA", 0, 1)
            win32gui.DestroyIcon(sfi.hIcon); return img
    except: pass

def _get_file_icon(path: str, size: int = 48):
    global _tk_images
    real_path = resolve_shortcut(path)
    img = _get_hires_icon(real_path, 256)
    if img is None:
        try:
            large, small = win32gui.ExtractIconEx(real_path, 0)
            hicon = large[0] if large else small[0]
            if hicon:
                hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
                hbmp = win32ui.CreateBitmap(); hbmp.CreateCompatibleBitmap(hdc, 256, 256)
                hdc_mem = hdc.CreateCompatibleDC(); hdc_mem.SelectObject(hbmp)
                win32gui.DrawIconEx(hdc_mem.GetHandleOutput(), 0, 0, hicon, 256, 256, 0, None, win32con.DI_NORMAL)
                info = hbmp.GetInfo(); bits = hbmp.GetBitmapBits(True)
                img = Image.frombuffer("RGBA", (info["bmWidth"], info["bmHeight"]), bits, "raw", "BGRA", 0, 1)
                win32gui.DestroyIcon(hicon)
        except: pass
    if img:
        img = img.resize((size, size), Image.LANCZOS)
        photo = ImageTk.PhotoImage(img); _tk_images.append(photo); return photo
    letter = Path(path).stem[:1].upper()
    img = Image.new("RGBA", (size, size), "#3390ec")
    d = ImageDraw.Draw(img)
    bb = d.textbbox((0, 0), letter, font=None)
    tw = bb[2]-bb[0]; th = bb[3]-bb[1]
    d.text(((size-tw)//2-bb[0], (size-th)//2-bb[1]), letter, fill="#ffffff")
    photo = ImageTk.PhotoImage(img); _tk_images.append(photo); return photo

# ===== Launcher =====
def launch_programs(cfg: Config, icon: Any, *, delay: float = 1.0):
    progs = cfg.get_active_programs(); log.info("--- Launching %d programs ---", len(progs))
    results = []
    for path, admin in progs:
        real_path = resolve_shortcut(path)
        try:
            if admin:
                ok = _shell32.ShellExecuteW(None, "runas", real_path, None, None, 1)
                if ok <= 32: raise OSError("Admin failed")
            else:
                ok = _shell32.ShellExecuteW(None, "open", real_path, None, None, 1)
                if ok <= 32: raise OSError("ShellExecuteW failed")
            results.append((real_path, True, ""))
        except Exception as e:
            results.append((path, False, str(e)))
        if delay > 0: time.sleep(delay)
    time.sleep(2)
    ok = sum(1 for r in results if r[1]); fail = len(results) - ok
    parts = [f"Запущено: {ok}/{len(results)}"]
    if fail > 0: parts.append(f"Ошибки: {', '.join(Path(r[0]).stem for r in results if not r[1])}")
    try: icon.notify(title="LaunchPad", message=" | ".join(parts))
    except: pass

# ===== App icon =====
def _create_fancy_icon(size=256):
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, size-1, size-1], radius=size//5, fill=(50, 80, 200, 255))
    d.rounded_rectangle([size//10, size//10, size*9//10, size*9//10], radius=size//6, fill=(70, 110, 230, 180))
    d.rounded_rectangle([size//8, size//8, size*7//8, size*7//8], radius=size//8, outline=(255, 255, 255, 220), width=size//20)
    tri_x, tri_y = size//3, size//2
    d.polygon([(tri_x, tri_y-size//4), (tri_x, tri_y+size//4), (tri_x+size//3, tri_y)], fill=(255, 255, 255, 240))
    return img

def _ensure_or_create_icon() -> Path:
    if CUSTOM_ICON_PATH.exists(): return CUSTOM_ICON_PATH
    icon = ICON_PATH
    if icon.exists(): return icon
    img = _create_fancy_icon(256).resize((64, 64), Image.LANCZOS)
    img.save(icon, "PNG"); return icon

# ===== Timer & tray =====
def start_exit_timer():
    global _exit_timer; cancel_exit_timer()
    if _config: _exit_timer = threading.Timer(_config.auto_exit_seconds, _on_auto_exit); _exit_timer.daemon = True; _exit_timer.start()
def cancel_exit_timer():
    global _exit_timer
    if _exit_timer: _exit_timer.cancel(); _exit_timer = None
def _on_auto_exit():
    if _tray: _tray.stop()
    if _win: _win.quit()
def on_settings(icon, item):
    cancel_exit_timer()
    try:
        if _win and _win.winfo_exists():
            _win.deiconify(); _win.lift(); _win.focus_force(); return
    except: pass
    _settings_queue.put("open")
def on_launch(icon, item):
    if _config: threading.Thread(target=launch_programs, args=(_config, icon), daemon=True).start()
def on_exit(icon, item):
    cancel_exit_timer(); icon.stop()
    if _win: _win.quit()
def _tray_loop():
    global _tray
    ip = _ensure_or_create_icon(); img = Image.open(ip)
    menu = pystray.Menu(pystray.MenuItem("Настройки", on_settings), pystray.MenuItem("Запустить сейчас", on_launch),
                         pystray.Menu.SEPARATOR, pystray.MenuItem("Выход", on_exit))
    _tray = pystray.Icon(APP_NAME, img, APP_NAME, menu); _tray.run()

# ===== Fade-in animation =====
def _fade_in(win: Any, duration_ms: int = 300):
    """Smooth alpha fade-in for a Toplevel/Tk window."""
    steps = max(10, duration_ms // 30)
    alpha_step = 1.0 / steps
    win.attributes("-alpha", 0.0)
    win.update()

    def _fade(step: int = 1):
        if step > steps:
            win.attributes("-alpha", 1.0)
            return
        win.attributes("-alpha", alpha_step * step)
        win.after(30, lambda: _fade(step + 1))

    _fade()

# ===== Window =====
class LaunchPadWin(TkinterDnD.Tk):
    def __init__(self, *args, **kwargs):
        TkinterDnD.Tk.__init__(self, *args, **kwargs)
        _apply_theme(_config.appearance if _config else "auto")

def _build_window():
    global _config, _tk_images
    win = LaunchPadWin()
    win.title(APP_NAME); win.geometry("900x650"); win.minsize(800, 550)
    win.configure(bg=_tc(_theme.bg))

    _ensure_or_create_icon()
    try: itk = tk.PhotoImage(file=str(_ensure_or_create_icon())); _tk_images.append(itk); win.iconphoto(False, itk)
    except: pass

    mf = ctk.CTkFrame(win, fg_color=_theme.bg); mf.pack(fill=tk.BOTH, expand=True); mf.focus_set()

    # --- Top bar ---
    tb = ctk.CTkFrame(mf, fg_color="transparent"); tb.pack(fill=tk.X, padx=24, pady=(16, 0))
    pv = tk.StringVar(value=_config.active_profile if _config else "Default")
    def on_pc(*_):
        if _config: _config.active_profile = pv.get(); _rebuild()
    pv.trace_add("write", on_pc)
    pm = ctk.CTkOptionMenu(tb, variable=pv, values=list(_config.profiles.keys()) if _config else ["Default"],
        font=(_theme.ui_font_family, 13, "bold"), fg_color=_tc(_theme.field_bg),
        button_color=_tc(_theme.tg_blue), button_hover_color=_tc(_theme.tg_blue_hover),
        dropdown_font=(_theme.ui_font_family, 12)); pm.pack(side=tk.LEFT)
    def prc(e):
        if not _config: return
        m = tk.Menu(win, tearoff=0, bg=_tc(_theme.field_bg), fg=_tc(_theme.text_primary),
                    activebackground=_tc(_theme.tg_blue), activeforeground="#ffffff")
        m.add_command(label="Добавить профиль", command=lambda: _ap())
        m.add_command(label="Переименовать", command=lambda: _rp(pv.get()))
        if pv.get() != "Default": m.add_command(label="Удалить", command=lambda: _dp(pv.get()))
        m.post(e.x_root, e.y_root)
    pm.bind("<Button-3>", prc)

    appearance_var = ctk.StringVar(value=APPEARANCE_MAP.get(_config.appearance if _config else "auto", "Авто"))
    def on_appearance_change(choice: str):
        if _config:
            _config.appearance = APPEARANCE_REV.get(choice, "auto")
            _config.save(); _apply_theme(_config.appearance)
            _request_recreate_window()
    ctk.CTkComboBox(tb, values=APPEARANCE_OPTIONS, variable=appearance_var, width=110, height=28,
        font=(_theme.ui_font_family, 12), text_color=_tc(_theme.text_secondary),
        fg_color=_tc(_theme.field_bg), border_color=_tc(_theme.field_border),
        button_color=_tc(_theme.field_border), button_hover_color=_tc(_theme.text_secondary),
        dropdown_fg_color=_tc(_theme.field_bg), dropdown_text_color=_tc(_theme.text_primary),
        dropdown_hover_color=_tc(_theme.field_border), corner_radius=8, state="readonly",
        command=on_appearance_change).pack(side=tk.RIGHT, padx=(8, 0))

    avar = tk.BooleanVar(value=_config.autostart if _config else False)
    def tas():
        if _config: _config.autostart = avar.get(); _set_autostart(_config.autostart); _config.save()
    ctk.CTkCheckBox(tb, text="Автозапуск", variable=avar, command=tas,
        font=(_theme.ui_font_family, 12), text_color=_tc(_theme.text_primary),
        fg_color=_tc(_theme.tg_blue), hover_color=_tc(_theme.tg_blue_hover),
        border_color=_tc(_theme.field_border)).pack(side=tk.RIGHT, padx=(0, 12))

    # --- Header ---
    hd = ctk.CTkFrame(mf, fg_color="transparent"); hd.pack(fill=tk.X, padx=24, pady=(12, 4))
    ctk.CTkLabel(hd, text=f"Профиль: {_config.active_profile if _config else 'Default'}",
        font=(_theme.ui_font_family, 18, "bold"), text_color=_tc(_theme.text_primary)).pack(anchor=tk.W)
    ctk.CTkLabel(hd, text="Перетащите .exe/.lnk сюда или нажмите «+ Добавить»",
        font=(_theme.ui_font_family, 11), text_color=_tc(_theme.text_secondary)).pack(anchor=tk.W, pady=(2, 0))

    # --- Card list ---
    cf = ctk.CTkFrame(mf, fg_color=_tc(_theme.field_bg), corner_radius=10, border_width=1, border_color=_tc(_theme.field_border))
    cf.pack(fill=tk.BOTH, expand=True, padx=24, pady=(10, 8))
    sc = ctk.CTkScrollableFrame(cf, fg_color="transparent",
        scrollbar_button_color=_tc(_theme.field_border), scrollbar_button_hover_color=_tc(_theme.text_secondary))
    sc.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
    cw: list = []

    def _rebuild():
        nonlocal cw
        for w in cw: w.destroy()
        cw.clear()
        if not _config: return
        for idx, (path, admin) in enumerate(_config.get_active_programs()):
            if path.lower().endswith('.lnk'):
                display_name = Path(path).stem    # show shortcut name (Opera, Discord)
                display_path = path
            else:
                display_name = Path(path).stem; display_path = path
            f = ctk.CTkFrame(sc, fg_color=_theme.bg, corner_radius=10, height=72,
                border_width=1, border_color=_tc(_theme.field_border))
            f.pack(fill=tk.X, padx=6, pady=4); f.pack_propagate(False)
            ii = _get_file_icon(path, 48)
            il = tk.Label(f, image=ii, bg=_tc(_theme.bg), borderwidth=0); il.image = ii
            il.place(x=14, y=12, width=48, height=48)
            ctk.CTkLabel(f, text=display_name, font=(_theme.ui_font_family, 14, "bold"),
                text_color=_tc(_theme.text_primary), anchor=tk.W).place(x=74, y=10)
            ctk.CTkLabel(f, text=display_path, font=(_theme.ui_font_family, 10),
                text_color=_tc(_theme.text_secondary), anchor=tk.W).place(x=74, y=36)
            av2 = tk.BooleanVar(value=admin)
            ctk.CTkCheckBox(f, text="Админ", variable=av2, onvalue=True, offvalue=False,
                font=(_theme.ui_font_family, 11), text_color=_tc(_theme.text_primary),
                fg_color=_tc(_theme.tg_blue), hover_color=_tc(_theme.tg_blue_hover),
                border_color=_tc(_theme.field_border),
                command=lambda i=idx, v=av2: _ta(i, v)).place(relx=0.98, rely=0.5, anchor=tk.E)
            def ctx(f2, i2):
                def sh(e):
                    m = tk.Menu(win, tearoff=0, bg=_tc(_theme.field_bg), fg=_tc(_theme.text_primary),
                        activebackground=_tc(_theme.tg_blue), activeforeground="#ffffff")
                    m.add_command(label="Переименовать", command=lambda: _ri(i2))
                    m.add_command(label="Удалить", command=lambda: _di(i2)); m.post(e.x_root, e.y_root)
                return sh
            f.bind("<Button-3>", ctx(f, idx)); il.bind("<Button-3>", ctx(f, idx))
            def ent(e, ff=f): ff.configure(fg_color=_tc(_theme.field_bg))
            def lev(e, ff=f): ff.configure(fg_color=_tc(_theme.bg))
            f.bind("<Enter>", ent); f.bind("<Leave>", lev)
            il.bind("<Enter>", ent); il.bind("<Leave>", lev)
            cw.append(f)
        if not _config.get_active_programs():
            pl = ctk.CTkLabel(sc, text="Перетащите программы сюда или нажмите «+ Добавить»",
                font=(_theme.ui_font_family, 14), text_color=_tc(_theme.text_secondary))
            pl.pack(expand=True, pady=60); cw.append(pl)

    def _ta(idx, var):
        p = _config.get_active_programs()
        if 0 <= idx < len(p): p[idx] = (p[idx][0], var.get()); _config.set_active_programs(p)
    def _ri(idx):
        p = _config.get_active_programs()
        if 0 <= idx < len(p):
            n = simpledialog.askstring("Переименовать", "Новое имя:", parent=win, initialvalue=Path(p[idx][0]).stem)
            if n: _rebuild()
    def _di(idx):
        p = _config.get_active_programs()
        if 0 <= idx < len(p) and messagebox.askyesno("Удалить", f"Удалить {Path(p[idx][0]).stem}?", parent=win):
            p.pop(idx); _config.set_active_programs(p); _rebuild()
    def _ap():
        n = simpledialog.askstring("Новый профиль", "Название:", parent=win)
        if n and n.strip() and n.strip() not in _config.profiles:
            _config.add_profile(n.strip()); _config.save()
            pm.configure(values=list(_config.profiles.keys())); pv.set(n.strip()); _rebuild()
    def _rp(old):
        n = simpledialog.askstring("Переименовать", "Новое название:", parent=win, initialvalue=old)
        if n and n.strip() and n.strip() != old:
            _config.rename_profile(old, n.strip()); _config.save()
            pm.configure(values=list(_config.profiles.keys())); pv.set(n.strip()); _rebuild()
    def _dp(name):
        if messagebox.askyesno("Удалить профиль", f"Удалить '{name}'?", parent=win):
            _config.delete_profile(name); _config.save()
            pm.configure(values=list(_config.profiles.keys())); pv.set(_config.active_profile); _rebuild()
    _rebuild()

    # --- Drag & drop ---
    mf.drop_target_register(DND_FILES)
    def on_drop(e):
        if not _config: return
        import re
        files = re.findall(r'\{([^}]+)\}|(\S+)', e.data)
        paths = [f[0] or f[1] for f in files]
        resolved = _add_path_resolved(paths)
        if resolved:
            progs = _config.get_active_programs(); progs.extend(resolved)
            _config.set_active_programs(progs); _rebuild(); _config.save()
    mf.dnd_bind('<<Drop>>', on_drop)

    # --- Buttons ---
    bf = ctk.CTkFrame(mf, fg_color="transparent"); bf.pack(fill=tk.X, padx=24, pady=(4, 8))
    def on_add():
        paths = filedialog.askopenfilenames(title="Выберите программы",
            filetypes=[("Программы", "*.exe *.lnk"), ("Все файлы", "*.*")])
        if not paths or not _config: return
        resolved = _add_path_resolved(paths)
        if resolved: p = _config.get_active_programs(); p.extend(resolved); _config.set_active_programs(p); _rebuild()
    ctk.CTkButton(bf, text="+ Добавить несколько", command=on_add,
        fg_color=_tc(_theme.tg_blue), hover_color=_tc(_theme.tg_blue_hover), text_color="#ffffff",
        font=(_theme.ui_font_family, 13, "bold"), corner_radius=8, height=38).pack(side=tk.LEFT, padx=(0, 8))

    # --- Spinbox ---
    sf = ctk.CTkFrame(mf, fg_color="transparent"); sf.pack(fill=tk.X, padx=24, pady=(4, 8))
    ctk.CTkLabel(sf, text="Автозакрытие через (сек):", font=(_theme.ui_font_family, 12),
        text_color=_tc(_theme.text_primary)).pack(side=tk.LEFT)
    sv = tk.IntVar(value=_config.auto_exit_seconds if _config else 120)
    sp = tk.Spinbox(sf, from_=10, to=600, increment=10, textvariable=sv, width=6,
        bg=_tc(_theme.field_bg), fg=_tc(_theme.tg_blue), insertbackground=_tc(_theme.tg_blue),
        relief=tk.FLAT, borderwidth=0, highlightthickness=2,
        highlightbackground=_tc(_theme.tg_blue), highlightcolor=_tc(_theme.tg_blue),
        buttonbackground=_tc(_theme.field_border), font=("Consolas", 12, "bold"), justify=tk.CENTER)
    sp.pack(side=tk.LEFT, padx=(8, 0))

    # --- Save / Cancel ---
    sf2 = ctk.CTkFrame(mf, fg_color="transparent"); sf2.pack(fill=tk.X, padx=24, pady=(6, 20))
    def on_save():
        _config.auto_exit_seconds = sv.get(); _config.set_active_programs(_config.get_active_programs())
        _config.autostart = avar.get(); _set_autostart(_config.autostart); _config.save()
        log.info("Settings saved")
        threading.Thread(target=launch_programs, args=(_config, _tray), kwargs={"delay": 1.0}, daemon=True).start()
        start_exit_timer(); win.withdraw()
    def on_cancel():
        if _config: _config.save()
        start_exit_timer(); win.withdraw()
    def on_close(): on_cancel()
    ctk.CTkButton(sf2, text="Сохранить и запустить", command=on_save,
        fg_color=_tc(_theme.tg_blue), hover_color=_tc(_theme.tg_blue_hover), text_color="#ffffff",
        font=(_theme.ui_font_family, 14, "bold"), corner_radius=10, height=42
        ).pack(side=tk.LEFT, padx=(0, 12), fill=tk.X, expand=True)
    ctk.CTkButton(sf2, text="Отмена", command=on_cancel,
        fg_color=_tc(_theme.field_bg), hover_color=_tc(_theme.field_border), text_color=_tc(_theme.text_primary),
        font=(_theme.ui_font_family, 14), corner_radius=10, height=42,
        border_width=1, border_color=_tc(_theme.field_border)).pack(side=tk.LEFT, fill=tk.X, expand=True)

    wm = ctk.CTkLabel(mf, text="By DiscoD3979", font=(_theme.ui_font_family, 9),
        text_color=_tc(_theme.text_secondary), anchor=tk.SE, fg_color="transparent")
    wm.place(relx=0.99, rely=0.985, anchor=tk.SE, in_=mf); wm.lower()
    win.protocol("WM_DELETE_WINDOW", on_close)
    return win

# ===== Poll =====
def _poll_queue():
    gen = _window_gen
    try:
        while True:
            cmd = _settings_queue.get_nowait()
            if cmd == "open" and _win and _win.winfo_exists():
                _win.deiconify(); _win.lift(); _win.focus_force()
    except queue.Empty: pass
    if gen == _window_gen and _win and _win.winfo_exists():
        _win.after(200, _poll_queue)

def _request_recreate_window():
    global _recreate_requested
    _recreate_requested = True
    try:
        if _win and _win.winfo_exists(): _win.quit()
    except: pass

# ===== Main =====
def main():
    global _config, _win, _tray, _recreate_requested, _window_gen
    log.info("=== LaunchPad started ===")
    _config = Config()
    if _config.first_run:
        messagebox.showinfo("Добро пожаловать в LaunchPad",
            "1. Создайте профили для разных наборов программ.\n"
            "2. Добавьте программы кнопкой «+ Добавить» или перетащите .exe/.lnk.\n"
            "3. Включите «Админ» для требующих прав администратора.\n"
            "4. Нажмите «Сохранить и запустить».")
        _config.first_run = False; _config.save()
    _apply_theme(_config.appearance); _set_autostart(_config.autostart)
    _win = _build_window(); _win.withdraw()

    threading.Thread(target=_tray_loop, daemon=True).start()
    ts = time.time()
    while _tray is None and time.time()-ts < 5.0: time.sleep(0.1)
    if _tray:
        threading.Thread(target=launch_programs, args=(_config, _tray), kwargs={"delay": 1.0}, daemon=True).start()
    start_exit_timer()

    try:
        while True:
            _recreate_requested = False
            try: _win.mainloop()
            except KeyboardInterrupt: break
            if not _recreate_requested: break
            try:
                if _win and _win.winfo_exists(): _win.destroy()
            except: pass
            _window_gen += 1
            _win = _build_window()
            # Auto-show + fade-in after theme change
            _win.deiconify()
            _fade_in(_win, 300)
            _win.lift(); _win.focus_force()
            _win.after(200, _poll_queue)
            start_exit_timer()
    finally:
        log.info("=== LaunchPad finished ===")

if __name__ == "__main__":
    main()