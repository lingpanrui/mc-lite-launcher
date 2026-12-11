# -*- coding: utf-8 -*-
"""液态玻璃标题栏 + 无边框窗口行为。

Windows 上 Tk 拿不到系统级 DWM 模糊（透明色键会让点击穿透、整窗 alpha 会连字一起透明），
所以这里按 Apple Liquid Glass 的构成做分层合成：垂直渐变底 + 双侧柔光 + 细颗粒纹理
+ 顶部 1px 高光 + 底部暗边，观感接近毛玻璃且不会牺牲交互。

窗口本身走 overrideredirect：系统标题栏由自绘顶栏取代，拖动 / 双击最大化 / 八向缩放
全部自己实现，并通过 WS_EX_APPWINDOW 保证任务栏里仍有窗口按钮。
"""
import ctypes
import sys
import tkinter as tk
from ctypes import wintypes

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageTk
    _HAS_PIL = True
except Exception:  # Pillow 缺失时退化成纯 Tk 绘制
    _HAS_PIL = False

_IS_WIN = sys.platform.startswith("win")

if _IS_WIN:
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32

    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


# ------------------------------------------------------------------ 颜色工具
def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _mix(a, b, t):
    """线性插值两色，t=0 取 a，t=1 取 b"""
    ar, ag, ab = _rgb(a)
    br, bg, bb = _rgb(b)
    return (int(ar + (br - ar) * t), int(ag + (bg - ag) * t), int(ab + (bb - ab) * t))


def _luma(hex_color):
    r, g, b = _rgb(hex_color)
    return (r * 299 + g * 587 + b * 114) // 1000


def _lift(hex_color, amount, target="#ffffff"):
    """把颜色往 target 抬/压一定比例，用于生成玻璃底色"""
    return "#%02x%02x%02x" % _mix(hex_color, target, amount)


# ------------------------------------------------------------------ 玻璃底图
def build_glass(width, height, palette, light=False):
    """合成一张顶栏玻璃底图（RGBA），失败时返回 None"""
    if not _HAS_PIL or width < 8 or height < 8:
        return None
    bg = palette["BG"]
    top = _lift(bg, 0.085 if not light else 0.42)
    bottom = _lift(bg, 0.018 if not light else 0.20)
    acc = palette.get("ACC", "#3ddc84")

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(height):
        t = y / float(max(1, height - 1))
        # 先亮后暗的 S 形，让上沿像被光打亮
        t = t ** 0.85
        c = _mix(top, bottom, t)
        d.line([(0, y), (width, y)], fill=c + (255,))

    # 左侧主色柔光 + 右侧冷色柔光，模拟玻璃边缘的折射
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    r = int(height * 3.2)
    gd.ellipse([-r * 0.35, height // 2 - r, r * 0.95, height // 2 + r],
               fill=_rgba(acc, 22 if not light else 18))
    r2 = int(height * 4.0)
    gd.ellipse([width - r2 * 0.55, height // 2 - r2, width + r2 * 0.35, height // 2 + r2],
               fill=_rgba("#5b8cff", 26 if not light else 20))
    glow = glow.filter(ImageFilter.GaussianBlur(max(6, height // 3)))
    img = Image.alpha_composite(img, glow)

    # 极细颗粒，避免大面积纯色显得像塑料
    noise = Image.effect_noise((width, height), 16).convert("L")
    alpha = noise.point(lambda v: int(abs(v - 128) * (0.05 if not light else 0.03)))
    grain = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    grain.putalpha(alpha)
    img = Image.alpha_composite(img, grain)

    # 顶部高光 / 底部暗边
    hi = 255 if not light else 255
    d2 = ImageDraw.Draw(img)
    d2.line([(0, 0), (width, 0)], fill=(hi, hi, hi, 52 if not light else 120))
    d2.line([(0, 1), (width, 1)], fill=(hi, hi, hi, 20 if not light else 46))
    d2.line([(0, height - 1), (width, height - 1)],
            fill=_rgba(palette.get("LINE", "#000000"), 255) if light
            else (0, 0, 0, 96))
    return img


def _mix_c(a, b, t):
    ar, ag, ab = a
    br, bg, bb = b
    return (int(ar + (br - ar) * t), int(ag + (bg - ag) * t), int(ab + (bb - ab) * t))


def _rgba(hex_color, a):
    r, g, b = _rgb(hex_color)
    return (r, g, b, a)


# ------------------------------------------------------------------ 顶栏
class GlassTitleBar(object):
    """自绘顶栏：左侧品牌、中间当前页面、右侧 macOS 三色窗口按钮"""

    HEIGHT = 54

    def __init__(self, root, palette, font_fn, badge="", on_close=None, parent=None):
        self.root = root
        self.palette = dict(palette)
        self.font_fn = font_fn
        self.badge = badge
        self.on_close = on_close
        self.light = _luma(palette.get("BG", "#0f1115")) > 128
        self.section = ""
        self._img_cache = {}
        self._photo = None
        self._maxed = False
        self._normal_geom = None
        self._drag = None
        self._resize_mode = None
        self._resize_start = None
        self._buttons = {}
        self._hovered = None
        self._minimizing = False

        host = parent or root
        self.canvas = tk.Canvas(host, height=self.HEIGHT, bd=0, highlightthickness=0,
                                bg=palette.get("BG", "#0f1115"), cursor="arrow")
        self.canvas.pack(side="top", fill="x")
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double)
        # 边缘缩放：整个窗口都接 Motion（rebuild 时用 shutdown 解绑，避免 handler 累积）
        self._bound = []
        for seq, cb in (("<Motion>", self._on_motion),
                        ("<ButtonPress-1>", self._on_root_press),
                        ("<B1-Motion>", self._on_root_drag),
                        ("<ButtonRelease-1>", self._on_root_release)):
            self._bound.append((seq, root.bind(seq, cb, add="+")))
        # 最小化后从任务栏恢复时，重新套回无边框样式
        self._map_fid = root.bind("<Map>", self._on_map, add="+")
        self.canvas.bind("<Motion>", self._on_canvas_motion)
        self.canvas.bind("<Leave>", self._on_canvas_leave)

    def shutdown(self):
        """界面重建前解绑全局事件，防止 handler 叠加"""
        for seq, fid in getattr(self, "_bound", []):
            try:
                self.root.unbind(seq, fid)
            except Exception:
                pass
        self._bound = []
        try:
            self.root.unbind("<Map>", self._map_fid)
        except Exception:
            pass

    # ---------------------------------------------------------- 绘制
    def set_section(self, text):
        self.section = text or ""
        self._draw()

    def _on_configure(self, _=None):
        self._draw()

    def _draw(self):
        c = self.canvas
        w = c.winfo_width()
        h = c.winfo_height() or self.HEIGHT
        if w < 8:
            return
        c.delete("all")
        key = (w, h, self.palette.get("BG"), self.palette.get("ACC"))
        photo = self._img_cache.get(key)
        if photo is None and _HAS_PIL:
            img = build_glass(w, h, self.palette, self.light)
            if img is not None:
                photo = ImageTk.PhotoImage(img)
                self._img_cache = {key: photo}  # 只缓存当前尺寸，避免累积
        self._photo = photo
        if photo is not None:
            c.create_image(0, 0, image=photo, anchor="nw")
        else:
            # 无 Pillow 时用两条纯色带近似
            top = _lift(self.palette.get("BG", "#0f1115"), 0.11)
            c.create_rectangle(0, 0, w, h // 2, fill=top, outline="")
            c.create_rectangle(0, h // 2, w, h, fill=self.palette.get("BG", "#0f1115"), outline="")

        txt = self.palette.get("TXT", "#e9edf4")
        sub = self.palette.get("SUB", "#8b93a3")
        acc = self.palette.get("ACC", "#3ddc84")

        # 品牌区
        c.create_text(20, h / 2, text="\u26cf", anchor="w", fill=acc,
                      font=self.font_fn(15))
        c.create_text(46, h / 2 - 8, text="MC Lite", anchor="w", fill=txt,
                      font=self.font_fn(12, True))
        c.create_text(46, h / 2 + 9, text=self.badge, anchor="w", fill=sub,
                      font=self.font_fn(8))

        # 顶部中间：当前页面（像 PCL2 顶部信息条）
        if self.section:
            c.create_text(w / 2 - 40, h / 2, text=self.section, anchor="w",
                          fill=sub, font=self.font_fn(9))

        # 窗口按钮：Windows 11 风格扁平标题按钮（— □ ✕），关闭键悬停变红
        bw, bh = 46, 32
        cy = h / 2
        self._buttons = {}
        self._btn_bg = {}
        self._btn_glyph = {}
        for i, name in enumerate(("min", "max", "close")):
            x2 = w - i * bw
            x1 = x2 - bw
            self._buttons[name] = (x1, cy - bh / 2, x2, cy + bh / 2)
            bg_id = c.create_rectangle(x1, cy - bh / 2, x2, cy + bh / 2,
                                       fill="", outline="", tags=("btn_" + name,))
            self._btn_bg[name] = bg_id
            cx = (x1 + x2) / 2
            gid = self._draw_caption_glyph(name, cx, cy, txt)
            self._btn_glyph[name] = gid

    def _draw_caption_glyph(self, name, cx, cy, color):
        c = self.canvas
        if name == "min":
            return c.create_line(cx - 6, cy + 3, cx + 6, cy + 3, fill=color, width=1.4)
        if name == "close":
            a = c.create_line(cx - 5, cy - 5, cx + 5, cy + 5, fill=color, width=1.4)
            b = c.create_line(cx + 5, cy - 5, cx - 5, cy + 5, fill=color, width=1.4)
            return a, b
        # max：最大化时画“还原”双框，否则画单框
        if self._maxed:
            a = c.create_rectangle(cx - 5, cy - 3, cx + 3, cy + 5, outline=color, width=1.2)
            b = c.create_rectangle(cx - 3, cy - 5, cx + 5, cy + 3, outline=color, width=1.2)
            return a, b
        return c.create_rectangle(cx - 5, cy - 5, cx + 5, cy + 5, outline=color, width=1.2)

    def _redraw_glyph(self, name, color):
        """悬停/状态变化后重画某个按钮的字形"""
        coords = self._buttons.get(name)
        if not coords:
            return
        x1, y1, x2, y2 = coords
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        old = self._btn_glyph.get(name)
        if old:
            for item in (old if isinstance(old, tuple) else (old,)):
                try:
                    self.canvas.delete(item)
                except Exception:
                    pass
        self._btn_glyph[name] = self._draw_caption_glyph(name, cx, cy, color)

    def _btn_at(self, x, y):
        for name, (x1, y1, x2, y2) in self._buttons.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name
        return None

    def _on_canvas_motion(self, e):
        name = self._btn_at(e.x, e.y)
        if name == self._hovered:
            return
        self._hovered = name
        self.canvas.config(cursor="hand2" if name else "arrow")
        for n in self._buttons:
            self._apply_hover(n, n == name)

    def _on_canvas_leave(self, _=None):
        self._hovered = None
        self.canvas.config(cursor="arrow")
        for n in self._buttons:
            self._apply_hover(n, False)

    def _apply_hover(self, name, on):
        c = self.canvas
        if name == "close":
            bg = "#c42b1c" if on else ""
            fg = "#ffffff" if on else self.palette.get("TXT", "#e9edf4")
        else:
            bg = ("#ffffff" if not self.light else "#000000") if on else ""
            if on:
                bg = _mix(bg, self.palette.get("BG", "#0f1115"), 0.90 if not self.light else 0.94)
            fg = self.palette.get("TXT", "#e9edf4")
        try:
            c.itemconfig(self._btn_bg[name], fill=bg)
        except Exception:
            pass
        self._redraw_glyph(name, fg)

    def _hover(self, name, on):
        # 兼容旧调用
        self._apply_hover(name, on)

    def _click(self, name):
        if name == "close":
            if self.on_close:
                self.on_close()
            else:
                self.root.destroy()
        elif name == "min":
            self.minimize()
        else:
            self.toggle_max()
        return "break"

    # ---------------------------------------------------------- 窗口动作
    def _hwnd(self):
        hwnd = self.root.winfo_id()
        if _IS_WIN:
            hwnd = _user32.GetAncestor(hwnd, 2) or hwnd  # GA_ROOT
        return hwnd

    def minimize(self):
        if not _IS_WIN:
            self.root.iconify()
            return
        # overrideredirect 窗口直接 ShowWindow 会被 Tk 当成“挪到屏幕底部”，
        # 表现为任务栏上方浮一个小窗。先临时恢复系统边框再 iconify，
        # 恢复时在 <Map> 里重新套回无边框样式，保证老老实实进任务栏。
        try:
            self._minimizing = True
            self.root.overrideredirect(False)
            self.root.update_idletasks()
            self.root.iconify()
        except Exception:
            self._minimizing = False
            _user32.ShowWindow(self._hwnd(), 6)  # SW_MINIMIZE

    def _on_map(self, _=None):
        if not self._minimizing:
            return
        try:
            if self.root.state() == "normal":
                self.root.overrideredirect(True)
                enable_app_window(self.root)
                self._minimizing = False
        except Exception:
            self._minimizing = False

    def _workarea(self):
        if _IS_WIN:
            r = _RECT()
            if _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def toggle_max(self):
        if self._maxed:
            x, y, w, h = self._normal_geom or (0, 0, 1240, 820)
            self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
            self._maxed = False
        else:
            g = self.root.geometry()  # WxH+X+Y
            try:
                size, x, y = g.split("+", 1)[0], g.split("+")[1], g.split("+")[2]
                self._normal_geom = (int(x), int(y),
                                     int(size.split("x")[0]), int(size.split("x")[1]))
            except Exception:
                self._normal_geom = None
            wx, wy, ww, wh = self._workarea()
            self.root.geometry("%dx%d+%d+%d" % (ww, wh, wx, wy))
            self._maxed = True
        return "break"

    def _on_press(self, e):
        # 先判标题按钮，命中则不进入拖动
        name = self._btn_at(e.x, e.y)
        if name:
            self._click(name)
            return "break"
        # 点空白区 = 拖动窗口
        self._drag = (e.x_root, e.y_root,
                      self.root.winfo_x(), self.root.winfo_y())

    def _on_drag(self, e):
        if not self._drag:
            return
        sx, sy, wx, wy = self._drag
        dx, dy = e.x_root - sx, e.y_root - sy
        if self._maxed:
            return
        self.root.geometry("+%d+%d" % (wx + dx, wy + dy))

    def _on_release(self, _=None):
        self._drag = None

    def _on_double(self, e):
        # 双击只在顶栏空白处最大化，别抢按钮
        if self._btn_at(e.x, e.y):
            return "break"
        self.toggle_max()
        return "break"

    # ---------------------------------------------------------- 八向缩放
    _EDGE = 6

    def _hit_edge(self, x, y, w, h):
        left = x <= self._EDGE
        right = x >= w - self._EDGE
        bottom = y >= h - self._EDGE
        top = y <= self._EDGE
        if top and left:
            return "nw"
        if top and right:
            return "ne"
        if bottom and left:
            return "sw"
        if bottom and right:
            return "se"
        if left:
            return "w"
        if right:
            return "e"
        if bottom:
            return "s"
        if top:
            return "n"
        return None

    _CURSORS = {"nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw",
                "sw": "size_ne_sw", "n": "size_ns", "s": "size_ns",
                "e": "size_we", "w": "size_we"}

    def _on_motion(self, e):
        if self._maxed or self._drag or self._resize_mode or self._hovered:
            return
        w, h = self.root.winfo_width(), self.root.winfo_height()
        edge = self._hit_edge(e.x_root - self.root.winfo_x(),
                              e.y_root - self.root.winfo_y(), w, h)
        cur = self._CURSORS.get(edge, "arrow")
        if self.canvas.cget("cursor") != cur:
            self.canvas.config(cursor=cur)
            self.root.config(cursor=cur)

    def _on_root_press(self, e):
        w, h = self.root.winfo_width(), self.root.winfo_height()
        lx, ly = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()
        edge = self._hit_edge(lx, ly, w, h)
        if edge:
            self._resize_mode = edge
            self._resize_start = (e.x_root, e.y_root, self.root.winfo_x(),
                                  self.root.winfo_y(), w, h)

    def _on_root_drag(self, e):
        if not self._resize_mode or not self._resize_start:
            return
        sx, sy, gx, gy, gw, gh = self._resize_start
        dx, dy = e.x_root - sx, e.y_root - sy
        x, y, w, h = gx, gy, gw, gh
        m = self._resize_mode
        try:
            minw, minh = self.root.minsize()
        except Exception:
            minw, minh = 0, 0
        if minw < 400:
            minw, minh = 900, 560
        if "e" in m:
            w = max(minw, gw + dx)
        if "s" in m:
            h = max(minh, gh + dy)
        if "w" in m:
            w = max(minw, gw - dx)
            x = gx + (gw - w)
        if "n" in m:
            h = max(minh, gh - dy)
            y = gy + (gh - h)
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def _on_root_release(self, _=None):
        self._resize_mode = None
        self._resize_start = None


# ------------------------------------------------------------------ 窗口外壳
def enable_app_window(root):
    """overrideredirect 之后让窗口仍然出现在任务栏"""
    if not _IS_WIN:
        return
    try:
        hwnd = root.winfo_id()
        hwnd = _user32.GetAncestor(hwnd, 2) or hwnd
        GWL_EXSTYLE = -20
        WS_EX_APPWINDOW = 0x00040000
        style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_APPWINDOW)
        _user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)  # SWP_NOMOVE|NOSIZE|NOZORDER|FRAMECHANGED
    except Exception:
        pass


def install_dark_titlebar(root):
    """兜底：万一回退到系统标题栏，也保持深色"""
    if not _IS_WIN:
        return
    try:
        hwnd = root.winfo_id()
        hwnd = _user32.GetAncestor(hwnd, 2) or hwnd
        value = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE: 20 (21H1+) / 19 (旧)
            _ctypes_dwm(hwnd, attr, ctypes.byref(value))
    except Exception:
        pass


def _ctypes_dwm(hwnd, attr, ptr):
    try:
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute(hwnd, attr, ptr, ctypes.sizeof(ctypes.c_int))
    except Exception:
        pass
