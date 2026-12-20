# -*- coding: utf-8 -*-
"""
桌面日程 (DeskCalendar) v8 —— 桌面透明日历面板，支持双向读写 CalDAV/本地 .ics

数据源二选一（三端同步）：
  1. 云端 CalDAV（设置里填了服务器/用户名/密码才启用）—— Framagenda/iCloud 等可写服务
  2. 本地 .ics 文件（默认）—— 可直接新建/编辑/删除并写回文件
  写操作一律「先落本地 ICS（含写前备份）→ 再上传云端」；从云端拉取后覆盖本地镜像；
  本地 ICS 路径指到坚果云同步文件夹即自动同步到坚果云。

五种视图（设置里「日历展示」切换，面板上也有快捷按钮）：
  月 month/周 week/日 day/年 year/列表 list

日程字段：标题 SUMMARY、起止 DTSTART/DTEND、全天、位置 LOCATION、
          备注 DESCRIPTION、提前提醒 VALARM(TRIGGER，可多选)。云端已有字段会读入、
          悬浮显示、编辑窗回填、保存原样写回（不丢）。

窗口层级：仅桌面 desktop（唯一模式）；Win+D 之后仍显示在桌面；「显示窗格」是持久开关。
外观：3 个颜色角色（窗口底色/日程条/文字）各自可从 30 个色块里选，文字另有黑/白快捷；
      边框恒等于窗口底色、主面板不画格线（彻底无框线）；6 套参考色卡一键套用且文字恒白；
      三类不透明度 0~100%（底色/日程条默认 80%，文字默认 100%），所有内容合成单张 RGBA 画面；
      中文字体（黑体/宋体/仿宋/楷体）、英文字体（Times New Roman/Arial）、字号 0~100% 标尺
      （50% = 3 档标准档）；内容密度 0~100% 标尺（50% = 70% 标准档）；
      切视图自动套默认比例（月/年 1:1、周 16:9、日/列表 9:16），手动尺寸按视图记住；
      四边四角可拖拽自由拉伸；Ctrl+滚轮等比缩放窗口；双击标题栏或拖到屏幕上边缘最大化。

安全护栏：写前自动 .ics 备份、删除二次确认、不批量清空、不动账户。
命令行：
  桌面日程.exe                    正常启动
  桌面日程.exe --selftest         自检（不弹窗，结果写 selftest_result.json）
  桌面日程.exe --writetest        实测云端是否接受写入
  桌面日程.exe --autostart-on/--autostart-off
"""

import os
import sys
import json
import time
import datetime
import threading
import traceback
import subprocess
import uuid

# ---- v7：UpdateLayeredWindow 每像素 alpha 文字层（消除字体黑边） ----
import ctypes as _ct
from ctypes import wintypes as _wt
from PIL import Image as _PILImage, ImageDraw as _PILDraw
from PIL import ImageFont as _PILFont, ImageChops as _PILChops


class _ULW_POINT(_ct.Structure):
    _fields_ = [("x", _wt.LONG), ("y", _wt.LONG)]


class _ULW_SIZE(_ct.Structure):
    _fields_ = [("cx", _wt.LONG), ("cy", _wt.LONG)]


class _ULW_BLEND(_ct.Structure):
    _fields_ = [("BlendOp", _ct.c_byte), ("BlendFlags", _ct.c_byte),
                ("SourceConstantAlpha", _ct.c_byte), ("AlphaFormat", _ct.c_byte)]


class _ULW_BMIH(_ct.Structure):
    _fields_ = [("biSize", _wt.DWORD), ("biWidth", _wt.LONG),
                ("biHeight", _wt.LONG), ("biPlanes", _wt.WORD),
                ("biBitCount", _wt.WORD), ("biCompression", _wt.DWORD),
                ("biSizeImage", _wt.DWORD), ("biXPelsPerMeter", _wt.LONG),
                ("biYPelsPerMeter", _wt.LONG), ("biClrUsed", _wt.DWORD),
                ("biClrImportant", _wt.DWORD)]


class _ULW_BMI(_ct.Structure):
    _fields_ = [("bmiHeader", _ULW_BMIH), ("bmiColors", _wt.DWORD * 3)]


_ULW_U = _ct.windll.user32
_ULW_G = _ct.windll.gdi32
_ULW_U.GetDC.argtypes = [_wt.HWND]
_ULW_U.GetDC.restype = _wt.HDC
_ULW_U.ReleaseDC.argtypes = [_wt.HWND, _wt.HDC]
_ULW_U.GetWindowLongW.argtypes = [_wt.HWND, _ct.c_int]
_ULW_U.GetWindowLongW.restype = _wt.LONG
_ULW_U.SetWindowLongW.argtypes = [_wt.HWND, _ct.c_int, _wt.LONG]
_ULW_U.UpdateLayeredWindow.argtypes = [
    _wt.HWND, _wt.HDC, _ct.POINTER(_ULW_POINT), _ct.POINTER(_ULW_SIZE),
    _wt.HDC, _ct.POINTER(_ULW_POINT), _wt.DWORD,
    _ct.POINTER(_ULW_BLEND), _wt.DWORD]
_ULW_U.UpdateLayeredWindow.restype = _wt.BOOL
_ULW_G.CreateCompatibleDC.argtypes = [_wt.HDC]
_ULW_G.CreateCompatibleDC.restype = _wt.HDC
_ULW_G.CreateDIBSection.argtypes = [_wt.HDC, _ct.c_void_p, _wt.UINT,
                                    _ct.POINTER(_ct.c_void_p), _wt.HANDLE, _wt.DWORD]
_ULW_G.CreateDIBSection.restype = _wt.HBITMAP
_ULW_G.SelectObject.argtypes = [_wt.HDC, _wt.HGDIOBJ]
_ULW_G.DeleteObject.argtypes = [_wt.HGDIOBJ]
_ULW_G.DeleteDC.argtypes = [_wt.HDC]

WS_EX_LAYERED = 0x00080000
ULW_ALPHA = 0x00000002
AC_SRC_ALPHA = 0x01

# Tk 字体族名 -> Windows 字体文件
FONT_PATHS = {
    "黑体": "simhei.ttf", "SimHei": "simhei.ttf", "Microsoft YaHei": "msyh.ttc",
    "微软雅黑": "msyh.ttc", "等线": "Deng.ttf",
    "宋体": "simsun.ttc", "SimSun": "simsun.ttc",
    "仿宋": "simfang.ttf", "FangSong": "simfang.ttf", "仿宋_GB2312": "simfang.ttf",
    "楷体": "simkai.ttf", "KaiTi": "simkai.ttf", "楷体_GB2312": "simkai.ttf",
    "Times New Roman": "times.ttf", "Arial": "arial.ttf",
}
_PIL_FONT_CACHE = {}


def _font_path(fam):
    base = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
    fn = FONT_PATHS.get(fam)
    if not fn:
        low = (fam or "").lower().replace(" ", "").replace("_", "")
        for k, v in FONT_PATHS.items():
            if k.lower().replace(" ", "").replace("_", "") == low:
                fn = v
                break
    if not fn:
        fn = "simhei.ttf"
    p = os.path.join(base, fn)
    if not os.path.isfile(p):
        p = os.path.join(base, "simhei.ttf")
    return p


def _pil_font(fam, px):
    key = (fam, px)
    if key not in _PIL_FONT_CACHE:
        try:
            _PIL_FONT_CACHE[key] = _PILFont.truetype(_font_path(fam), max(6, int(px)))
        except Exception:
            _PIL_FONT_CACHE[key] = _PILFont.load_default()
    return _PIL_FONT_CACHE[key]


APP = "DeskCalendar"
DISPLAY = "桌面日程"
BASE = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP)
CONFIG = os.path.join(BASE, "config.json")
CACHE = os.path.join(BASE, "cache.json")
LOG = os.path.join(BASE, "run.log")
BACKUPS = os.path.join(BASE, "backups")
PREVIEW = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "preview.png")

# ---------------------------------------------------------------- 6 套参考色卡（原值保留，不改动）
# 每套 5 色由深到浅
THEMES = {
    "绛红": ["#A80E29", "#BF3147", "#E93A32", "#D55D69", "#F2A9BB"],
    "青绿": ["#365B4E", "#4D715E", "#4E9980", "#ABD7CB", "#BAD59C"],
    "褐棕": ["#452922", "#6C4F30", "#93786C", "#DAA57C", "#E5C087"],
    "靛蓝": ["#32417A", "#526BA4", "#7C94B7", "#A4D9F4", "#C7DEE9"],
    "黛紫": ["#563E68", "#735C88", "#A28FB1", "#D9C8B2", "#E7DAE4"],
    "橄榄": ["#67662D", "#959A52", "#C1B55C", "#A1CB93", "#DEDFB3"],
}
THEME_ORDER = list(THEMES.keys())
ALL_COLORS = []                       # 30 个色块，顺序展平
for _t in THEME_ORDER:
    for _c in THEMES[_t]:
        ALL_COLORS.append((_t, _c))

# 3 个颜色角色（v5 起删掉「边框」：恒等于窗口底色，不再单独设置）
ROLES = [
    ("bg", "窗口底色"),
    ("bar", "日程条/标题"),
    ("text", "文字"),
]
# 用户确定的默认配色：靛蓝底 + 黛紫条 + 白字
DEFAULT_COLORS = {
    "bg": THEMES["靛蓝"][0],        # #32417A
    "bar": THEMES["黛紫"][0],       # #563E68
    "text": "#FFFFFF",
}
# v5 字体：中文 4 种/英文 2 种/字号 -3~+6 档
CN_FONTS = ["黑体", "宋体", "仿宋", "楷体"]
EN_FONTS = ["Times New Roman", "Arial"]
FONT_DELTA_MIN, FONT_DELTA_MAX = -3, 6
# 中文显示名即 Tk 在中文 Windows 上注册的字体族名；英文别名为备选
CN_FONT_ALIAS = {"黑体": "SimHei", "宋体": "SimSun",
                 "仿宋": "FangSong", "楷体": "KaiTi"}


def cn_face(name):
    """返回用户在下拉里看到的中文名（本机 Tk 实际注册的族名就是中文名）。"""
    return name

VIEWS = [("month", "月历"), ("week", "周历"), ("day", "日历"),
         ("year", "年历"), ("list", "列表")]
VIEW_NAME = dict(VIEWS)
ALARM_CHOICES = [(-1, "不提醒"), (0, "开始时"), (5, "提前 5 分钟"),
                 (10, "提前 10 分钟"), (15, "提前 15 分钟"), (30, "提前 30 分钟"),
                 (60, "提前 1 小时"), (1440, "提前 1 天")]
ALARM_LABEL = {v: l for v, l in ALARM_CHOICES}
ALARM_VALUES = [v for v, _ in ALARM_CHOICES if v >= 0]   # v10：可多选的提前分钟数

DEFAULT = {
    "server": "",
    "username": "",
    "password": "",
    "local_ics": os.path.join(BASE, "日程.ics"),
    "days": 30,
    "interval_sec": 60,
    "alpha": 0.80,                   # v6：窗口底色不透明度（默认 80%）
    "alpha_bar": 0.80,              # v6：日程条不透明度
    "alpha_text": 1.00,             # v6：文字不透明度（默认 100%）
    "alpha_link": True,             # v6：底色与日程条联动
    "click_through": False,
    "autostart": True,
    "writable": "unknown",
    "confirm_delete": True,
    "mode": "desktop",
    "theme": "靛蓝",
    "scale": 1.00,
    # ---- v4 新增 ----
    "colors": dict(DEFAULT_COLORS),
    "view": "month",
    "notify": True,                  # 到点系统通知开关
    "alarm_default": [0],             # v10：新建日程默认提醒（可多选，0=开始时）
    "win_w": 0,                      # 0 = 用 1:1 默认尺寸；否则为用户拉伸后的尺寸
    "win_h": 0,
    # ---- v5 新增：字体 ----
    "font_cn": "黑体",
    "font_en": "Times New Roman",
    "font_delta": 3,              # v10：3 档 = 标准档（界面显示 50%）
    # ---- v7 新增：弹出窗尺寸（用户拖动后记住） ----
    "settings_w": 860,
    "settings_h": 900,
    "editor_w": 560,
    "editor_h": 700,
    # ---- v8 新增 ----
    "density": 0.70,          # v10：标准档（界面显示 50%），只由设置页滑块调
    "hidden_bg": False,       # 底色透明：只留文字和日程条
    "view_size": {},          # 每个视图记住手动拉过的尺寸
    # ---- v10 新增 ----
    "show_pane": True,        # 显示窗格（持久开关，托盘与设置窗共用）
}

# v8：底色透明（只留文字与日程条）用的键控色
GHOST_KEY = "#010203"
# v8：切换视图时的默认比例（1080p，工作区约 1032 高，宽上限取屏幕一半 960）
VIEW_DEFAULT_SIZE = {
    "month": (840, 840), "year": (840, 840),   # 1:1
    "week":  (960, 540),                        # 16:9
    "day":   (540, 960), "list": (540, 960),   # 9:16
}

# v10：界面百分比标尺重新标定 —— 实际字体/密度大小不变，标准档显示 50%
FONT_STD_DELTA = 3                 # 3 档 = 50%
DENSITY_STD = 0.70                 # 密度 70% = 50%


def _font_pct_to_delta(p):
    """0% -> 0 档, 50% -> 3 档(标准), 100% -> 6 档。"""
    return max(0, min(6, int(round(float(p) / 100.0 * 6))))


def _font_delta_to_pct(d):
    return int(round(max(0, min(6, int(d))) / 6.0 * 100))


def _density_pct_to_val(p):
    """0% -> 0.60, 50% -> 0.70(标准), 100% -> 1.40。"""
    p = max(0.0, min(100.0, float(p)))
    if p <= 50:
        return round(0.60 + p / 50.0 * 0.10, 2)
    return round(0.70 + (p - 50) / 50.0 * 0.70, 2)


def _density_val_to_pct(v):
    v = max(0.60, min(1.40, float(v)))
    if v <= 0.70:
        return int(round((v - 0.60) / 0.10 * 50))
    return int(round(50 + (v - 0.70) / 0.70 * 50))

# ---------------------------------------------------------------- 颜色工具
def _clamp(v):
    return max(0, min(255, int(v)))

def _hex2rgb(h):
    s = h.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))

def _rgb2hex(r, g, b):
    return "#%02X%02X%02X" % (_clamp(r), _clamp(g), _clamp(b))

def _lighten(hexcolor, ratio):
    r, g, b = _hex2rgb(hexcolor)
    return _rgb2hex(r + (255 - r) * ratio, g + (255 - g) * ratio, b + (255 - b) * ratio)

def _darken(hexcolor, ratio):
    r, g, b = _hex2rgb(hexcolor)
    return _rgb2hex(r * (1 - ratio), g * (1 - ratio), b * (1 - ratio))

def _mix(a, b, t):
    """a(0) -> b(1) 线性混合。"""
    ra, ga, ba = _hex2rgb(a)
    rb, gb, bb = _hex2rgb(b)
    return _rgb2hex(ra + (rb - ra) * t, ga + (gb - ga) * t, ba + (bb - ba) * t)

def _luma(hexcolor):
    r, g, b = _hex2rgb(hexcolor)
    return 0.299 * r + 0.587 * g + 0.114 * b

def _is_light(hexcolor):
    return _luma(hexcolor) > 150


def palette(cfg):
    """由 3 个角色色派生色板。
    v8：hidden_bg 或底色不透明度为 0 时，背景类色统一换成键控色，
    由 -transparentcolor 整块抠掉，只留日程条与文字层。"""
    col = dict(DEFAULT_COLORS)
    try:
        col.update(cfg.get("colors") or {})
    except Exception:
        pass
    bg = _valid_hex(col.get("bg"), DEFAULT_COLORS["bg"])
    bar_raw = _valid_hex(col.get("bar"), DEFAULT_COLORS["bar"])
    text = _valid_hex(col.get("text"), DEFAULT_COLORS["text"])
    # v8：日程条不透明度范围 0~100%（0 = 与底色完全混为一体）
    try:
        a_bar = max(0.00, min(1.00, float(cfg.get("alpha_bar", 0.80))))
    except Exception:
        a_bar = 0.80
    try:
        _a_bg = float(cfg.get("alpha", 0.80))
    except Exception:
        _a_bg = 0.80
    ghost = bool(cfg.get("hidden_bg", False)) or _a_bg <= 0.02
    # v9：颜色一律保持纯色，三路不透明度全部由画面层的每像素 alpha 决定
    bar = bar_raw
    border = bg
    on_bar = "#1A1A1A" if _is_light(bar) else "#FFFFFF"
    out = {
        "bg": bg,
        "bar": bar,
        "text": text,
        "border": border,
        "accent": _mix(bar, "#FFFFFF" if not _is_light(bar) else "#000000", 0.18),
        "day": _mix(text, bg, 0.28),
        "bright": text,
        "today": _mix(bg, bar, 0.42),
        "dim": _mix(text, bg, 0.48),
        "time": _mix(text, bg, 0.22),
        "line": bg,
        "btn_fg": on_bar,
        "bar_fg": on_bar,
        "on_bg": text,
        "cell": bg,
        "cell_dim": _mix(bg, "#000000", 0.08),
        "event_fg": on_bar,
        "white": "#FFFFFF",
        "shadow": _mix(bg, "#000000", 0.35),
    }
    # v9：不再把底色替换成键控色、不再用抠色实现底色透明。
    # 底色透明 = 画面层把底色像素 alpha 置 0；农历/日期数字不会消失、不会叠字。
    return out


def _valid_hex(v, fallback):
    try:
        s = str(v).strip().lstrip("#")
        if len(s) == 6:
            int(s, 16)
            return "#" + s.upper()
    except Exception:
        pass
    return fallback

def _readable(fg, bg):
    return abs(_luma(fg) - _luma(bg)) > 55


def theme_colors(name):
    """兼容旧调用：把某套色卡转成 4 角色再派生。"""
    c = THEMES.get(name) or THEMES["靛蓝"]
    return palette({"colors": {"bg": c[0], "bar": c[1],
                               "text": "#FFFFFF", "border": "#FFFFFF"}})


WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
FESTIVALS = {
    (1, 1): "元旦", (2, 14): "情人节", (3, 8): "妇女节", (3, 12): "植树节",
    (4, 1): "愚人节", (5, 1): "劳动节", (5, 4): "青年节", (6, 1): "儿童节",
    (7, 1): "建党节", (8, 1): "建军节", (9, 10): "教师节", (10, 1): "国庆节",
    (10, 31): "万圣夜", (11, 11): "双十一", (12, 24): "平安夜", (12, 25): "圣诞节",
}
LUNAR_FEST = {(1, 1): "春节", (1, 15): "元宵", (2, 2): "龙抬头", (5, 5): "端午",
              (7, 7): "七夕", (7, 15): "中元", (8, 15): "中秋", (9, 9): "重阳",
              (12, 8): "腊八"}
CN_MON = ["正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "冬", "腊"]
try:
    from lunardate import LunarDate as _LunarDate
except Exception:
    _LunarDate = None


def _cn_day(n):
    nums = "一二三四五六七八九"
    if n <= 10:
        return "初" + (nums[n - 1] if n < 10 else "十")
    if n < 20:
        return "十" + nums[n - 11]
    if n == 20:
        return "二十"
    if n < 30:
        return "廿" + nums[n - 21]
    return "三十"


def day_sub(d):
    """日期格子的小字：优先节日，其次农历。"""
    f = FESTIVALS.get((d.month, d.day))
    if f:
        return f
    if _LunarDate is None:
        return ""
    try:
        try:
            ld = _LunarDate.from_solar_date(d.year, d.month, d.day)
        except AttributeError:
            ld = _LunarDate.fromSolarDate(d.year, d.month, d.day)
        lf = LUNAR_FEST.get((ld.month, ld.day))
        if lf:
            return lf
        leap = getattr(ld, "isLunarLeap", False)
        mon = ("闰" if leap else "") + CN_MON[max(0, min(11, ld.month - 1))] + "月"
        return mon + _cn_day(ld.day)
    except Exception:
        return ""


# ---------------------------------------------------------------- Win32 常量
GWL_EXSTYLE       = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW  = 0x00000080
WS_EX_APPWINDOW   = 0x00040000
WS_EX_NOACTIVATE  = 0x08000000
HWND_BOTTOM       = 1
HWND_TOPMOST      = -1
HWND_NOTOPMOST    = -2
SWP_NOSIZE        = 0x0001
SWP_NOMOVE        = 0x0002
SWP_NOACTIVATE    = 0x0010
SWP_FRAMECHANGED  = 0x0020
SWP_FLAGS         = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
SWP_NOZORDER      = 0x0004          # v8：刷新样式时不改变 Z 序（0=HWND_TOP 会把窗口提到最前）
SKELETON_ALPHA    = 0.02            # v9：主窗口「不可见事件骨架」固定 alpha（保留鼠标命中，视觉不可见）
SW_RESTORE        = 9               # v11：Win+D 后真正撤销最小化（ShowWindow）


def ensure_base():
    os.makedirs(BASE, exist_ok=True)


def log(msg):
    ensure_base()
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + str(msg) + "\n")
    except Exception:
        pass


def load_config():
    ensure_base()
    cfg = dict(DEFAULT)
    cfg["colors"] = dict(DEFAULT_COLORS)
    if os.path.isfile(CONFIG):
        try:
            with open(CONFIG, "r", encoding="utf-8") as f:
                saved = json.load(f)
            cfg.update(saved)
            c = dict(DEFAULT_COLORS)
            if isinstance(saved.get("colors"), dict):
                c.update(saved["colors"])
            cfg["colors"] = c
        except Exception as e:
            log("load_config error: " + repr(e))
    return cfg


def save_config(cfg):
    ensure_base()
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)


def save_cache(events, stamp, state):
    ensure_base()
    try:
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump({"stamp": stamp, "state": state, "events": events},
                      f, ensure_ascii=False)
    except Exception as e:
        log("save_cache error: " + repr(e))


def load_cache():
    try:
        with open(CACHE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ---------------------------------------------------------------- ics 解析
def to_local(v):
    """返回 (datetime|date, 是否全天)"""
    dt = getattr(v, "dt", v)
    if isinstance(dt, datetime.datetime):
        if dt.tzinfo is not None:
            try:
                dt = dt.astimezone().replace(tzinfo=None)
            except Exception:
                dt = dt.replace(tzinfo=None)
        return dt, False
    if isinstance(dt, datetime.date):
        return dt, True
    return None, False


def _alarm_minutes_all(component):
    """v10：读 VEVENT 里全部 VALARM 的提前分钟数（去重、升序）；无提醒返回 []。"""
    out = []
    try:
        for sub in component.walk("VALARM"):
            trg = sub.get("TRIGGER")
            if trg is None:
                continue
            dt = getattr(trg, "dt", trg)
            if isinstance(dt, datetime.timedelta):
                m = max(0, int(-dt.total_seconds() // 60))
                if m not in out:
                    out.append(m)
                continue
            # 某些实现 TRIGGER 直接是字符串
            st = str(trg)
            if st.startswith("-PT"):
                try:
                    m = int(float(st[3:-1]))
                    if m not in out:
                        out.append(m)
                except Exception:
                    pass
    except Exception:
        pass
    return sorted(out)


def _alarm_minutes(component):
    """兼容旧调用：返回第一个提醒分钟数；无提醒返回 None。"""
    a = _alarm_minutes_all(component)
    return a[0] if a else None


def _alarm_list(v):
    """v10：把提醒字段归一成去重升序的分钟列表；-1/None/空 = 不提醒。"""
    if v is None:
        return []
    seq = list(v) if isinstance(v, (list, tuple, set)) else [v]
    out = []
    for x in seq:
        try:
            n = int(x)
        except Exception:
            continue
        if n >= 0 and n not in out:
            out.append(n)
    return sorted(out)


def _alarm_default(cfg):
    """v10：新建日程默认提醒（兼容旧的单个 int 与新的列表）。"""
    return _alarm_list(cfg.get("alarm_default", [0]))


def parse_calendar(raw, days, today=None, meta=None):
    """把 ical 数据展开成未来 days 天的日程列表。"""
    from icalendar import Calendar

    today = today or datetime.date.today()
    start_d, end_d = today, today + datetime.timedelta(days=days)
    out = []
    cal = Calendar.from_ical(raw)

    comps = None
    try:
        import recurring_ical_events
        s = datetime.datetime.combine(start_d, datetime.time.min,
                                      tzinfo=datetime.timezone.utc)
        e = datetime.datetime.combine(end_d, datetime.time.max,
                                      tzinfo=datetime.timezone.utc)
        comps = list(recurring_ical_events.of(cal).between(s, e))
    except Exception as ex:
        log("recurrence expand fallback: " + repr(ex))
        comps = None
    if comps is None:
        comps = [c for c in cal.walk("VEVENT")]

    for c in comps:
        try:
            title = str(c.get("SUMMARY", "")).strip() or "(无标题)"
            dts = c.get("DTSTART")
            if dts is None:
                continue
            dt, allday = to_local(dts)
            if dt is None:
                continue
            d = dt.date() if isinstance(dt, datetime.datetime) else dt
            if not (start_d <= d <= end_d):
                continue
            dte, _ = to_local(c.get("DTEND")) if c.get("DTEND") else (None, False)
            tlabel = "全天" if allday else dt.strftime("%H:%M")
            sortkey = "0000" if allday else dt.strftime("%H%M")
            location = str(c.get("LOCATION", "") or "").strip()
            desc = str(c.get("DESCRIPTION", "") or "").strip()
            alarms = _alarm_minutes_all(c)      # v10：可多选
            item = {
                "date": d.isoformat(),
                "time": tlabel,
                "title": title,
                "allday": allday,
                "sort": d.isoformat() + sortkey,
                "uid": str(c.get("UID", "")).strip(),
                "start": (d.isoformat() if allday else dt.isoformat(timespec="minutes")),
                "end": (dte.date().isoformat() if (allday and isinstance(dte, datetime.datetime))
                        else (dte.isoformat(timespec="minutes") if isinstance(dte, datetime.datetime)
                              else (dte.isoformat() if isinstance(dte, datetime.date) else ""))),
                "location": location,
                "description": desc,
                "alarm": alarms[0] if alarms else None,   # 兼容旧单值读取
                "alarms": alarms,                        # v10：多选列表
            }
            if meta:
                item.update(meta)
            out.append(item)
        except Exception as ex:
            log("event parse skip: " + repr(ex))
    out.sort(key=lambda x: x["sort"])
    return out


# ---------------------------------------------------------------- 数据源
def _is_remote(cfg):
    return bool(cfg.get("username") and cfg.get("password"))


def _local_path(cfg):
    return cfg.get("local_ics") or os.path.join(BASE, "日程.ics")


def ensure_local_ics(cfg=None):
    cfg = cfg or load_config()
    p = _local_path(cfg)
    try:
        os.makedirs(os.path.dirname(os.path.abspath(p)) or ".", exist_ok=True)
        if not os.path.isfile(p):
            from icalendar import Calendar as IC
            ic = IC()
            ic.add("prodid", "-//DeskCalendar//CN")
            ic.add("version", "2.0")
            ic.add("x-wr-calname", DISPLAY)
            tmp = p + ".tmp"
            with open(tmp, "wb") as f:
                f.write(ic.to_ical())
            os.replace(tmp, p)
            log("local ics created: " + p)
    except Exception as ex:
        log("ensure_local_ics error: " + repr(ex))
    return p


def _load_local_cal(cfg):
    from icalendar import Calendar
    with open(ensure_local_ics(cfg), "rb") as f:
        return Calendar.from_ical(f.read())


def _save_local_cal(cfg, cal):
    p = ensure_local_ics(cfg)
    tmp = p + ".tmp"
    with open(tmp, "wb") as f:
        f.write(cal.to_ical())
    os.replace(tmp, p)
    return p


def _local_vevent(raw):
    from icalendar import Calendar
    for ve in Calendar.from_ical(raw).walk("VEVENT"):
        return ve
    return None


def _mirror_backup(cfg):
    """镜像覆盖前把现有本地 ICS 复制进 backups，绝不丢数据。"""
    try:
        import shutil
        p = _local_path(cfg)
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            os.makedirs(BACKUPS, exist_ok=True)
            dst = os.path.join(BACKUPS, "local_mirror_%s.ics" %
                               datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
            shutil.copy2(p, dst)
    except Exception as ex:
        log("mirror backup error: " + repr(ex))


def _mirror_apply(cfg, raw=None, uid=None, delete=False):
    """v8：所有写操作先落本地 ICS 镜像（含写前备份），再上传云端。"""
    _mirror_backup(cfg)
    cal = _load_local_cal(cfg)
    if uid:
        cal.subcomponents = [c for c in cal.subcomponents
                             if not (str(getattr(c, "name", "")).upper() == "VEVENT"
                                     and str(c.get("UID", "")).strip() == uid)]
    if not delete and raw:
        ve = _local_vevent(raw)
        if ve is not None:
            cal.add_component(ve)
    _save_local_cal(cfg, cal)


def write_local_mirror(cfg, raw_texts):
    """v8：云端拉取成功后，把全部 VEVENT 覆盖成本地 ICS 镜像。
    本地 ICS 路径指到坚果云同步文件夹，即自动同步到坚果云。"""
    from icalendar import Calendar
    _mirror_backup(cfg)
    cal = Calendar()
    cal.add("prodid", "-//DeskCalendar//CN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", DISPLAY)
    seen = set()
    for raw in raw_texts:
        try:
            data = raw.encode("utf-8") if isinstance(raw, str) else raw
            for ve in Calendar.from_ical(data).walk("VEVENT"):
                u = str(ve.get("UID", "")).strip()
                if u and u in seen:
                    continue
                if u:
                    seen.add(u)
                cal.add_component(ve)
        except Exception:
            continue
    _save_local_cal(cfg, cal)
    return len(seen)


def fetch_events(cfg):
    """返回 (events, state_text)。覆盖过去一年 ~ 未来一年，供各视图翻页。"""
    if _is_remote(cfg):
        try:
            import caldav
            client = caldav.DAVClient(
                url=cfg.get("server") or "https://caldav.icloud.com.cn",
                username=cfg["username"], password=cfg["password"], timeout=25)
            calendars = list(client.principal().calendars())
            if not calendars:
                return [], "已连接，但未发现可同步的日历"
            merged = []
            raws = []          # v8：云端原始数据，用于覆盖本地 ICS 镜像
            now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=365)
            end = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=420)
            for cal in calendars:
                try:
                    results = cal.date_search(now, end)
                except Exception as ex:
                    log("date_search skip: " + repr(ex))
                    continue
                for r in results:
                    try:
                        data = r.data
                        if isinstance(data, str):
                            data = data.encode("utf-8")
                        raw_text = data.decode("utf-8", "ignore")
                        raws.append(raw_text)
                        meta = {"cal_url": str(getattr(cal, "url", "") or ""),
                                "raw_text": raw_text, "source": "caldav"}
                        merged.extend(parse_calendar(
                            data, 800,
                            today=datetime.date.today() - datetime.timedelta(days=365),
                            meta=meta))
                    except Exception as ex:
                        log("ics parse skip: " + repr(ex))
            seen, uniq = set(), []
            for e in merged:
                k = (e.get("uid") or "") + "|" + e["date"] + "|" + e["time"] + "|" + e["title"]
                if k not in seen:
                    seen.add(k)
                    uniq.append(e)
            uniq.sort(key=lambda x: x["sort"])
            try:
                write_local_mirror(cfg, raws)
            except Exception as ex:
                log("mirror write error: " + repr(ex))
            return uniq, "云端日历 · " + datetime.datetime.now().strftime("%H:%M")
        except Exception as ex:
            log("caldav error: " + traceback.format_exc())
            return [], "连接失败：" + type(ex).__name__
    try:
        with open(ensure_local_ics(cfg), "rb") as f:
            raw = f.read()
        evs = parse_calendar(
            raw, 800,
            today=datetime.date.today() - datetime.timedelta(days=365),
            meta={"source": "local", "cal_url": "", "raw_text": ""})
        return evs, "本地日历 · " + datetime.datetime.now().strftime("%H:%M")
    except Exception as ex:
        log("local ics error: " + repr(ex))
        return [], "本地 ICS 读取失败"


# ---------------------------------------------------------------- 写入
def _client(cfg):
    import caldav
    return caldav.DAVClient(
        url=cfg.get("server") or "https://caldav.icloud.com.cn",
        username=cfg["username"], password=cfg["password"], timeout=25)


def _calendars(cfg):
    client = _client(cfg)
    return client, list(client.principal().calendars())


def _pick_calendar(cals, cal_url=""):
    for c in cals:
        if cal_url and str(getattr(c, "url", "") or "") == cal_url:
            return c
    return cals[0] if cals else None


def _find_event(cfg, uid, cal_url=""):
    _, cals = _calendars(cfg)
    target = _pick_calendar(cals, cal_url)
    order = [target] + [c for c in cals if c is not target]
    for c in order:
        if c is None:
            continue
        try:
            ev = c.event_by_uid(uid)
            if ev:
                return ev
        except Exception:
            pass
    return None


def _apply_fields(ve, title, start_str, end_str, allday,
                  location="", description="", alarm=None, uid=None):
    """把字段写进一个 icalendar VEVENT（保留 UID/DTSTAMP/其它已有属性）。"""
    if uid:
        ve["UID"] = uid
    # 清掉要重建的字段（避免重复）
    for key in ("SUMMARY", "DTSTART", "DTEND", "LOCATION", "DESCRIPTION"):
        try:
            if key in ve:
                del ve[key]
        except Exception:
            pass
    # 清掉旧 VALARM
    try:
        ve.subcomponents = [s for s in ve.subcomponents
                            if str(getattr(s, "name", "")).upper() != "VALARM"]
    except Exception:
        pass
    if allday:
        d = datetime.date.fromisoformat(start_str[:10])
        ve.add("dtstart", d)
        try:
            d2 = datetime.date.fromisoformat(end_str[:10])
        except Exception:
            d2 = d + datetime.timedelta(days=1)
        if d2 <= d:
            d2 = d + datetime.timedelta(days=1)
        ve.add("dtend", d2)
    else:
        s = datetime.datetime.fromisoformat(start_str)
        try:
            e = datetime.datetime.fromisoformat(end_str)
        except Exception:
            e = s + datetime.timedelta(hours=1)
        if e <= s:
            e = s + datetime.timedelta(hours=1)
        ve.add("dtstart", s)
        ve.add("dtend", e)
    ve.add("summary", title or "(无标题)")
    if location:
        ve.add("location", location)
    if description:
        ve.add("description", description)
    # v10：提前提醒可多选 —— 同一日程写多个标准 VALARM（读时全部读回）
    _mins = _alarm_list(alarm)
    if _mins:
        from icalendar import Alarm
        for _m in _mins:
            a = Alarm()
            a.add("action", "DISPLAY")
            a.add("description", title or "日程提醒")
            a.add("trigger", datetime.timedelta(minutes=-_m))
            ve.add_component(a)
    return ve


def _build_ical(title, start_str, end_str, allday, uid=None,
                location="", description="", alarm=None):
    """构造完整 VCALENDAR。"""
    from icalendar import Calendar as IC, Event as IE
    ie = IE()
    ie.add("uid", uid or (uuid.uuid4().hex + "@deskcalendar"))
    ie.add("dtstamp", datetime.datetime.now(datetime.timezone.utc))
    _apply_fields(ie, title, start_str, end_str, allday,
                  location=location, description=description, alarm=alarm)
    ic = IC()
    ic.add("prodid", "-//DeskCalendar//CN")
    ic.add("version", "2.0")
    ic.add_component(ie)
    return ic.to_ical()


def _rewrite_raw(raw_text, uid, title, start_str, end_str, allday,
                 location="", description="", alarm=None):
    """基于云端原始 .ics 改写，保留其它一切字段（参与人、附件、重复规则等）。"""
    from icalendar import Calendar as IC
    try:
        cal = IC.from_ical(raw_text.encode("utf-8") if isinstance(raw_text, str) else raw_text)
    except Exception:
        return None
    target = None
    for ve in cal.walk("VEVENT"):
        if str(ve.get("UID", "")).strip() == uid:
            target = ve
            break
    if target is None:
        for ve in cal.walk("VEVENT"):
            target = ve
            break
    if target is None:
        return None
    _apply_fields(target, title, start_str, end_str, allday,
                  location=location, description=description, alarm=alarm)
    return cal.to_ical()


def backup_snapshot(events, tag="write"):
    """写操作前留一份可导入的 .ics 快照。"""
    try:
        os.makedirs(BACKUPS, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        from icalendar import Calendar as IC, Event as IE
        ic = IC()
        ic.add("prodid", "-//DeskCalendar Backup//CN")
        ic.add("version", "2.0")
        ic.add("x-wr-calname", DISPLAY + " 备份 " + stamp)
        n = 0
        for e in events:
            try:
                ve = IE()
                ve.add("uid", e.get("uid") or (uuid.uuid4().hex + "@deskcalendar"))
                ve.add("summary", e.get("title") or "(无标题)")
                if e.get("location"):
                    ve.add("location", e["location"])
                if e.get("description"):
                    ve.add("description", e["description"])
                if e.get("alarm") is not None:
                    from icalendar import Alarm
                    a = Alarm()
                    a.add("action", "DISPLAY")
                    a.add("description", e.get("title") or "日程提醒")
                    a.add("trigger", datetime.timedelta(minutes=-int(e["alarm"])))
                    ve.add_component(a)
                if e.get("allday"):
                    ve.add("dtstart", datetime.date.fromisoformat(e["start"][:10]))
                    ve.add("dtend", datetime.date.fromisoformat((e.get("end") or e["start"])[:10]))
                else:
                    ve.add("dtstart", datetime.datetime.fromisoformat(e["start"]))
                    ve.add("dtend", datetime.datetime.fromisoformat(e["end"] or e["start"]))
                ic.add_component(ve)
                n += 1
            except Exception:
                pass
        p = os.path.join(BACKUPS, "snapshot_%s_%s.ics" % (stamp, tag))
        with open(p, "wb") as f:
            f.write(ic.to_ical())
        log("backup written: %s (%d events)" % (p, n))
        return p
    except Exception as ex:
        log("backup error: " + repr(ex))
        return ""


def write_probe(cfg):
    """实测服务端是否接受写入：建一条测试日程并立刻删除。"""
    if not (cfg.get("username") and cfg.get("password")):
        return False, "尚未填写 CalDAV 凭证"
    uid = "probe-" + uuid.uuid4().hex + "@deskcalendar"
    title = "[桌面日程] 写入能力测试（可删除）"
    d = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    raw = _build_ical(title, d, d, True, uid=uid)
    try:
        _, cals = _calendars(cfg)
        cal = _pick_calendar(cals)
        if cal is None:
            return False, "未发现日历集合"
        cal.save_event(raw.decode("utf-8"))
        log("write_probe: save_event OK")
    except Exception as ex:
        log("write_probe save FAILED: " + traceback.format_exc())
        return False, "服务端拒绝写入（%s：%s）" % (type(ex).__name__, str(ex)[:160])
    try:
        ev = _find_event(cfg, uid)
        if ev:
            ev.delete()
            log("write_probe: cleanup OK")
    except Exception as ex:
        log("write_probe cleanup FAILED: " + repr(ex))
    return True, "服务端接受写入，测试日程已建并删除"


def write_create(cfg, events, title, start_str, end_str, allday,
                 location="", description="", alarm=None):
    backup_snapshot(events, "create")
    raw = _build_ical(title, start_str, end_str, allday,
                      location=location, description=description, alarm=alarm)
    # v8：先落本地 ICS 镜像（含写前备份），再上传 Framagenda 云端
    _mirror_apply(cfg, raw=raw)
    if not _is_remote(cfg):
        return "新建成功（已写入本地 ICS）"
    _, cals = _calendars(cfg)
    cal = _pick_calendar(cals)
    if cal is None:
        raise RuntimeError("未发现日历集合")
    cal.save_event(raw.decode("utf-8"))
    return "新建成功（本地已保存，已上传云端）"


def write_update(cfg, events, ev, title, start_str, end_str, allday,
                 location="", description="", alarm=None):
    backup_snapshot(events, "update")
    uid = ev.get("uid")
    if not uid:
        raise RuntimeError("该日程缺少 UID，无法定位")
    raw = _rewrite_raw(ev.get("raw_text", ""), uid, title, start_str, end_str, allday,
                       location=location, description=description, alarm=alarm)
    if raw is None:
        raw = _build_ical(title, start_str, end_str, allday, uid=uid,
                          location=location, description=description, alarm=alarm)
    # v8：先落本地 ICS 镜像（含写前备份），再上传 Framagenda 云端
    _mirror_apply(cfg, raw=raw, uid=uid)
    if not _is_remote(cfg):
        return "修改成功（已写入本地 ICS）"
    target = _find_event(cfg, uid, ev.get("cal_url", ""))
    if target is None:
        raise RuntimeError("服务端找不到该日程（可能已被删除）")
    try:
        target.save(raw_data=raw, no_create=True)
    except Exception as ex:
        log("save(raw_data) fallback: " + repr(ex))
        try:
            target.data = raw
            target.save(no_create=True)
        except Exception as ex2:
            raise RuntimeError("写回失败：%s/%s" % (type(ex).__name__, type(ex2).__name__))
    return "修改成功（本地已保存，已上传云端）"


def write_delete(cfg, events, ev):
    backup_snapshot(events, "delete")
    uid = ev.get("uid")
    if not uid:
        raise RuntimeError("该日程缺少 UID，无法定位")
    # v8：先落本地 ICS 镜像（含写前备份），再上传 Framagenda 云端
    _mirror_apply(cfg, uid=uid, delete=True)
    if not _is_remote(cfg):
        return "删除成功（已写入本地 ICS）"
    target = _find_event(cfg, uid, ev.get("cal_url", ""))
    if target is None:
        raise RuntimeError("服务端找不到该日程")
    target.delete()
    return "删除成功（本地已保存，已上传云端）"


# ---------------------------------------------------------------- 开机自启
def set_autostart(enable):
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        startup = shell.SpecialFolders("Startup")
        lnk = os.path.join(startup, DISPLAY + ".lnk")
        if enable:
            s = shell.CreateShortcut(lnk)
            s.TargetPath = os.path.abspath(sys.executable)
            s.WorkingDirectory = os.path.dirname(os.path.abspath(sys.executable))
            s.IconLocation = os.path.abspath(sys.executable) + ",0"
            s.Description = DISPLAY + " · 日历面板（开机自启）"
            s.Save()
            log("autostart ON -> " + lnk)
        else:
            if os.path.isfile(lnk):
                os.remove(lnk)
            log("autostart OFF")
        return True, lnk
    except Exception as ex:
        log("autostart error: " + repr(ex))
        return False, repr(ex)


# ---------------------------------------------------------------- 预览/自检
SAMPLE = [
    {"date": (datetime.date.today()).isoformat(), "time": "09:30", "title": "示例：组会汇报", "allday": False, "sort": "0000"},
    {"date": (datetime.date.today()).isoformat(), "time": "14:00", "title": "示例：交课程论文", "allday": False, "sort": "0001"},
    {"date": (datetime.date.today() + datetime.timedelta(days=1)).isoformat(), "time": "全天", "title": "示例：实验采样", "allday": True, "sort": "0002"},
]


def make_preview(events, state, cfg=None):
    from PIL import Image, ImageDraw, ImageFont
    C = palette(cfg or DEFAULT)
    W, H = 480, 360
    im = Image.new("RGBA", (W, H), _rgba(C["bg"], 235))
    d = ImageDraw.Draw(im)
    def font(sz):
        for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
                  r"C:\Windows\Fonts\simhei.ttf"):
            if os.path.isfile(p):
                try:
                    return ImageFont.truetype(p, sz)
                except Exception:
                    pass
        return ImageFont.load_default()
    f_title, f_head, f_day, f_ev, f_tip = font(18), font(11), font(13), font(12), font(10)
    d.rectangle((0, 0, W, 4), fill=_rgba(C["accent"], 255))
    d.text((16, 14), DISPLAY + " · 样式预览", font=f_title, fill=_rgba(C["bright"], 255))
    d.text((16, 40), state, font=f_head, fill=_rgba(C["day"], 255))
    d.line((16, 60, W - 16, 60), fill=_rgba(C["line"], 255), width=1)
    y = 70
    groups = {}
    for e in events[:40]:
        groups.setdefault(e["date"], []).append(e)
    if not groups:
        d.text((16, y + 10), "暂无日程/未配置数据源", font=f_ev, fill=_rgba(C["dim"], 255))
    for ds in sorted(groups)[:10]:
        dt = datetime.date.fromisoformat(ds)
        mark = " 今天" if dt == datetime.date.today() else ""
        color = C["today"] if dt == datetime.date.today() else C["day"]
        d.text((16, y), "%s %s%s" % (ds, WEEK[dt.weekday()], mark), font=f_day, fill=_rgba(color, 255))
        y += 22
        for e in groups[ds][:4]:
            d.rectangle((26, y + 1, 30, y + 15), fill=_rgba(C["bar"], 255))
            d.text((36, y), e["time"], font=f_ev, fill=_rgba(C["time"], 255))
            d.text((88, y), e["title"][:22], font=f_ev, fill=_rgba(C["bright"], 255))
            y += 20
        y += 6
        if y > H - 44:
            break
    d.line((16, H - 34, W - 16, H - 34), fill=_rgba(C["line"], 255), width=1)
    d.text((16, H - 26), "样式预览 · 双击日程可编辑 · ＋可新建", font=f_tip, fill=_rgba(C["dim"], 255))
    im.save(PREVIEW)
    return PREVIEW

def _rgba(hexcolor, alpha=255):
    h = hexcolor.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def selftest():
    print(DISPLAY + " selftest v5", flush=True)
    cfg = load_config()
    print("config:", CONFIG, flush=True)
    print("config keys:", sorted(cfg.keys()), flush=True)
    print("mode/view/theme/scale/alpha:", cfg.get("mode"), cfg.get("view"),
          cfg.get("theme"), cfg.get("scale"), cfg.get("alpha"), flush=True)
    print("colors:", cfg.get("colors"), flush=True)
    mods = ["caldav", "icalendar", "recurring_ical_events", "pystray", "win32gui", "PIL", "tkinter", "lunardate"]
    for m in mods:
        try:
            __import__(m)
            print("  module OK:", m, flush=True)
        except Exception as e:
            print("  module FAIL:", m, repr(e), flush=True)
    C = palette(cfg)
    assert len(C["bg"]) == 7 and C["bg"].startswith("#")
    print("  palette OK:", C["bg"], C["bar"], C["text"], C["border"], flush=True)
    assert len(ALL_COLORS) == 30, len(ALL_COLORS)
    print("  swatches:", len(ALL_COLORS), flush=True)
    # ics 往返：位置/备注/提醒
    demo = (b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//selftest//EN\r\n"
            b"BEGIN:VEVENT\r\nUID:t1\r\nDTSTART:20261201T093000Z\r\n"
            b"DTEND:20261201T103000Z\r\nSUMMARY:\xe8\x87\xaa\xe6\xa3\x80\xe6\x97\xa5\xe7\xa8\x8b\r\n"
            b"LOCATION:\xe8\xa5\xbf\xe5\x8d\x97\xe4\xba\xa4\xe5\xa4\xa7\r\n"
            b"DESCRIPTION:\xe5\xa4\x87\xe6\xb3\xa8\xe6\xb5\x8b\xe8\xaf\x95\r\n"
            b"BEGIN:VALARM\r\nACTION:DISPLAY\r\nDESCRIPTION:x\r\nTRIGGER:-PT15M\r\nEND:VALARM\r\n"
            b"END:VEVENT\r\nEND:VCALENDAR\r\n")
    ev = parse_calendar(demo, 30)
    print("ics parse OK, events:", len(ev), flush=True)
    if ev:
        print("  location:", ev[0].get("location"), "desc:", ev[0].get("description"),
              "alarm:", ev[0].get("alarm"), flush=True)
        assert ev[0].get("alarm") == 15
    raw = _build_ical("测试新建", "2026-12-05", "2026-12-05", True,
                      location="图书馆", description="带备注", alarm=10)
    print("build_ical OK, bytes:", len(raw), "VALARM:", b"VALARM" in raw, flush=True)
    back = parse_calendar(raw, 30, today=datetime.date(2026, 12, 1))
    print("  roundtrip:", [(e["title"], e["location"], e["description"], e["alarm"]) for e in back], flush=True)
    assert back and back[0]["location"] == "图书馆" and back[0]["alarm"] == 10
    raw10 = _build_ical("多提醒", "2026-12-06", "2026-12-06", True,
                        alarm=[5, 15, 60])
    bk10 = parse_calendar(raw10, 30, today=datetime.date(2026, 12, 1))
    assert bk10 and bk10[0]["alarms"] == [5, 15, 60], bk10
    print("  multi-alarm roundtrip OK:", bk10[0]["alarms"], flush=True)
    # 基于原 raw 改写，验证不丢字段
    if ev:
        uid = ev[0]["uid"]
        rw = _rewrite_raw(demo.decode("utf-8"), uid, "改过的标题", "2026-12-01T14:00",
                          "2026-12-01T15:00", False, location="新位置", description="新备注", alarm=30)
        chk = parse_calendar(rw, 30, today=datetime.date(2026, 12, 1))
        print("  rewrite:", [(e["title"], e["location"], e["description"], e["alarm"]) for e in chk], flush=True)
        assert chk and chk[0]["title"] == "改过的标题" and chk[0]["alarm"] == 30
    p = backup_snapshot(ev, "selftest")
    print("backup OK:", os.path.isfile(p), p, flush=True)
    p = make_preview(SAMPLE, "自检模式 · 样式预览（非真实日程）", cfg)
    print("preview:", p, os.path.getsize(p), "bytes", flush=True)
    print("SELFTEST DONE", flush=True)


def writetest():
    cfg = load_config()
    ok, msg = write_probe(cfg)
    cfg["writable"] = "yes" if ok else "no"
    save_config(cfg)
    print(json.dumps({"writable": cfg["writable"], "ok": ok, "msg": msg},
                     ensure_ascii=False), flush=True)


# ================================================================ 主程序
class App:
    def __init__(self):
        import tkinter as tk
        from tkinter import messagebox
        self.tk = tk
        self.messagebox = messagebox
        self.cfg = load_config()
        # v10：唯一窗口模式 = 仅桌面；旧配置里的 topmost/normal 一律归一
        if self.cfg.get("mode") != "desktop":
            self.cfg["mode"] = "desktop"
        self.events = []
        self.state = "启动中…"
        self.stamp = "—"
        self._drag = None
        self._resize = None
        self.tray = None
        self.writing = False
        self.win_w = 0
        self.win_h = 0
        self._notified = set()
        self._tip_win = None
        self._user_hidden = False   # v11：运行时「用户主动隐藏」标志，巡检以此为准
        self._cell_data = {}
        self._month_rows = 5
        self._vscroll = None
        self._vhint = None
        self.scale = float(self.cfg.get("scale", 1.00))
        try:
            self.density = max(0.60, min(1.80, float(self.cfg.get("density", DENSITY_STD))))
        except Exception:
            self.density = DENSITY_STD
        self._snap_top = False
        self.font_cn = self.cfg.get("font_cn") if self.cfg.get("font_cn") in CN_FONTS else "黑体"
        self.font_en = self.cfg.get("font_en") if self.cfg.get("font_en") in EN_FONTS else "Times New Roman"
        self.FCN = cn_face(self.font_cn)  # 全局字体族（替换原 Microsoft YaHei）
        self.FEN = self.font_en            # 纯时间/数字用
        try:
            self.font_delta = max(FONT_DELTA_MIN, min(FONT_DELTA_MAX,
                                 int(self.cfg.get("font_delta", FONT_STD_DELTA))))
        except Exception:
            self.font_delta = FONT_STD_DELTA
        self.C = palette(self.cfg)
        self.view = self.cfg.get("view", "month")
        if self.view not in VIEW_NAME:
            self.view = "month"
        _t = datetime.date.today()
        self.view_year, self.view_month = _t.year, _t.month
        self.anchor = _t
        self.body = None
        self.lbl_month = None
        self.grid_host = None
        self.head_host = None
        self._cell_data = {}
        self.event_refs = []

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.withdraw()
        self._resolve_fonts()      # 用系统真实字体表校验，避免族名不存在导致静默回退
        self.build_window()
        self.render()
        c = load_cache()
        if c and c.get("events"):
            self.events = c["events"]
            self.stamp = c.get("stamp", "—")
            self.state = "缓存快照（正在刷新）"
            self.render()
        self.setup_tray()
        self.apply_window_style()
        self.root.deiconify()
        self.root.after(200, lambda: self.apply_window_style())
        self.root.after(300, self.first_load)
        self.root.after(300, self._pulse)
        self.root.after(4000, self._notify_tick)
        self.root.mainloop()

    # ---- v8：底色透明（只留文字和日程条）
    def _ghost_on(self):
        try:
            return (bool(self.cfg.get("hidden_bg", False)) or
                    float(self.cfg.get("alpha", 0.80)) <= 0.02)
        except Exception:
            return bool(self.cfg.get("hidden_bg", False))

    def _apply_ghost(self):
        """v9：主窗口固定为「不可见事件骨架」。

        可见内容全部由画面层（_txt，UpdateLayeredWindow）绘制；这里不再用
        整窗 -alpha 表达用户不透明度，也不再用 -transparentcolor 抠色，
        因此底层不可能露出第二层文字、黑字、重影或半透明字体。"""
        try:
            self.root.attributes("-transparentcolor", "")
        except Exception:
            pass
        try:
            self.root.attributes("-alpha", SKELETON_ALPHA)
        except Exception:
            pass

    # ---- 尺寸/字号
    def _f(self, base):
        # v5：字号档 -3~+6，每档 10%；同时作用于间距，保持整体协调
        factor = 1.0 + getattr(self, "font_delta", 0) * 0.10
        return max(6, int(round(base * self.scale * factor)))

    def _resolve_fonts(self):
        """校验字体族名在本机 Tk 里真实存在；不同 Windows 版本注册名可能是中文或英文。"""
        try:
            from tkinter import font as tkfont
            fams = set(tkfont.families(self.root))
            def pick(name, alias, fallback):
                if name in fams:
                    return name
                if alias in fams:
                    return alias
                for f in (fallback, "微软雅黑", "Microsoft YaHei UI", "Arial"):
                    if f in fams:
                        return f
                return name
            self.FCN = pick(self.font_cn, CN_FONT_ALIAS.get(self.font_cn, ""), "黑体")
            self.FEN = pick(self.font_en, "", "Times New Roman")
        except Exception:
            pass

    def F(self, size, bold=False, latin=False):
        """统一字体族：中文文本用中文字体，纯时间/数字用英文字体。"""
        fam = self.FEN if latin else self.FCN
        return (fam, size, "bold") if bold else (fam, size)

    def set_fonts(self, cn=None, en=None, delta=None):
        """字体设置：改完立即写盘并重建面板。"""
        if cn is not None and cn in CN_FONTS:
            self.cfg["font_cn"] = cn
            self.font_cn = cn
        if en is not None and en in EN_FONTS:
            self.cfg["font_en"] = en
            self.font_en = en
        if cn is not None or en is not None:
            self.FCN = cn_face(self.font_cn)
            self.FEN = self.font_en
            self._resolve_fonts()
        if delta is not None:
            try:
                d = max(FONT_DELTA_MIN, min(FONT_DELTA_MAX, int(delta)))
            except Exception:
                d = FONT_STD_DELTA
            self.cfg["font_delta"] = d
            self.font_delta = d
        save_config(self.cfg)
        self.build_window()
        self.apply_window_style()
        self.render()
        log("fonts -> %s/%s/%+d" % (self.font_cn, self.font_en, self.font_delta))

    def _wh(self):
        """默认 4:3 横向尺寸；用户拉伸过则用其保存值。"""
        w = int(self.cfg.get("win_w") or 0)
        h = int(self.cfg.get("win_h") or 0)
        if w >= 320 and h >= 240:
            return w, h
        base_w, base_h = 560, 560           # 1:1
        return max(320, int(base_w * self.scale)), max(240, int(base_h * self.scale))

    def _apply_geometry(self):
        w, h = self._wh()
        self.win_w, self.win_h = w, h
        sw = self.root.winfo_screenwidth()
        self.root.geometry("%dx%d+%d+%d" % (w, h, max(0, sw - w - 16), 16))
        self._sync_text_geometry()

    # ---- 构建/重建整个面板
    def build_window(self):
        tk = self.tk
        self.C = palette(self.cfg)
        if getattr(self, "panel", None) is not None:
            try:
                self.panel.destroy()
            except Exception:
                pass
        self._apply_geometry()
        C = self.C
        self.root.configure(bg=C["bg"])
        self._apply_ghost()

        panel = tk.Frame(self.root, bg=C["bg"])
        # v9：内缩 6px，给最外缘的拉伸手柄留出独立命中带（不与内容抢鼠标）
        panel.pack(fill="both", expand=True, padx=6, pady=6)
        self.panel = panel

        # ---- 标题栏（可拖动）
        bar = tk.Frame(panel, bg=C["bar"], height=self._f(38))
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        self.lbl_title = tk.Label(bar, text=DISPLAY + " · " + VIEW_NAME[self.view],
                                  bg=C["bar"], fg=C["bar_fg"],
                                  font=(self.FCN, self._f(10), "bold"))
        self.lbl_title.pack(side="left", padx=self._f(10))
        btn = dict(bd=0, relief="flat", font=(self.FCN, self._f(9)),
                   bg=C["bar"], fg=C["bar_fg"], activebackground=C["accent"],
                   activeforeground=C["btn_fg"], padx=self._f(5))
        # 右侧：设置/最小化/最大化/新建/关闭
        # side="right" 为逆序堆叠，故按 右→左 的期望顺序反向 pack：
        # 最终从左到右 = ＋新建/设置/—/□/×
        self._close_btn = tk.Button(bar, text="×", command=self.quit, **btn)
        self._close_btn.pack(side="right", padx=1)
        self._close_btn.lift()          # v10：确保在标题栏最上层，点得到「×」
        tk.Button(bar, text="□", command=self.maximize, **btn).pack(side="right", padx=1)
        tk.Button(bar, text="—", command=self.minimize, **btn).pack(side="right", padx=1)
        tk.Button(bar, text="设置", command=lambda: self.open_settings(), **btn).pack(side="right", padx=1)
        tk.Button(bar, text="＋ 新建", command=lambda: self.open_editor(None), **btn).pack(side="right", padx=1)
        for wdg in (bar, self.lbl_title):
            wdg.bind("<Button-1>", self.drag_start)
            wdg.bind("<B1-Motion>", self.drag_move)
            wdg.bind("<ButtonRelease-1>", self.drag_end)
            wdg.bind("<Double-Button-1>", lambda e: self.maximize())

        # ---- 状态栏
        self.lbl_state = tk.Label(panel, text="", bg=C["bg"], fg=C["day"],
                                  font=(self.FCN, self._f(9)), anchor="w")
        self.lbl_state.pack(fill="x", padx=self._f(10), pady=(self._f(6), self._f(3)))

        # ---- 导航 + 视图切换
        nav = tk.Frame(panel, bg=C["bg"])
        nav.pack(fill="x", padx=self._f(10), pady=(self._f(2), self._f(3)))
        nav_btn = dict(bg=C["bar"], fg=C["bar_fg"], bd=0,
                       font=(self.FCN, self._f(9), "bold"),
                       activebackground=C["accent"], activeforeground=C["btn_fg"])
        tk.Button(nav, text="<", width=3, command=lambda: self.shift_view(-1), **nav_btn).pack(side="left")
        self.lbl_month = tk.Label(nav, text="", bg=C["bg"], fg=C["bright"],
                                  font=(self.FCN, self._f(11), "bold"))
        self.lbl_month.pack(side="left", expand=True)
        tk.Button(nav, text="今天", command=self.go_today, **nav_btn).pack(side="left", padx=self._f(2))
        tk.Button(nav, text=">", width=3, command=lambda: self.shift_view(1), **nav_btn).pack(side="left")

        vrow = tk.Frame(panel, bg=C["bg"])
        vrow.pack(fill="x", padx=self._f(10), pady=(0, self._f(3)))
        self._view_btns = {}
        for key, name in VIEWS:
            b = tk.Button(vrow, text=name, command=lambda k=key: self.set_view(k),
                          bg=C["bar"] if key != self.view else C["accent"],
                          fg=C["btn_fg"] if key == self.view else C["bar_fg"],
                          bd=0, font=(self.FCN, self._f(8)),
                          activebackground=C["accent"], activeforeground=C["btn_fg"],
                          padx=self._f(6))
            b.pack(side="left", padx=1, fill="x", expand=True)
            self._view_btns[key] = b

        # ---- 内容区（各视图共用）
        self.body = tk.Frame(panel, bg=C["bg"])
        self.body.pack(fill="both", expand=True, padx=self._f(10), pady=(self._f(2), self._f(2)))

        self.tip = None   # v8：底部整行提示已删除，说明统一迁到「帮助说明」页

        # ---- 八向拉伸手柄
        self._build_grips()
        self.root.bind("<Control-MouseWheel>", self.on_wheel)

    def _build_grips(self):
        """v10：八向拉伸手柄挂在主窗口最外缘（root），四边 8px、四角 12px。

        手柄沉到 panel 之下：只在不覆盖内容的 6px 外缘命中，标题栏「×」、
        设置、新建等按钮照常可点。视觉零色块：手柄标记 _dc_grip，画面层
        绘制时跳过；底色整块已铺满，所以手柄位置看起来就是普通底色。
        """
        tk, C = self.tk, self.C
        host = self.root
        g, gc = 8, 12        # v10：只占最外缘命中带，不伸进标题栏抢按钮点击
        spec = [
            ("n",  dict(relx=0.0, rely=0.0, relwidth=1.0, height=g)),
            ("s",  dict(relx=0.0, rely=1.0, relwidth=1.0, height=g, y=-g)),
            ("w",  dict(relx=0.0, rely=0.0, width=g, relheight=1.0)),
            ("e",  dict(relx=1.0, x=-g, rely=0.0, width=g, relheight=1.0)),
            ("nw", dict(relx=0.0, rely=0.0, width=gc, height=gc)),
            ("ne", dict(relx=1.0, x=-gc, rely=0.0, width=gc, height=gc)),
            ("sw", dict(relx=0.0, rely=1.0, y=-gc, width=gc, height=gc)),
            ("se", dict(relx=1.0, x=-gc, rely=1.0, y=-gc, width=gc, height=gc)),
        ]
        cursor = {"n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
                  "w": "sb_h_double_arrow", "e": "sb_h_double_arrow",
                  "nw": "top_left_corner", "ne": "top_right_corner",
                  "sw": "bottom_left_corner", "se": "bottom_right_corner"}
        # v10：重建面板时先清掉旧手柄，避免 root 上越积越多
        for _old in getattr(self, "_grip_frames", []) or []:
            try:
                _old.destroy()
            except Exception:
                pass
        self._grip_frames = []
        for direction, place_kw in spec:
            f = tk.Frame(host, bg=C["bg"], cursor=cursor[direction])
            f._dc_grip = True
            f.place(**place_kw)
            f.bind("<Button-1>", lambda e, d=direction: self.resize_start(e, d))
            f.bind("<B1-Motion>", self.resize_move)
            f.bind("<ButtonRelease-1>", self.resize_end)
            # v10：沉到 panel 之下 —— 只在最外缘命中，绝不盖住「×」等按钮
            f.lower()
            self._grip_frames.append(f)

    # ---- 拖动/拉伸
    def drag_start(self, e):
        self._hide_tip()
        self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())

    def drag_move(self, e):
        if not self._drag:
            return
        x0, y0, wx, wy = self._drag
        self._snap_top = (e.y_root <= 4)
        self.root.geometry("+%d+%d" % (wx + e.x_root - x0, wy + e.y_root - y0))
        self._sync_text_geometry()

    def drag_end(self, e):
        """v8：拖到屏幕上边缘松手 = 最大化（只占工作区，不盖任务栏）。"""
        try:
            if getattr(self, "_snap_top", False):
                self.maximize()
        except Exception:
            pass
        self._snap_top = False
        self._drag = None

    def resize_start(self, e, direction):
        self._hide_tip()
        self._resize = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y(),
                        self.root.winfo_width(), self.root.winfo_height(), direction)

    def resize_move(self, e):
        if not self._resize:
            return
        x0, y0, wx, wy, w, h, d = self._resize
        dx, dy = e.x_root - x0, e.y_root - y0
        nx, ny, nw, nh = wx, wy, w, h
        if "w" in d:
            nx, nw = wx + dx, w - dx
        if "e" in d:
            nw = w + dx
        if "n" in d:
            ny, nh = wy + dy, h - dy
        if "s" in d:
            nh = h + dy
        nw, nh = max(320, nw), max(240, nh)
        self.root.geometry("%dx%d+%d+%d" % (nw, nh, nx, ny))
        self.win_w, self.win_h = nw, nh
        self._sync_text_geometry()

    def resize_end(self, e):
        if not self._resize:
            return
        self._resize = None
        self.cfg["win_w"], self.cfg["win_h"] = int(self.win_w), int(self.win_h)
        save_config(self.cfg)
        log("window resized -> %dx%d" % (self.win_w, self.win_h))
        self.render()          # v9：仅在松手时重绘一次，拖动全程零重绘

    def on_wheel(self, e):
        """v10：Ctrl+滚轮 = 等比缩放窗口大小（内容密度只留设置页滑块）。"""
        step = 1.08 if getattr(e, "delta", 0) > 0 else 1.0 / 1.08
        w = max(320, min(1600, int(round((self.win_w or 560) * step))))
        h = max(240, min(1200, int(round((self.win_h or 560) * step))))
        if (w, h) == (int(self.win_w or 0), int(self.win_h or 0)):
            return
        self.win_w, self.win_h = w, h
        self.cfg["win_w"], self.cfg["win_h"] = w, h
        try:
            self.cfg.setdefault("view_size", {})[self.view] = [w, h]
        except Exception:
            pass
        if getattr(self, "_wheel_job", None):
            try:
                self.root.after_cancel(self._wheel_job)
            except Exception:
                pass
        self._wheel_job = self.root.after(160, self._wheel_apply)

    def _wheel_apply(self):
        """滚轮停 160ms 后再改几何/写盘/重绘一次，避免连续滚动卡顿。"""
        self._wheel_job = None
        try:
            self.root.geometry("%dx%d+%d+%d" % (
                int(self.win_w), int(self.win_h),
                self.root.winfo_x(), self.root.winfo_y()))
        except Exception:
            pass
        save_config(self.cfg)
        self.render()

    def _debounce_save(self):
        if getattr(self, "_save_job", None):
            try:
                self.root.after_cancel(self._save_job)
            except Exception:
                pass
        self._save_job = self.root.after(600, self._persist_appearance)

    def _persist_appearance(self):
        self.cfg["scale"] = round(self.scale, 2)
        self.cfg["win_w"], self.cfg["win_h"] = int(self.win_w), int(self.win_h)
        save_config(self.cfg)

    # ---- Win32 窗口句柄
    def _hwnd(self):
        try:
            import win32gui
            h = self.root.winfo_id()
            return win32gui.GetParent(h) or h
        except Exception:
            return 0

    def apply_window_style(self):
        try:
            import win32gui
            h = self._hwnd()
            if not h:
                return
            mode = "desktop"          # v10：唯一模式
            style = win32gui.GetWindowLong(h, GWL_EXSTYLE)
            style &= ~(WS_EX_TOOLWINDOW | WS_EX_APPWINDOW | WS_EX_NOACTIVATE)
            if self.cfg.get("click_through"):
                style |= WS_EX_TRANSPARENT
            else:
                style &= ~WS_EX_TRANSPARENT
            style |= WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            win32gui.SetWindowLong(h, GWL_EXSTYLE, style)
            # v8：只刷新样式，不带 Z 序变更（0=HWND_TOP 会把窗口提到最前）
            win32gui.SetWindowPos(h, 0, 0, 0, 0, 0,
                                  SWP_FLAGS | SWP_NOZORDER | SWP_FRAMECHANGED)
            # v5：关闭 Win11 自动窗口圆角，保持直角长方形（修掉顶部左右顶角缺口）
            try:
                import ctypes
                _v = ctypes.c_int(1)      # DWMWCP_DONOTROUND
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    h, 33, ctypes.byref(_v), ctypes.sizeof(_v))  # DWMWA_WINDOW_CORNER_PREFERENCE
            except Exception:
                pass
            self._apply_zorder()
            self._ensure_text_layer()
            self._apply_text_layer_style()
            self._schedule_text_sync()
            log("window style applied: mode=%s exstyle=%s" % (mode, hex(style)))
        except Exception as ex:
            log("apply_window_style error: " + repr(ex))

    # ------------------------------------------------------------ v6 双层文字层
    TEXT_KEY = "#010203"          # 兼容保留（不再用于抠洞）

    def _ensure_text_layer(self):
        """v7：创建 layered 文字层窗口（不再用 -transparentcolor）。"""
        if getattr(self, "_txt", None) is not None:
            try:
                if self._txt.winfo_exists():
                    return True
            except Exception:
                pass
        try:
            tk = self.tk
            txt = tk.Toplevel(self.root)
            txt.overrideredirect(True)
            txt.configure(bg="#000000")
            txt.geometry("1x1+0+0")
            self._txt = txt
            self._txt_restore = []
            self._txt_img = None
            self._ulw_res = None
            # v9d：新建的是新 HWND，旧样式 / Z 序缓存一律作废
            self._txt_styled = None
            self._z_key = None
            self._sync_text_geometry()
            return True
        except Exception as ex:
            log("text layer init error: " + repr(ex))
            self._txt = None
            return False

    def _ulw_paint(self, img, x, y):
        """把 RGBA 图 premultiply 成 BGRA，送进 UpdateLayeredWindow。"""
        W, H = img.size
        a_ch = img.getchannel("A")
        rr, gg, bb = [_PILChops.multiply(img.getchannel(c), a_ch) for c in "RGB"]
        bgra = _PILImage.merge("RGBA", (bb, gg, rr, a_ch)).tobytes()
        hwnd = int(self._txt.frame(), 16)
        # v9d：ULW 硬性要求 WS_EX_LAYERED。Tk 重建 HWND 后样式可能丢失，
        # 在调用点就地补齐，保证任何路径下 UpdateLayeredWindow 都不会失败。
        try:
            import win32gui
            _st = win32gui.GetWindowLong(hwnd, GWL_EXSTYLE)
            if not (_st & WS_EX_LAYERED):
                win32gui.SetWindowLong(hwnd, GWL_EXSTYLE,
                                       _st | WS_EX_LAYERED)
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                      SWP_NOSIZE | SWP_NOMOVE |
                                      SWP_NOACTIVATE | SWP_NOZORDER |
                                      SWP_FRAMECHANGED)
        except Exception:
            pass
        res = getattr(self, "_ulw_res", None)
        if res is None or res["w"] != W or res["h"] != H:
            if res:
                try:
                    _ULW_G.DeleteObject(res["bmp"])
                    _ULW_G.DeleteDC(res["mem"])
                    _ULW_U.ReleaseDC(0, res["screen"])
                except Exception:
                    pass
            screen = _ULW_U.GetDC(0)
            mem = _ULW_G.CreateCompatibleDC(screen)
            bmi = _ULW_BMI()
            bmi.bmiHeader.biSize = _ct.sizeof(_ULW_BMIH)
            bmi.bmiHeader.biWidth = W
            bmi.bmiHeader.biHeight = -H
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0
            bits = _ct.c_void_p()
            bmp = _ULW_G.CreateDIBSection(mem, _ct.byref(bmi), 0,
                                          _ct.byref(bits), None, 0)
            _ULW_G.SelectObject(mem, bmp)
            res = dict(screen=screen, mem=mem, bmp=bmp, bits=bits,
                       w=W, h=H, n=W * H * 4)
            self._ulw_res = res
        _ct.memmove(res["bits"], bgra, min(res["n"], len(bgra)))
        bf = _ULW_BLEND(0, 0, 255, AC_SRC_ALPHA)
        pd = _ULW_POINT(int(x), int(y))
        sz = _ULW_SIZE(W, H)
        ps = _ULW_POINT(0, 0)
        ok = _ULW_U.UpdateLayeredWindow(
            hwnd, res["screen"], _ct.byref(pd), _ct.byref(sz),
            res["mem"], _ct.byref(ps), 0, _ct.byref(bf), ULW_ALPHA)
        self._txt_img = img
        return bool(ok)

    def _sync_text_geometry(self):
        """v9：拖动/拉伸时只把缓存画面重贴到新位置，绝不重绘内容。

        UpdateLayeredWindow 的 pptDst 同时负责定位，因此这里不额外调用
        txt.geometry()（双重移动会造成一闪一闪）；内容重绘只在松手后做一次。
        """
        txt = getattr(self, "_txt", None)
        if txt is None:
            return
        try:
            x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
            img = getattr(self, "_txt_img", None)
            if img is not None and getattr(self, "_ulw_res", None) is not None:
                self._ulw_paint(img, x, y)
            else:
                W = max(1, self.root.winfo_width())
                H = max(1, self.root.winfo_height())
                txt.geometry("%dx%d+%d+%d" % (W, H, x, y))
        except Exception:
            pass

    def _apply_text_layer_style(self):
        """v9d：校验式设置画面层扩展样式，绝不改动 Z 序。

        不能只信一次性缓存：Tk 的 overrideredirect / deiconify 会重建原生
        HWND，旧 HWND 上设过的样式会丢。因此每次都读当前 HWND 的真实
        exstyle，缺位才补设（只在该补时写），并用 SWP_FRAMECHANGED 让系统
        立即应用；缓存只记录「上次校验过的 HWND + 样式值」，HWND 一变就重来。
        """
        txt = getattr(self, "_txt", None)
        if txt is None:
            return
        try:
            import win32gui
            ht = int(txt.frame(), 16)
            need = (WS_EX_LAYERED | WS_EX_TRANSPARENT |
                    WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
            st = win32gui.GetWindowLong(ht, GWL_EXSTYLE)
            if getattr(self, "_txt_styled", None) == (ht, st) and \
                    (st & need) == need:
                return
            if (st & need) != need:
                win32gui.SetWindowLong(ht, GWL_EXSTYLE, st | need)
                # 只刷新框架：不动 Z 序、不动位置尺寸、不激活
                win32gui.SetWindowPos(ht, 0, 0, 0, 0, 0,
                                      SWP_NOSIZE | SWP_NOMOVE |
                                      SWP_NOACTIVATE | SWP_NOZORDER |
                                      SWP_FRAMECHANGED)
                st = win32gui.GetWindowLong(ht, GWL_EXSTYLE)
            if (st & need) == need:
                try:
                    v = _ct.c_int(1)
                    _ct.windll.dwmapi.DwmSetWindowAttribute(
                        ht, 33, _ct.byref(v), _ct.sizeof(v))
                except Exception:
                    pass
                self._txt_styled = (ht, st)
        except Exception as ex:
            log("text layer style error: " + repr(ex))

    def _parse_font(self, spec):
        """Tk 字体规格 -> (family, size_pt, bold)。"""
        fam, size, bold = "黑体", 12, False
        try:
            if hasattr(spec, "actual"):
                d = spec.actual()
                fam = str(d.get("family") or fam)
                size = abs(int(d.get("size") or 12))
                bold = "bold" in str(d.get("weight") or "").lower()
            elif isinstance(spec, (tuple, list)):
                fam = str(spec[0])
                size = abs(int(spec[1]))
                bold = any("bold" in str(z).lower() for z in spec[2:])
            else:
                info = self.root.tk.call("font", "actual", spec)
                d = dict(zip(info[0::2], info[1::2]))
                fam = str(d.get("-family") or fam)
                size = abs(int(d.get("-size") or 12))
                bold = "bold" in str(d.get("-weight") or "").lower()
        except Exception:
            pass
        return fam, max(6, min(96, size)), bold

    def _color_rgb(self, c):
        try:
            c = str(c)
            if c.startswith("#") and len(c) >= 7:
                return _hex2rgb(c)
            v = self.root.winfo_rgb(c)
            return tuple(min(255, q >> 8) for q in v[:3])
        except Exception:
            return (255, 255, 255)

    def _restore_text_colors(self):
        """v9：底层文字不再修改颜色，保留空操作以免旧调用报错。"""
        return

    def _hide_text_layer(self):
        """v9：单层画面，无「底层文字」可隐藏；保留兼容入口。"""
        return

    def _schedule_text_sync(self):
        try:
            if getattr(self, "_sync_job", None):
                self.root.after_cancel(self._sync_job)
        except Exception:
            pass
        try:
            self._sync_job = self.root.after(140, self._sync_text_layer)
        except Exception:
            pass

    ANCHOR_MAP = {
        "center": "center", "n": "n", "s": "s", "w": "w", "e": "e",
        "nw": "nw", "ne": "ne", "sw": "sw", "se": "se",
    }

    def _sync_text_layer(self):
        """v9：单层画面 —— 一次把底色 / 色块 / 全部文字画进一张 RGBA 图，ULW 贴出。

        主窗口只是不可见事件骨架，可见像素全部来自这一层，因此：
          · 物理上只有一层：没有第二层文字、重影、黑字、农历消失
          · 所有文字统一 C["bright"]、统一 alpha_text，且最后绘制 = 最顶层
          · 三路不透明度写进像素：底色 alpha / 日程条类 alpha_bar / 文字 alpha_text
          · 底色透明 = 底色像素 alpha 置 0（不再抠色），文字与日程条照常显示
        """
        try:
            if not getattr(self, "panel", None):
                return
            if getattr(self, "_txt_fallback", False):
                return
            if not self._ensure_text_layer():
                self._txt_fallback = True
                return
            txt = self._txt
            # v10：只有画面层确实未映射时才 deiconify。Tk 的 deiconify 会把
            # 沉底窗口重新 map 到上层，刷新链路每 60 秒走一次就「自动置顶」。
            try:
                import win32gui as _wg
                _mapped = bool(_wg.IsWindowVisible(int(txt.frame(), 16)))
            except Exception:
                _mapped = True
            if not _mapped:
                txt.deiconify()
                self._z_key = None
            self._sync_text_geometry()
            self._apply_text_layer_style()
            self._apply_zorder()          # v9d：画面层建立后归位一次 Z 序（自带缓存）
            self.root.update_idletasks()
            W = max(1, self.root.winfo_width())
            H = max(1, self.root.winfo_height())
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            img = _PILImage.new("RGBA", (W, H), (0, 0, 0, 0))
            dr = _PILDraw.Draw(img)
            C = self.C
            try:
                k = float(self.root.winfo_fpixels("1i")) / 72.0
            except Exception:
                k = 96.0 / 72.0

            def _a(key, dflt):
                try:
                    return max(0.0, min(1.0, float(self.cfg.get(key, dflt))))
                except Exception:
                    return dflt

            a_bg = _a("alpha", 0.80)
            a_bar = _a("alpha_bar", 0.80)
            a_txt = _a("alpha_text", 1.00)      # 默认 100%，用户一般不调，取值逻辑不动
            if self._ghost_on():
                a_bg = 0.0
            AB = int(round(255 * a_bg))
            AT = int(round(255 * a_bar))
            AX = int(round(255 * a_txt))

            # 收集整棵控件树（父在前、子在后，子级色块自然覆盖父级）
            items = []

            def walk(w):
                try:
                    kids = w.winfo_children()
                except Exception:
                    return
                for kk in kids:
                    try:
                        if kk.winfo_class() == "Toplevel":
                            continue
                    except Exception:
                        pass
                    items.append(kk)
                    walk(kk)

            walk(self.panel)

            def _up(c):
                try:
                    return str(c).upper()
                except Exception:
                    return ""

            bgish, barish = set(), set()
            for key in ("bg", "cell", "cell_dim", "border", "line", "today", "shadow"):
                bgish.add(_up(C.get(key, "")))
            for key in ("bar", "accent"):
                barish.add(_up(C.get(key, "")))

            # 1) 窗口底色整块（alpha=0 时完全透出桌面）
            if AB > 0:
                dr.rectangle([0, 0, W - 1, H - 1], fill=_rgba(C["bg"], AB))

            # 2) 所有色块：日程条/按钮/表头用 alpha_bar，其余用 alpha
            for w in items:
                try:
                    if getattr(w, "_dc_grip", False):
                        continue
                    bg = _up(w.cget("bg"))
                    if not bg.startswith("#") or len(bg) < 7:
                        continue
                    if bg == _up(C["bg"]):
                        continue
                    ww, hh = w.winfo_width(), w.winfo_height()
                    if ww < 1 or hh < 1:
                        continue
                    x = w.winfo_rootx() - rx
                    y = w.winfo_rooty() - ry
                    a = AT if bg in barish else AB
                    if a <= 0:
                        continue
                    dr.rectangle([x, y, x + ww - 1, y + hh - 1],
                                 fill=_rgba(bg, a))
                except Exception:
                    continue

            # 3) 全部文字：统一颜色、统一不透明度、最后画（永远在最顶层）
            fill = _rgba(C["bright"], AX)
            if AX > 0:
                for w in items:
                    try:
                        if getattr(w, "_dc_grip", False):
                            continue
                        if w.winfo_class() not in ("Label", "Button",
                                                   "Checkbutton", "Radiobutton"):
                            continue
                        t = w.cget("text")
                        if not t:
                            continue
                        ww, hh = w.winfo_width(), w.winfo_height()
                        if ww < 1 or hh < 1:
                            continue
                        x = w.winfo_rootx() - rx
                        y = w.winfo_rooty() - ry
                        fnt = w.cget("font")
                        try:
                            px = int(w.cget("padx") or 0)
                        except Exception:
                            px = 0
                        try:
                            py = int(w.cget("pady") or 0)
                        except Exception:
                            py = 0
                        ca = self.ANCHOR_MAP.get(
                            str(w.cget("anchor") or "center"), "center")
                        ax = {"w": x + px, "e": x + ww - px,
                              "nw": x + px, "sw": x + px,
                              "ne": x + ww - px, "se": x + ww - px}.get(ca, x + ww / 2)
                        ay = {"n": y + py, "s": y + hh - py,
                              "nw": y + py, "ne": y + py,
                              "sw": y + hh - py, "se": y + hh - py}.get(ca, y + hh / 2)
                        if ca in ("n", "s", "center"):
                            ax = x + ww / 2
                        if ca in ("w", "e", "center"):
                            ay = y + hh / 2
                        try:
                            jt = str(w.cget("justify") or "left")
                        except Exception:
                            jt = "left"
                        if jt not in ("left", "center", "right"):
                            jt = "left"
                        fam, size_pt, bold = self._parse_font(fnt)
                        pf = _pil_font(fam, max(8, int(round(size_pt * k))))
                        try:
                            bx = dr.multiline_textbbox((0, 0), t, font=pf,
                                                       spacing=2, align=jt)
                        except Exception:
                            bx = dr.textbbox((0, 0), t, font=pf)
                        x0, y0, x1, y1 = bx
                        tw, th = x1 - x0, y1 - y0
                        if ca in ("w", "nw", "sw"):
                            left = ax
                        elif ca in ("e", "ne", "se"):
                            left = ax - tw
                        else:
                            left = ax - tw / 2
                        if ca in ("n", "nw", "ne"):
                            top = ay
                        elif ca in ("s", "sw", "se"):
                            top = ay - th
                        else:
                            top = ay - th / 2
                        dx, dy = left - x0, top - y0
                        kw = dict(font=pf, fill=fill, spacing=2, align=jt)
                        try:
                            dr.multiline_text((dx, dy), t, **kw)
                        except TypeError:
                            kw.pop("spacing", None)
                            kw.pop("align", None)
                            dr.text((dx, dy), t, **kw)
                    except Exception:
                        continue

            if not self._ulw_paint(img, rx, ry):
                raise RuntimeError("UpdateLayeredWindow failed")
        except Exception as ex:
            log("scene paint error: " + repr(ex))

    def _desktop_anchor(self):
        """v11：找到承载桌面壁纸的 Progman/WorkerW 句柄，作为 Z 序插入锚点。

        Win+D「显示桌面」会把桌面层提到最前；若窗口只沉到 HWND_BOTTOM，
        就会被桌面层完全盖住（v10 只查窗口状态没查真屏像素，漏判了这点）。
        把窗口插到桌面层「之上」、其它应用窗口「之下」，就既仍是仅桌面、
        又不会被 Win+D 收走。只改 Z 序位置，不 SetParent，鼠标照常收得到。
        """
        try:
            import win32gui
            found = [0]
            def _cb(hw, _):
                try:
                    if win32gui.FindWindowEx(hw, 0, "SHELLDLL_DefView", None):
                        found[0] = hw
                except Exception:
                    pass
                return True
            win32gui.EnumWindows(_cb, None)
            if found[0]:
                return found[0]
            return win32gui.FindWindow("Progman", None) or 0
        except Exception:
            return 0

    def _desk_showing(self):
        """v11g：Win+D「显示桌面」状态 = 前台窗口是桌面（Progman/WorkerW）。

        实测：Win+D 后 GetForegroundWindow() 恒为 Progman 'Program Manager'，
        恢复正常后是应用窗口。Win+D 会把 Progman 强制提到 Z 序最顶，普通
        顶层窗口用 HWND_TOP 或插到 Progman 之上都会被压住（真屏只剩壁纸），
        只有 TOPMOST 能压过它。前台信号与程序自身 Z 序/提层无关，也不受
        DWM helper 伪窗口干扰，避免「一提层判定就翻转 → 反复横跳」。
        Win+D 时应用窗口都已最小化，临时提层不会盖住任何应用窗口；
        再按一次 Win+D 它们重新出现，退出 TOPMOST 回到仅桌面。
        """
        try:
            import win32gui
            fg = win32gui.GetForegroundWindow()
            if not fg:
                return True
            return win32gui.GetClassName(fg) in ("Progman", "WorkerW")
        except Exception:
            return False

    def _apply_zorder(self, force=False):
        """v11e：唯一管 Z 序的地方 —— 仅桌面；Win+D 显示桌面期间临时提层。

        正常状态插到桌面壁纸层之上、其它窗口之下（绝不置顶）；系统强制
        显示桌面时（Progman 被提到最顶）只有 TOPMOST 能压过它，此时临时
        提层并由 300ms 巡检持续维持，桌面状态结束立刻回到桌面层。

        画面层紧跟主窗口之上。缓存只避免重复调用；force=True 时无条件重设
        （300ms 巡检用，纠正刷新 / Win+D 等路径把窗口抬到上层的副作用）。
        """
        try:
            import win32gui
            h = self._hwnd()
            if not h:
                return
            txt = getattr(self, "_txt", None)
            ht = 0
            if txt is not None:
                try:
                    if txt.winfo_exists():
                        ht = int(txt.frame(), 16)
                except Exception:
                    ht = 0
            desk = self._desk_showing()
            anchor = (HWND_TOPMOST if desk else
                      self._desktop_anchor() or HWND_BOTTOM)
            key = (h, ht, anchor, desk, bool(self.cfg.get("click_through", False)))
            if not force and getattr(self, "_z_key", None) == key:
                return
            if ht:
                win32gui.SetWindowPos(ht, anchor, 0, 0, 0, 0, SWP_FLAGS)
                win32gui.SetWindowPos(h, ht, 0, 0, 0, 0, SWP_FLAGS)
            else:
                win32gui.SetWindowPos(h, anchor, 0, 0, 0, 0, SWP_FLAGS)
            self._z_key = key
            self._apply_text_layer_style()
        except Exception as ex:
            log("zorder error: " + repr(ex))

    def _pulse(self):
        """v11：300ms 巡检 —— Win+D / 最小化后恢复桌面窗格，恒定仅桌面、绝不置顶。

        主窗口与画面层是两个独立 HWND，任一被系统收走都要恢复（v10 只看主窗口，
        画面层被收走就一直不回来）。恢复用 SW_RESTORE 真正撤销最小化，
        随后立刻重贴画面并用桌面锚点归位 Z 序。不改窗口归属、不挂 WorkerW。
        """
        try:
            # v11：以运行态为准，不读可能被写脏的 cfg["show_pane"]
            if not getattr(self, "_user_hidden", False):
                import win32gui
                txt = getattr(self, "_txt", None)
                hs = [self._hwnd()]
                if txt is not None:
                    try:
                        if txt.winfo_exists():
                            hs.append(int(txt.frame(), 16))
                    except Exception:
                        pass
                restored = False
                for hh in hs:
                    if hh and win32gui.IsWindow(hh):
                        if (not win32gui.IsWindowVisible(hh)) or win32gui.IsIconic(hh):
                            win32gui.ShowWindow(hh, SW_RESTORE)
                            restored = True
                if restored:
                    try:
                        if txt is not None:
                            txt.deiconify()
                    except Exception:
                        pass
                    self._z_key = None
                    self._sync_text_geometry()
                    self._apply_zorder(force=True)
            self._pulse_n = getattr(self, "_pulse_n", 0) + 1
            if self._pulse_n % 3 == 0:
                self._apply_zorder(force=True)
        except Exception:
            pass
        try:
            self.root.after(300, self._pulse)
        except Exception:
            pass

    # ---- 外观设置（即时生效）
    def set_mode(self, mode):
        """v10：只保留「仅桌面」一种模式；任何调用都归一到 desktop。"""
        self.set_flag("mode", "desktop")

    def set_theme_preset(self, name):
        """一键套用某套色卡到 4 个角色（仍可再单独改任一角色）。"""
        if name not in THEMES:
            return
        c = THEMES[name]
        self.cfg["theme"] = name
        # v10：一键套用色卡只改窗口底色 + 日程条，文字恒为白色
        self.cfg["colors"] = {"bg": c[0], "bar": c[1], "text": "#FFFFFF"}
        save_config(self.cfg)
        self.C = palette(self.cfg)
        self.build_window()
        self.apply_window_style()
        self.render()
        log("theme preset -> " + name)

    def set_role_color(self, role, hexcolor):
        if role not in dict(ROLES):
            return
        c = dict(self.cfg.get("colors") or {})
        c[role] = _valid_hex(hexcolor, DEFAULT_COLORS[role])
        self.cfg["colors"] = c
        save_config(self.cfg)
        self.C = palette(self.cfg)
        self.build_window()
        self.apply_window_style()
        self.render()
        log("role %s -> %s" % (role, c[role]))

    def reset_colors(self):
        self.cfg["colors"] = dict(DEFAULT_COLORS)
        save_config(self.cfg)
        self.C = palette(self.cfg)
        self.build_window()
        self.apply_window_style()
        self.render()

    def set_density(self, d, save=True):
        """v10：内容密度只由设置页滑块调；只影响视图行高，不改窗口尺寸。"""
        try:
            v = max(0.60, min(1.80, float(d)))
        except Exception:
            return
        if abs(v - self.density) < 0.005:
            return
        self.density = v
        self.cfg["density"] = round(v, 2)
        if save:
            save_config(self.cfg)
        try:
            self.render()
        except Exception:
            pass
        log("density -> %.2f" % v)

    def set_scale(self, scale, save=True):
        try:
            s = max(0.70, min(2.00, float(scale)))
        except Exception:
            return
        if abs(s - self.scale) < 0.001:
            return
        self.scale = s
        # 等比缩放：保持当前宽高比
        ratio = s/max(0.01, float(self.cfg.get("scale", 1.00)) or 1.00)
        base_w, base_h = 560, 560
        if self.win_w and self.win_h:
            nw, nh = int(self.win_w * ratio), int(self.win_h * ratio)
        else:
            nw, nh = int(base_w * s), int(base_h * s)
        self.cfg["win_w"], self.cfg["win_h"] = max(320, nw), max(240, nh)
        self.build_window()
        self.apply_window_style()
        self.render()
        if save:
            self.cfg["scale"] = round(s, 2)
            save_config(self.cfg)

    def set_alpha(self, value):
        self.set_opacity("bg", value)

    def set_opacity(self, role, value):
        """v8：窗口底色/日程条/文字 三类不透明度，范围 0~100%（可到 0）。
        文字滑块完全独立，不跟底色/日程条联动；底色与日程条联动时双向同步。"""
        try:
            a = max(0.00, min(1.00, float(value)))
        except Exception:
            return
        key = {"bg": "alpha", "bar": "alpha_bar", "text": "alpha_text"}.get(role)
        if not key:
            return
        self.cfg[key] = round(a, 2)
        if bool(self.cfg.get("alpha_link", True)) and role in ("bg", "bar"):
            other = "alpha_bar" if role == "bg" else "alpha"
            self.cfg[other] = round(a, 2)
        self.C = palette(self.cfg)
        self._apply_ghost()
        save_config(self.cfg)
        try:
            self.render()
        except Exception:
            pass
        self._schedule_text_sync()

    def set_alpha_link(self, on):
        # v10：状态写盘收敛到 set_flag（联动同步 alpha_bar 也在里面做）
        self.set_flag("alpha_link", bool(on))
        if bool(on):
            self.C = palette(self.cfg)
            self._apply_ghost()
            self.render()
            self._schedule_text_sync()

    def set_view(self, v):
        self._hide_tip()
        if v not in VIEW_NAME:
            return
        if v != self.view:
            # v8：记住上一个视图手动拉过的尺寸，再套新视图的默认比例
            sizes = self.cfg.setdefault("view_size", {})
            if self.win_w and self.win_h:
                sizes[self.view] = [int(self.win_w), int(self.win_h)]
            w, h = sizes.get(v) or VIEW_DEFAULT_SIZE.get(v, (840, 840))
            w = max(320, min(960, int(w)))
            h = max(240, min(1032, int(h)))
            self.win_w, self.win_h = w, h
            self.cfg["win_w"], self.cfg["win_h"] = w, h
            try:
                self.root.geometry("%dx%d+%d+%d" % (
                    w, h, self.root.winfo_x(), self.root.winfo_y()))
                self._sync_text_geometry()
            except Exception:
                pass
        self.view = v
        self.cfg["view"] = v
        save_config(self.cfg)
        if hasattr(self, "_view_btns"):
            for k, b in self._view_btns.items():
                b.config(bg=self.C["accent"] if k == v else self.C["bar"],
                         fg=self.C["btn_fg"] if k == v else self.C["bar_fg"])
        if self.lbl_title:
            self.lbl_title.config(text=DISPLAY + " · " + VIEW_NAME[v])
        self.render()
        log("view -> " + v)

    def minimize(self):
        """v10：最小化 = 关掉「显示窗格」持久开关，托盘可随时恢复。"""
        self.set_flag("show_pane", False)
        log("minimized to tray")

    def _workarea(self):
        """SPI_GETWORKAREA：精确取工作区（排除任务栏），用于真铺满最大化。"""
        try:
            import ctypes

            class _RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

            r = _RECT()
            ok = ctypes.windll.user32.SystemParametersInfoW(
                0x0030, 0, ctypes.byref(r), 0)
            if ok and r.right > r.left and r.bottom > r.top:
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def maximize(self):
        """双击标题栏 / 拖到屏幕上边缘：最大化到工作区；再点一次恢复原尺寸与窗口模式。"""
        if getattr(self, "_maximized", False):
            self._maximized = False
            prev = getattr(self, "_pre_max", None)
            if prev:
                w, h, mode = prev
                self.win_w, self.win_h = w, h
                self.cfg["win_w"], self.cfg["win_h"] = w, h
                self.cfg["mode"] = mode
            save_config(self.cfg)
            self.set_mode(self.cfg.get("mode", "desktop"))
            self.build_window()
            self.apply_window_style()
            self.render()
        else:
            self._maximized = True
            # v8：记住最大化前的尺寸与模式，还原时不丢用户设置
            self._pre_max = (int(self.win_w or 0), int(self.win_h or 0),
                             self.cfg.get("mode", "desktop"))
            self.set_mode("normal")
            x, y, w, h = self._workarea()
            self.win_w, self.win_h = w, h
            self.cfg["win_w"], self.cfg["win_h"] = w, h
            save_config(self.cfg)
            self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
            self.render()
        log("maximize toggle -> %s" % self._maximized)

    _maximized = False

    # ---- 到点系统通知
    def _notify_tick(self):
        try:
            if self.cfg.get("notify", True) and self.tray is not None:
                now = datetime.datetime.now()
                for e in self.events:
                    mins = _alarm_list(e.get("alarms", None))
                    if not mins and e.get("alarm") is not None:
                        mins = _alarm_list(e.get("alarm"))   # 兼容旧缓存
                    if not mins or e.get("allday"):
                        continue
                    for m in mins:
                        try:
                            st = datetime.datetime.fromisoformat(e["start"])
                            fire = st - datetime.timedelta(minutes=m)
                        except Exception:
                            continue
                        delta = (now - fire).total_seconds()
                        key = (e.get("uid") or "") + "|" + e.get("start", "") + "|" + str(m)
                        if 0 <= delta <= 90 and key not in self._notified:
                            self._notified.add(key)
                            try:
                                msg = "%s %s\n%s" % (e.get("date", ""), e.get("time", ""),
                                                      e.get("title", ""))
                                if e.get("location"):
                                    msg += "\n位置 " + e["location"]
                                self.tray.notify(msg, DISPLAY + " · 日程提醒")
                                log("notify: %s -%dmin" % (e.get("title", ""), m))
                            except Exception as ex:
                                log("notify error: " + repr(ex))
        except Exception:
            pass
        try:
            self.root.after(30000, self._notify_tick)
        except Exception:
            pass

    # ---- 视图导航
    def shift_view(self, delta):
        if self.view == "month" or self.view == "list":
            y, m = self.view_year, self.view_month + delta
            while m > 12:
                m -= 12
                y += 1
            while m < 1:
                m += 12
                y -= 1
            self.view_year, self.view_month = y, m
        elif self.view == "week":
            self.anchor += datetime.timedelta(days=7 * delta)
        elif self.view == "day":
            self.anchor += datetime.timedelta(days=delta)
        elif self.view == "year":
            self.view_year += delta
        self.render()

    def go_today(self):
        t = datetime.date.today()
        self.view_year, self.view_month = t.year, t.month
        self.anchor = t
        self.render()

    # ---- 状态栏自适应：窄窗口分级省略 + 自动降字号
    def _state_text(self, wtag):
        """按窗口实际宽度裁剪状态栏文字，返回 (文字, 字体元组)。

        优先丢「云端可编辑」、再丢「更新时刻」，保底留「N条 · 未来N条」；
        骨架与画面层用同一段文字、同一字号，保证不越界、不重影。
        """
        _today_iso = datetime.date.today().isoformat()
        _future = sum(1 for e in self.events if e.get("date", "") >= _today_iso)
        src = str(self.state or "")
        tail = ["%d条" % len(self.events), "未来%d条" % _future]
        stamp = "更新" + str(self.stamp or "")
        wtag2 = str(wtag or "").strip(" ·")   # wtag 自带前导「 · 」，避免重复分隔符
        cands = [
            " · ".join([src, wtag2, stamp] + tail),
            " · ".join([src, stamp] + tail),
            " · ".join([src] + tail),
            " · ".join(tail),
        ]
        avail = max(80, int(self.win_w or 560) - 12 - 2 * self._f(10))
        base = self._f(9)
        try:
            k = float(self.root.winfo_fpixels("1i")) / 72.0
        except Exception:
            k = 96.0 / 72.0
        for shrink in (1.0, 0.86, 0.74):
            pt = max(6, int(round(base * shrink)))
            pf = _pil_font(self.FCN, max(8, int(round(pt * k))))
            for t in cands:
                try:
                    tw = pf.getlength(t)
                except Exception:
                    tw = len(t) * pt * 0.9
                if tw <= avail:
                    return t, (self.FCN, pt)
        return cands[-1], (self.FCN, max(6, int(round(base * 0.74))))

    # ---- 渲染总入口
    def render(self):
        tk, C = self.tk, self.C
        self._hide_tip()          # v11：刷新重建控件前先收起详情窗
        if getattr(self, "body", None) is None:
            return
        for w in self.body.winfo_children():
            w.destroy()
        self._cell_data = {}
        self.event_refs = []
        self._vscroll = None
        self._vhint = None
        wtag = " · 可新建/编辑"
        if _is_remote(self.cfg):
            wtag = {"yes": " · 云端可编辑", "no": " · 云端未开放写入"}.get(
                self.cfg.get("writable"), "")
        # v10：状态栏按窗口宽度自适应，9:16 等窄比例也能完整显示
        if self.lbl_state:
            _st, _sf = self._state_text(wtag)
            self.lbl_state.config(text=_st, font=_sf)
        # 标题
        if self.lbl_month:
            if self.view == "month" or self.view == "list":
                self.lbl_month.config(text="%d 年 %d 月" % (self.view_year, self.view_month))
            elif self.view == "year":
                self.lbl_month.config(text="%d 年" % self.view_year)
            elif self.view == "week":
                mon = self.anchor - datetime.timedelta(days=self.anchor.weekday())
                sun = mon + datetime.timedelta(days=6)
                self.lbl_month.config(text="%d/%d – %d/%d" % (mon.month, mon.day, sun.month, sun.day))
            else:
                self.lbl_month.config(text="%d 年 %d 月 %d 日" %
                                     (self.anchor.year, self.anchor.month, self.anchor.day))
        try:
            {"month": self._render_month, "week": self._render_week,
             "day": self._render_day, "year": self._render_year,
             "list": self._render_list}[self.view]()
        except Exception as ex:
            log("render %s error: %s" % (self.view, traceback.format_exc()))
            tk.Label(self.body, text="渲染出错：" + repr(ex), bg=C["bg"],
                     fg=C["bright"]).pack()
        self._schedule_text_sync()

    def _byday(self):
        byday = {}
        for e in self.events:
            byday.setdefault(e["date"], []).append(e)
        for k in byday:
            byday[k].sort(key=lambda x: x.get("sort", ""))
        return byday

    def _ev_label(self, e):
        tm = "" if e.get("allday") else (e.get("time", "") + " ")
        return tm + e.get("title", "")

    # ---- 悬浮详情（位置/备注/提醒）
    def _bind_hover(self, widget, e, cell_click=None):
        widget.bind("<Enter>", lambda ev, ee=e: self._show_tip(ev, ee))
        widget.bind("<Leave>", lambda ev: self._hide_tip())
        widget.bind("<Double-Button-1>", lambda ev, ee=e: self.open_editor(ee))
        if cell_click:
            widget.bind("<Button-1>", cell_click)

    def _show_tip(self, ev, e):
        tk, C = self.tk, self.C
        lines = [e.get("title", "")]
        lines.append("%s %s%s" % (e.get("date", ""), e.get("time", ""),
                                  "（全天）" if e.get("allday") else ""))
        if e.get("location"):
            lines.append("位置 " + e["location"])
        if e.get("description"):
            d = e["description"]
            lines.append("备注 " + (d[:120] + "…" if len(d) > 120 else d))
        _mins = _alarm_list(e.get("alarms", None))
        if not _mins and e.get("alarm") is not None:
            _mins = _alarm_list(e.get("alarm"))
        if _mins:
            lines.append("提醒 " + "、".join(
                ALARM_LABEL.get(m, "提前 %s 分" % m) for m in _mins))
        text = "\n".join(lines)
        self._hide_tip()
        try:
            w = tk.Toplevel(self.root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            f = tk.Frame(w, bg=C["bar"], highlightbackground=C["bar"],
                         highlightthickness=0)
            f.pack()
            tk.Label(f, text=text, bg=C["bar"], fg=C["bar_fg"], justify="left",
                     wraplength=self._f(260), font=(self.FCN, self._f(9))).pack(
                         padx=self._f(8), pady=self._f(6))
            x = ev.x_root + 14
            y = ev.y_root + 14
            w.geometry("+%d+%d" % (x, y))
            # v11：触发区域（控件矩形外扩 12px）+ 提示窗自身 Leave
            try:
                wd = ev.widget
                self._tip_rect = (wd.winfo_rootx() - 12, wd.winfo_rooty() - 12,
                                  wd.winfo_rootx() + wd.winfo_width() + 12,
                                  wd.winfo_rooty() + wd.winfo_height() + 12)
            except Exception:
                self._tip_rect = (ev.x_root - 20, ev.y_root - 20,
                                  ev.x_root + 20, ev.y_root + 20)
            w.bind("<Leave>", lambda _ev: self._hide_tip())
            self._tip_win = w
            self._tip_deadline = time.time() + 6.0
            # v11：首次坐标判定延后 200ms，避免 Enter 事件时序竞态把刚显示的详情窗立刻收起
            self._tip_job = self.root.after(200, self._tip_watch)
        except Exception:
            self._tip_win = None

    def _tip_watch(self):
        """v11：不依赖 Tk 的 Leave 事件 —— 200ms 按鼠标屏幕坐标判定 + 6 秒兜底。

        骨架是 2% alpha、画面层 WS_EX_TRANSPARENT，鼠标快速划出时 <Leave>
        可能丢失；render 重建控件也不派发 <Leave>。这里直接读鼠标位置，
        离开触发区域和提示窗区域就收起，绝不让详情窗残留。
        """
        self._tip_job = None
        w = getattr(self, "_tip_win", None)
        if w is None:
            return
        try:
            if time.time() >= getattr(self, "_tip_deadline", 0):
                self._hide_tip()
                return
            mx, my = self.root.winfo_pointerxy()
            r = getattr(self, "_tip_rect", None)
            inside = bool(r) and r[0] <= mx <= r[2] and r[1] <= my <= r[3]
            if not inside and w.winfo_exists():
                try:
                    tx, ty = w.winfo_rootx(), w.winfo_rooty()
                    inside = (tx <= mx <= tx + w.winfo_width() and
                              ty <= my <= ty + w.winfo_height())
                except Exception:
                    pass
            if not inside:
                self._hide_tip()
                return
            self._tip_job = self.root.after(200, self._tip_watch)
        except Exception:
            self._hide_tip()

    def _hide_tip(self):
        job = getattr(self, "_tip_job", None)
        if job:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        self._tip_job = None
        self._tip_rect = None
        self._tip_deadline = 0
        if getattr(self, "_tip_win", None) is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None

    # ------------------------------------------------------------ 月历格内滚动
    def _bind_cell_wheel(self, widget, key):
        widget.bind("<MouseWheel>", lambda ev, kk=key: self._cell_wheel(ev, kk))

    def _cell_wheel(self, ev, key):
        self._hide_tip()
        info = self._cell_data.get(key)
        if not info or len(info["events"]) < 2:
            return "break"
        step = -1 if getattr(ev, "delta", 0) > 0 else 1
        n = len(info["events"])
        new = max(0, min(n - 1, info["idx"] + step))
        if new != info["idx"]:
            info["idx"] = new
            self._draw_cell_events(key)
        return "break"

    def _draw_cell_events(self, key):
        """按当前 idx 重绘某格的日程条；可见条数由格子真实高度决定。"""
        info = self._cell_data.get(key)
        if not info:
            return
        tk, C = self.tk, self.C
        box = info["frame"]
        for w in box.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
        events = info["events"]
        if not events:
            return
        row_h = max(18, int(self._f(7) * 2.4))     # 一条日程条的实际行高
        try:
            box.update_idletasks()
            cell_h = box.winfo_height()
        except Exception:
            cell_h = 0
        if cell_h < 30:
            chrome = int((38 + 24 + 30 + 28 + 26) * self.scale)
            cell_h = max(120, self.win_h - chrome)/max(1, self._month_rows)
        day_row = int(22 * self.scale)
        usable = max(row_h * 2, cell_h - day_row - int(8 * self.scale))
        vis = max(2, int(usable/row_h))
        idx = info["idx"]
        approx = max(8, int((self.win_w/7 - 16)/max(6, self._f(7))/0.95))
        for e in events[idx:idx + vis]:
            label = self._ev_label(e)
            shown = label if len(label) <= approx else label[:approx - 1] + "…"
            bar = tk.Label(box, text=shown, bg=C["bar"], fg=C["event_fg"],
                           font=(self.FCN, max(6, self._f(7))),
                           anchor="w", padx=self._f(2), cursor="hand2",
                           height=1, pady=0)
            bar.pack(fill="x", padx=1, pady=(1, 0))
            self._bind_cell_wheel(bar, key)
            self._bind_hover(bar, e)
        # 底部一行极小的滚动指示（不占日程条，不折叠内容）
        if len(events) > vis:
            tk.Label(box, text="%d/%d 滚轮" % (idx + 1, len(events)),
                     bg=info["bg"], fg=C["dim"],
                     font=(self.FCN, max(5, self._f(6))),
                     anchor="e", height=1, pady=0).pack(fill="x", side="bottom")
        self._schedule_text_sync()

    # ------------------------------------------------------------ 月历
    def _render_month(self):
        tk, C = self.tk, self.C
        today = datetime.date.today()
        y, m = self.view_year, self.view_month
        first = datetime.date(y, m, 1)
        offset = first.weekday()
        if m == 12:
            ndays = (datetime.date(y + 1, 1, 1) - first).days
        else:
            ndays = (datetime.date(y, m + 1, 1) - first).days
        nrows = max(4, min(6, (offset + ndays + 6) // 7))   # 只显示本月，动态 4~6 行
        self._month_rows = nrows

        # 星期表头
        heads = tk.Frame(self.body, bg=C["bar"])
        heads.pack(fill="x")
        for i, wname in enumerate(WEEK):
            tk.Label(heads, text=wname, bg=C["bar"], fg=C["bar_fg"],
                     font=(self.FCN, self._f(8), "bold")).grid(row=0, column=i, sticky="nsew")
            heads.grid_columnconfigure(i, weight=1, uniform="h")

        grid = tk.Frame(self.body, bg=C["bg"])
        grid.pack(fill="both", expand=True)
        for i in range(7):
            grid.grid_columnconfigure(i, weight=1, uniform="col")
        for r in range(nrows):
            grid.grid_rowconfigure(r, weight=1, uniform="row")
        byday = self._byday()

        for idx in range(nrows * 7):
            daynum = idx - offset + 1
            r, c = divmod(idx, 7)
            if daynum < 1 or daynum > ndays:
                # 留白格：不显示任何日期、不显示下月
                blank = tk.Frame(grid, bg=C["cell_dim"],
                                 highlightbackground=C["line"], highlightthickness=0)
                blank.grid(row=r, column=c, sticky="nsew", padx=0, pady=0)
                blank.grid_propagate(False)
                continue
            d = datetime.date(y, m, daynum)
            is_today = (d == today)
            cell_bg = C["today"] if is_today else C["cell"]
            open_new = lambda _e, ds=d.isoformat(): self.open_editor(None, preset_date=ds)
            cell = tk.Frame(grid, bg=cell_bg,
                            highlightbackground=C["border"] if is_today else C["line"],
                            highlightthickness=0)
            cell.grid(row=r, column=c, sticky="nsew", padx=0, pady=0)
            cell.grid_propagate(False)
            cell.bind("<Button-1>", open_new)

            # 阳历数字 + 农历并排同一行
            head = tk.Frame(cell, bg=cell_bg)
            head.pack(fill="x", padx=self._f(3), pady=(self._f(2), 0))
            numfg = C["white"] if is_today else C["bright"]
            num = tk.Label(head, text=str(d.day), bg=cell_bg, fg=numfg,
                           font=self.F(self._f(10), bold=True, latin=True))
            num.pack(side="left")
            sub = day_sub(d)
            if sub:
                sl = tk.Label(head, text=sub, bg=cell_bg,
                              fg=C["white"] if is_today else C["dim"],
                              font=(self.FCN, max(6, self._f(7))))
                sl.pack(side="left", padx=self._f(3))
                sl.bind("<Button-1>", open_new)
            num.bind("<Button-1>", open_new)
            head.bind("<Button-1>", open_new)

            day_events = byday.get(d.isoformat(), [])
            # 格内日程区：纯 Frame + 索引滚动（不用 Canvas 内嵌窗口，
            # 半透明窗口下 create_window 绘制位置会错乱导致日程条被裁成半行）
            evbox = tk.Frame(cell, bg=cell_bg)
            evbox.pack(fill="both", expand=True, padx=self._f(2), pady=(1, self._f(2)))
            evbox.pack_propagate(False)
            key = d.isoformat()
            self._cell_data[key] = {"events": day_events, "frame": evbox,
                                    "idx": 0, "bg": cell_bg,
                                    "open_new": open_new}
            self._bind_cell_wheel(cell, key)
            self._bind_cell_wheel(evbox, key)
            self._draw_cell_events(key)
            # 布局稳定后按真实高度再排一次（可见条数随窗口拉伸变化）
            self.root.after_idle(lambda kk=key: self._draw_cell_events(kk))

    # ------------------------------------------------------------ 年历
    def _render_year(self):
        tk, C = self.tk, self.C
        today = datetime.date.today()
        byday = self._byday()
        outer = tk.Frame(self.body, bg=C["bg"])
        outer.pack(fill="both", expand=True)
        for r in range(3):
            outer.grid_rowconfigure(r, weight=1, uniform="yr")
        for c in range(4):
            outer.grid_columnconfigure(c, weight=1, uniform="yc")
        for i in range(12):
            m = i + 1
            r, c = divmod(i, 4)
            box = tk.Frame(outer, bg=C["cell"], highlightbackground=C["line"],
                           highlightthickness=0)
            box.grid(row=r, column=c, sticky="nsew", padx=2, pady=2)
            tk.Label(box, text="%d 月" % m, bg=C["bar"], fg=C["bar_fg"],
                     font=(self.FCN, self._f(8), "bold")).pack(fill="x")
            mg = tk.Frame(box, bg=C["cell"])
            mg.pack(fill="both", expand=True, padx=2, pady=2)
            for j in range(7):
                mg.grid_columnconfigure(j, weight=1, uniform="d")
            for rr in range(7):
                mg.grid_rowconfigure(rr, weight=1, uniform="dr")
            first = datetime.date(self.view_year, m, 1)
            off = first.weekday()
            if m == 12:
                nd = (datetime.date(self.view_year + 1, 1, 1) - first).days
            else:
                nd = (datetime.date(self.view_year, m + 1, 1) - first).days
            for j, w in enumerate(WEEK):
                tk.Label(mg, text=w[1], bg=C["cell"], fg=C["dim"],
                         font=(self.FCN, max(5, self._f(6)))).grid(row=0, column=j)
            for k in range(nd):
                d = datetime.date(self.view_year, m, k + 1)
                rr, cc = divmod(k + off, 7)
                has = d.isoformat() in byday
                ist = (d == today)
                bg = C["today"] if ist else (C["bar"] if has else C["cell"])
                fg = C["white"] if (ist or has) else C["dim"]
                lb = tk.Label(mg, text=str(k + 1), bg=bg, fg=fg,
                              font=(self.FCN, max(5, self._f(6)),
                                    "bold" if (ist or has) else "normal"))
                lb.grid(row=rr + 1, column=cc, sticky="nsew")
                lb.bind("<Button-1>",
                        lambda ev, dd=d: (setattr(self, "anchor", dd),
                                         setattr(self, "view", "day"),
                                         self.set_view("day")))

    # ------------------------------------------------------------ 视图滚轮（纯 Frame 索引滚动）
    # 只渲染可见行，滚轮改 idx 重绘；不用 Canvas.create_window，半透明窗口下不错位、
    # 也不会有内容溢出容器的问题（v5：日历/周历/列表共用这一套）。
    def _view_wheel(self, ev):
        self._hide_tip()
        # Ctrl+滚轮是全局等比缩放，交还给 root，视图不要吞掉
        if getattr(ev, "state", 0) & 0x0004:
            return
        s = getattr(self, "_vscroll", None)
        if not s or s["n"] <= s["vis"]:
            return "break"
        ticks = max(1, int(abs(getattr(ev, "delta", 0))/120))
        step = 3 * ticks                       # 一次滚 3 行
        d = -step if getattr(ev, "delta", 0) > 0 else step
        new = max(0, min(s["n"] - s["vis"], s["idx"] + d))
        if new != s["idx"]:
            s["idx"] = new
            s["draw"]()
        return "break"

    def _bind_wheel_tree(self, root):
        """递归绑定：鼠标停在任意 Label/日程条/格子上都能滚。"""
        try:
            root.bind("<MouseWheel>", self._view_wheel)
            for c in root.winfo_children():
                self._bind_wheel_tree(c)
        except Exception:
            pass

    def _view_visible(self, vp, row_h):
        """v6：按内容区真实高度算可见行数，撑满可用空间，滚到底不留白。"""
        try:
            vp.update_idletasks()
            h = vp.winfo_height()
        except Exception:
            h = 0
        if h < 40:
            try:
                h = self.body.winfo_height()
            except Exception:
                h = 0
        if h < 40:
            try:
                h = self.root.winfo_height() - int(120 * self.scale)
            except Exception:
                h = 0
        if h < 40:
            h = max(200, self.win_h - int(120 * self.scale))
        return max(2, int(h/max(12, row_h)))

    def _alive(self, w):
        """控件是否还在（视图切换后 after_idle 的旧回调会碰到已销毁的 widget）。"""
        try:
            return bool(w.winfo_exists())
        except Exception:
            return False

    def _view_hint(self, s):
        tk, C = self.tk, self.C
        if getattr(self, "_vhint", None) is not None:
            try:
                self._vhint.destroy()
            except Exception:
                pass
            self._vhint = None
        if s["n"] > s["vis"]:
            txt = "%d–%d/%d 行 · 滚轮上下查看" % (
                s["idx"] + 1, min(s["n"], s["idx"] + s["vis"]), s["n"])
        else:
            txt = "滚轮上下查看"
        self._vhint = tk.Label(self.body, text=txt, bg=C["bg"], fg=C["dim"],
                               anchor="e", font=self.F(max(7, self._f(9))))
        self._vhint.bind("<MouseWheel>", self._view_wheel)
        self._vhint.pack(fill="x")

    def _start_hour(self, d=None):
        """v8：当天有日程 → 从当天第一个日程的整点小时开始；没日程 → 0 点。"""
        d = d or datetime.date.today()
        ds = d.isoformat()
        hrs = []
        for e in self.events:
            if e.get("date") != ds or e.get("allday"):
                continue
            t = e.get("time", "")
            if len(t) >= 2 and t[:2].isdigit():
                hrs.append(int(t[:2]))
        return max(0, min(23, min(hrs))) if hrs else 0

    def _hour_hits(self, byday, ds, hr):
        out = []
        for e in byday.get(ds, []):
            if e.get("allday"):
                if hr == 0:
                    out.append(e)
            else:
                hh = e.get("time", "")[:2]
                if hh.isdigit() and int(hh) == hr:
                    out.append(e)
        return out

    # ------------------------------------------------------------ 周历（v5：0:00–23:00 全 24 小时）
    def _render_week(self):
        tk, C = self.tk, self.C
        today = datetime.date.today()
        mon = self.anchor - datetime.timedelta(days=self.anchor.weekday())
        days = [mon + datetime.timedelta(days=i) for i in range(7)]
        byday = self._byday()
        hours = list(range(0, 24))
        row_h = max(20, int(self._f(34) * self.density))
        TIME_W = max(36, self._f(46))

        head = tk.Frame(self.body, bg=C["bg"])
        head.pack(fill="x")
        head.grid_columnconfigure(0, minsize=TIME_W, weight=0)
        for i in range(1, 8):
            head.grid_columnconfigure(i, weight=1, uniform="wc")
        tk.Label(head, text="时", bg=C["bar"], fg=C["bar_fg"],
                 font=self.F(self._f(9))).grid(row=0, column=0, sticky="nsew")
        for i, d in enumerate(days):
            headbg = C["today"] if d == today else C["bar"]
            tk.Label(head, text="%s\n%d/%d" % (WEEK[i], d.month, d.day),
                     bg=headbg, fg=C["white"] if d == today else C["bar_fg"],
                     font=self.F(self._f(9), bold=True)).grid(
                         row=0, column=i + 1, sticky="nsew")

        vp = tk.Frame(self.body, bg=C["bg"])
        vp.pack(fill="both", expand=True)
        vp.pack_propagate(False)
        inner = tk.Frame(vp, bg=C["bg"])
        inner.pack(fill="both", expand=True)
        s = {"idx": self._start_hour(today), "n": len(hours), "vis": 8,
             "draw": None, "vp": vp, "row_h": row_h}
        self._vscroll = s

        def draw():
            if s is not self._vscroll or not self._alive(inner):
                return
            for w in inner.winfo_children():
                try:
                    w.destroy()
                except Exception:
                    pass
            s["vis"] = self._view_visible(vp, row_h)
            s["idx"] = max(0, min(max(0, s["n"] - s["vis"]), s["idx"]))
            for hr in hours[s["idx"]:s["idx"] + s["vis"]]:
                row = tk.Frame(inner, bg=C["bg"], height=row_h)
                row.pack(fill="x", expand=True)
                row.pack_propagate(False)
                row.grid_columnconfigure(0, minsize=TIME_W, weight=0)
                for i in range(1, 8):
                    row.grid_columnconfigure(i, weight=1, uniform="wc")
                tk.Label(row, text="%02d" % hr, bg=C["bg"], fg=C["dim"],
                         font=self.F(max(7, self._f(9)), latin=True),
                         anchor="n").grid(row=0, column=0, sticky="nsew")
                for i, d in enumerate(days):
                    cell = tk.Frame(row, bg=C["cell"] if d != today else C["today"])
                    cell.grid(row=0, column=i + 1, sticky="nsew", padx=1, pady=1)
                    for e in self._hour_hits(byday, d.isoformat(), hr)[:3]:
                        lb = tk.Label(cell, text=self._ev_label(e)[:max(12, int((self.win_w/8 - 10)/max(6, self._f(9)) * 1.8))], bg=C["bar"],
                                      fg=C["event_fg"], anchor="w",
                                      font=self.F(max(7, self._f(9))))
                        lb.pack(fill="x", padx=1)
                        self._bind_hover(lb, e)
            self._bind_wheel_tree(vp)
            self._view_hint(s)
            self._schedule_text_sync()

        s["draw"] = draw
        draw()
        self.root.after_idle(lambda: (draw() if s is self._vscroll and self._alive(vp) else None))

    # ------------------------------------------------------------ 日历（单日 24 小时时间轴）
    def _render_day(self):
        tk, C = self.tk, self.C
        d = self.anchor
        byday = self._byday()
        head = tk.Frame(self.body, bg=C["bar"])
        head.pack(fill="x")
        tk.Label(head, text="%d 年 %d 月 %d 日 · %s" %
                 (d.year, d.month, d.day, WEEK[d.weekday()]),
                 bg=C["bar"], fg=C["bar_fg"],
                 font=self.F(self._f(10), bold=True)).pack(
                     padx=self._f(8), pady=self._f(3))
        vp = tk.Frame(self.body, bg=C["bg"])
        vp.pack(fill="both", expand=True)
        vp.pack_propagate(False)
        inner = tk.Frame(vp, bg=C["bg"])
        inner.pack(fill="both", expand=True)
        row_h = max(20, int(self._f(34) * self.density))
        hours = list(range(0, 24))
        s = {"idx": self._start_hour(d), "n": 24, "vis": 8,
             "draw": None, "vp": vp, "row_h": row_h}
        self._vscroll = s

        def draw():
            if s is not self._vscroll or not self._alive(inner):
                return
            for w in inner.winfo_children():
                try:
                    w.destroy()
                except Exception:
                    pass
            s["vis"] = self._view_visible(vp, row_h)
            s["idx"] = max(0, min(max(0, s["n"] - s["vis"]), s["idx"]))
            for hr in hours[s["idx"]:s["idx"] + s["vis"]]:
                row = tk.Frame(inner, bg=C["bg"], height=row_h)
                row.pack(fill="x", expand=True)
                row.pack_propagate(False)
                tk.Label(row, text="%02d:00" % hr, bg=C["bg"], fg=C["dim"],
                         width=6, anchor="nw",
                         font=self.F(max(7, self._f(9)), latin=True)).pack(
                             side="left", padx=self._f(4))
                zone = tk.Frame(row, bg=C["cell"])
                zone.pack(side="left", fill="x", expand=True, pady=1)
                for e in self._hour_hits(byday, d.isoformat(), hr):
                    lb = tk.Label(zone, text=self._ev_label(e), bg=C["bar"],
                                  fg=C["event_fg"], anchor="w",
                                  font=self.F(max(7, self._f(9))))
                    lb.pack(fill="x", padx=2, pady=1)
                    self._bind_hover(lb, e)
            self._bind_wheel_tree(vp)
            self._view_hint(s)
            self._schedule_text_sync()

        s["draw"] = draw
        draw()
        self.root.after_idle(lambda: (draw() if s is self._vscroll and self._alive(vp) else None))

    # ------------------------------------------------------------ 列表历（v8：只显示今天及未来）
    def _render_list(self):
        tk, C = self.tk, self.C
        today = datetime.date.today()
        head = tk.Frame(self.body, bg=C["bar"])
        head.pack(fill="x")
        tk.Label(head, text="未来日程 · 今天起",
                 bg=C["bar"], fg=C["bar_fg"],
                 font=self.F(self._f(10), bold=True)).pack(
                     anchor="w", padx=self._f(8), pady=self._f(3))
        byday = {}
        for e in self.events:
            if e.get("date", "") >= today.isoformat():
                byday.setdefault(e["date"], []).append(e)
        for k in byday:
            byday[k].sort(key=lambda x: x.get("sort", ""))
        rows = []
        for ds in sorted(byday):
            try:
                d = datetime.date.fromisoformat(ds)
            except Exception:
                continue
            rows.append(("g", "%d/%d %s%s" % (d.month, d.day, WEEK[d.weekday()],
                                              "  今天" if d == today else "")))
            for e in byday[ds]:
                rows.append(("e", e))
        if not rows:
            tk.Label(self.body, text="暂无未来日程", bg=C["bg"], fg=C["dim"],
                     font=self.F(self._f(10))).pack(pady=self._f(30))
            self._vscroll = None
            return
        vp = tk.Frame(self.body, bg=C["bg"])
        vp.pack(fill="both", expand=True)
        vp.pack_propagate(False)
        inner = tk.Frame(vp, bg=C["bg"])
        inner.pack(fill="both", expand=True)
        row_h = max(24, int(self._f(46) * self.density))
        s = {"idx": 0, "n": len(rows), "vis": 8, "draw": None, "vp": vp, "row_h": row_h}
        self._vscroll = s

        def draw():
            if s is not self._vscroll or not self._alive(inner):
                return
            for w in inner.winfo_children():
                try:
                    w.destroy()
                except Exception:
                    pass
            s["vis"] = self._view_visible(vp, row_h)
            s["idx"] = max(0, min(max(0, s["n"] - s["vis"]), s["idx"]))
            for kind, val in rows[s["idx"]:s["idx"] + s["vis"]]:
                line = tk.Frame(inner, bg=C["bg"], height=row_h)
                line.pack(fill="x", expand=True)
                line.pack_propagate(False)
                if kind == "g":
                    tk.Label(line, text=val, bg=C["bar"], fg=C["bar_fg"],
                             font=self.F(self._f(9), bold=True), anchor="w").pack(
                                 fill="x", padx=self._f(4), pady=self._f(2))
                    continue
                e = val
                tk.Label(line, text=e.get("time", ""), bg=C["cell"], fg=C["time"],
                         width=6, anchor="w",
                         font=self.F(self._f(8), latin=True)).pack(
                             side="left", padx=self._f(4))
                right = tk.Frame(line, bg=C["cell"])
                right.pack(side="left", fill="x", expand=True)
                lb = tk.Label(right, text=e.get("title", ""), bg=C["cell"],
                              fg=C["bright"], anchor="w",
                              font=self.F(self._f(9)))
                lb.pack(fill="x")
                self._bind_hover(lb, e)
                extra = []
                if e.get("location"):
                    extra.append("位置 " + e["location"])
                if e.get("description"):
                    extra.append("备注 " + e["description"][:40])
                if extra:
                    tk.Label(right, text="  ".join(extra), bg=C["cell"], fg=C["dim"],
                             anchor="w", font=self.F(max(6, self._f(7))),
                             wraplength=max(120, self.win_w - 140)).pack(fill="x")
            self._bind_wheel_tree(vp)
            self._view_hint(s)
            self._schedule_text_sync()

        s["draw"] = draw
        draw()
        self.root.after_idle(lambda: (draw() if s is self._vscroll and self._alive(vp) else None))

    # ---- 数据
    def first_load(self):
        c = load_cache()
        if c and c.get("events"):
            self.events = c["events"]
            self.stamp = c.get("stamp", "—")
            self.state = "缓存快照（正在刷新）"
            self.render()
        threading.Thread(target=self.refresh, daemon=True).start()
        self.schedule()

    def schedule(self):
        sec = max(30, int(self.cfg.get("interval_sec", 60)))
        self.root.after(sec * 1000, self.tick)

    def tick(self):
        threading.Thread(target=self.refresh, daemon=True).start()
        self.schedule()

    def refresh(self):
        events, state = fetch_events(self.cfg)
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        if events or state.startswith("已连接") or state.startswith("本地"):
            self.events = events
            self.state = state
            self.stamp = stamp
            save_cache(events, stamp, state)
        else:
            c = load_cache()
            if c and c.get("events") and not self.events:
                self.events = c["events"]
                self.stamp = c.get("stamp", "—")
            self.state = state + " · 显示缓存"
        try:
            self.root.after(0, self.render)
        except Exception:
            pass

    # ---- 写操作
    def _require_writable(self):
        if not _is_remote(self.cfg):
            return True
        if self.cfg.get("writable") == "no":
            self.messagebox.showwarning(DISPLAY,
                "云端 CalDAV 未开放写入（上次实测被服务端拒绝）。\n"
                "可在设置里清空用户名/密码，切回本地日历继续编辑。")
            return False
        return True

    def do_write(self, fn, label):
        if self.writing:
            return
        self.writing = True
        def worker():
            ok, msg = False, ""
            try:
                cfg = load_config()
                msg = fn(cfg, list(self.events))
                ok = True
                if _is_remote(cfg) and cfg.get("writable") != "yes":
                    cfg["writable"] = "yes"
                    save_config(cfg)
                    self.cfg["writable"] = cfg.get("writable")
                log("write OK: " + label + " " + msg)
            except Exception as ex:
                msg = "%s：%s\n\n%s" % (type(ex).__name__, str(ex)[:220],
                                        "若云端拒绝写入，可清空设置里的用户名/密码，切回本地日历编辑。")
                log("write FAIL: " + label + " " + traceback.format_exc())
            def done():
                self.writing = False
                if ok:
                    self.refresh_async()
                else:
                    self.messagebox.showerror(DISPLAY, label + "失败\n\n" + msg)
            try:
                self.root.after(0, done)
            except Exception:
                self.writing = False
        threading.Thread(target=worker, daemon=True).start()

    def refresh_async(self):
        threading.Thread(target=self.refresh, daemon=True).start()

    def do_probe(self):
        if not _is_remote(self.cfg):
            self.messagebox.showinfo(DISPLAY,
                "当前是本地 ICS 模式，日程可直接新建/编辑/删除，无需测试写入能力。\n\n"
                "日后在设置里填入 CalDAV 服务器/用户名/密码后，再用这一项测试。")
            return
        def worker():
            cfg = load_config()
            ok, msg = write_probe(cfg)
            cfg["writable"] = "yes" if ok else "no"
            save_config(cfg)
            self.cfg.update({"writable": cfg.get("writable")})
            def done():
                if ok:
                    self.messagebox.showinfo(DISPLAY, "写入能力：可用\n\n" + msg)
                else:
                    self.messagebox.showwarning(DISPLAY, "写入能力：不可用\n\n" + msg)
                self.render()
            try:
                self.root.after(0, done)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    # ---- 编辑/新建窗口
    def open_editor(self, ev, preset_date=None):
        import tkinter.font as _tkfont
        _fpool, _fbase = {}, {}
        _delta = getattr(self, "font_delta", FONT_STD_DELTA)

        def FZ(n, bold=False):
            """返回共享 Font 对象；窗口缩放时统一改 size，所有控件自动跟着变。"""
            key = (int(n), bool(bold))
            if key not in _fpool:
                sz = max(8, int(round(n * 1.45 * (1.0 + _delta * 0.10))))
                f = _tkfont.Font(root=self.root, family=self.FCN, size=sz,
                                 weight="bold" if bold else "normal")
                _fpool[key] = f
                _fbase[key] = sz
            return _fpool[key]
        tk = self.tk
        is_new = ev is None
        if not self._require_writable():
            return
        self._hide_tip()
        win = tk.Toplevel(self.root)
        win.title(DISPLAY + (" · 新建日程" if is_new else " · 编辑日程"))
        # v8：普通窗口，不再永远置顶（浏览器/日记可以盖住它）
        win.geometry("%dx%d" % (int(self.cfg.get("editor_w") or 560),
                                int(self.cfg.get("editor_h") or 700)))
        win.configure(bg="#f5f6f8")
        win.resizable(True, True)
        win.minsize(460, 520)
        _BW, _BH = 560, 700
        _kw, _kh = "editor_w", "editor_h"
        _last = [None]

        def _cfg(e):
            if e.widget is not win:
                return
            w, h = win.winfo_width(), win.winfo_height()
            if w < 200 or h < 200:
                return
            r = max(0.65, min(2.4, min(w/_BW, h/_BH)))
            if _last[0] is not None and abs(r - _last[0]) < 0.015:
                return
            _last[0] = r
            for k, f in _fpool.items():
                try:
                    f.configure(size=max(8, int(round(_fbase[k] * r))))
                except Exception:
                    pass
            self.cfg[_kw], self.cfg[_kh] = int(w), int(h)
            try:
                if getattr(self, "_dlg_job", None):
                    self.root.after_cancel(self._dlg_job)
            except Exception:
                pass
            self._dlg_job = self.root.after(600, lambda: save_config(self.cfg))

        win.bind("<Configure>", _cfg)

        C = self.C

        tk.Label(win, text=("新建日程" if is_new else "编辑日程"),
                 bg="#f5f6f8", fg="#32417A", justify="left",
                 font=FZ(11, bold=True), anchor="w").pack(fill="x", padx=16, pady=(12, 6))

        form = tk.Frame(win, bg="#f5f6f8")
        form.pack(fill="x", padx=16)
        v_title = tk.StringVar(value="" if is_new else ev.get("title", ""))
        v_date = tk.StringVar(value=((preset_date or datetime.date.today().isoformat())
                                     if is_new else ev.get("date", "")))
        v_t1 = tk.StringVar(value=("09:00" if is_new else
                                   ("09:00" if ev.get("allday") else
                                    (ev.get("start", "")[11:16] or "09:00"))))
        v_t2 = tk.StringVar(value=("10:00" if is_new else
                                   ("10:00" if ev.get("allday") else
                                    (ev.get("end", "")[11:16] or "10:00"))))
        v_all = tk.BooleanVar(value=(False if is_new else bool(ev.get("allday"))))
        v_loc = tk.StringVar(value=("" if is_new else ev.get("location", "")))
        cur_alarms = (_alarm_default(self.cfg) if is_new
                      else _alarm_list(ev.get("alarms", None)))
        if not is_new and not cur_alarms and ev.get("alarm") is not None:
            cur_alarms = _alarm_list(ev.get("alarm"))     # 兼容旧缓存里的单值

        rows = [("标题", v_title), ("日期 (YYYY-MM-DD)", v_date),
                ("开始时间 (HH:MM)", v_t1), ("结束时间 (HH:MM)", v_t2),
                ("位置 LOCATION", v_loc)]
        for i, (label, var) in enumerate(rows):
            tk.Label(form, text=label, bg="#f5f6f8", fg="#33405c", width=18, anchor="w",
                     font=FZ(9)).grid(row=i, column=0, sticky="w", pady=3)
            tk.Entry(form, textvariable=var, width=30,
                     font=FZ(9)).grid(row=i, column=1, pady=3)

        # 备注（多行）
        tk.Label(form, text="备注 DESCRIPTION", bg="#f5f6f8", fg="#33405c",
                 width=18, anchor="nw", font=FZ(9)).grid(
                     row=5, column=0, sticky="nw", pady=3)
        txt_desc = tk.Text(form, width=30, height=5, font=FZ(9),
                           wrap="word", relief="solid", bd=1)
        txt_desc.grid(row=5, column=1, pady=3)
        if not is_new and ev.get("description"):
            txt_desc.insert("1.0", ev["description"])

        # 提前提醒
        tk.Label(form, text="提前提醒 VALARM", bg="#f5f6f8", fg="#33405c",
                 width=18, anchor="w", font=FZ(9)).grid(
                     row=6, column=0, sticky="w", pady=3)
        alarm_frame = tk.Frame(form, bg="#f5f6f8")
        alarm_frame.grid(row=6, column=1, sticky="w", pady=3)
        alarm_vars = {}

        def _alarm_toggle(val):
            """「不提醒」与其余互斥；取消最后一个提醒时自动回到「不提醒」。"""
            if val == -1:
                if alarm_vars[-1].get():
                    for k, v in alarm_vars.items():
                        if k != -1:
                            v.set(False)
            else:
                if alarm_vars[val].get():
                    alarm_vars[-1].set(False)
                elif not any(alarm_vars[k].get() for k in ALARM_VALUES):
                    alarm_vars[-1].set(True)

        for i, (val, lab) in enumerate(ALARM_CHOICES):
            v = tk.BooleanVar(value=(not cur_alarms) if val == -1
                              else (val in cur_alarms))
            alarm_vars[val] = v
            tk.Checkbutton(alarm_frame, text=lab, variable=v, bg="#f5f6f8",
                           font=FZ(8), anchor="w",
                           command=lambda vv=val: _alarm_toggle(vv)).grid(
                               row=i // 2, column=i % 2, sticky="w")

        tk.Checkbutton(form, text="全天日程（忽略时间）", variable=v_all, bg="#f5f6f8",
                       font=FZ(9), anchor="w").grid(
                           row=7, column=1, sticky="w", pady=4)

        def collect():
            title = v_title.get().strip()
            if not title:
                self.messagebox.showwarning(DISPLAY, "标题不能为空。")
                return None
            d = v_date.get().strip()
            try:
                datetime.date.fromisoformat(d)
            except Exception:
                self.messagebox.showwarning(DISPLAY, "日期格式应为 YYYY-MM-DD。")
                return None
            loc = v_loc.get().strip()
            desc = txt_desc.get("1.0", "end").strip()
            alarms = _alarm_list([k for k in ALARM_VALUES if alarm_vars[k].get()])
            if v_all.get():
                return title, d, d, True, loc, desc, alarms
            for t in (v_t1.get().strip(), v_t2.get().strip()):
                try:
                    datetime.time.fromisoformat(t)
                except Exception:
                    self.messagebox.showwarning(DISPLAY, "时间格式应为 HH:MM。")
                    return None
            return (title, d + "T" + v_t1.get().strip(), d + "T" + v_t2.get().strip(),
                    False, loc, desc, alarms)

        def do_save():
            vals = collect()
            if not vals:
                return
            title, s, e, allday, loc, desc, alarms = vals
            win.destroy()
            if is_new:
                self.do_write(lambda cfg, evts: write_create(
                    cfg, evts, title, s, e, allday, loc, desc, alarms), "新建日程")
            else:
                self.do_write(lambda cfg, evts: write_update(
                    cfg, evts, ev, title, s, e, allday, loc, desc, alarms), "修改日程")

        def do_delete():
            if is_new:
                return
            if self.cfg.get("confirm_delete", True):
                if not self.messagebox.askyesno(
                        DISPLAY, "确定删除这条日程？\n\n「%s」\n\n删除前会自动备份一份 .ics 快照。"
                        % ev.get("title", "")):
                    return
            win.destroy()
            self.do_write(lambda cfg, evts: write_delete(cfg, evts, ev), "删除日程")

        btns = tk.Frame(win, bg="#f5f6f8")
        btns.pack(pady=10)
        tk.Button(btns, text="保存", command=do_save, bg="#3a68c8", fg="white",
                  font=FZ(10, bold=True), bd=0, width=10).grid(row=0, column=0, padx=5)
        if not is_new:
            tk.Button(btns, text="删除", command=do_delete, bg="#c85a4a", fg="white",
                      font=FZ(10), bd=0, width=8).grid(row=0, column=1, padx=5)
        tk.Button(btns, text="取消", command=win.destroy, bg="#dfe3ea", fg="#33405c",
                  font=FZ(10), bd=0, width=8).grid(row=0, column=2, padx=5)
        # v8：备份说明已迁到设置「帮助说明」页

    # ---- 托盘
    def setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((4, 8, 60, 58), radius=8, fill=(50, 65, 122, 255),
                                outline=(167, 217, 244, 255), width=2)
            d.rectangle((4, 8, 60, 20), fill=(86, 62, 104, 255))
            for x, y in ((16, 28), (30, 28), (44, 28), (16, 42), (30, 42)):
                d.ellipse((x, y, x + 7, y + 7), fill=(231, 239, 249, 255))

            def mi(label, fn, checked=None):
                if callable(checked):
                    return pystray.MenuItem(label, fn, checked=checked)
                return pystray.MenuItem(label, fn)

            def tray_act(fn, arg):
                # pystray 固定以 (icon, item) 两个参数调用 action；
                # 带默认值的第二参数会被 item 冲掉 → 用单参数闭包捕获目标值。
                def _cb(icon):
                    return self.root.after(0, lambda: fn(arg))
                return _cb

            view_menu = pystray.Menu(*[
                mi(n, tray_act(self.set_view, k),
                   checked=(lambda i, k=k: self.cfg.get("view") == k))
                for k, n in VIEWS])
            theme_menu = pystray.Menu(*[
                mi(t, tray_act(self.set_theme_preset, t))
                for t in THEME_ORDER])
            # v10：顺序固定为 鼠标穿透 -> 底色透明 -> 显示窗格，三者相邻且都带对勾
            menu = pystray.Menu(
                mi("＋ 新建日程", lambda i: self.root.after(0, lambda: self.open_editor(None))),
                mi("立即刷新", lambda i: self.refresh_async()),
                mi("测试写入能力", lambda i: self.root.after(0, self.do_probe)),
                pystray.Menu.SEPARATOR,
                mi("设置（账号/配色/视图/不透明度）", lambda i: self.root.after(0, self.open_settings)),
                pystray.MenuItem("日历展示", view_menu),
                pystray.MenuItem("配色预设", theme_menu),
                pystray.Menu.SEPARATOR,
                mi("鼠标穿透", self.toggle_through,
                   checked=lambda i: bool(self.cfg.get("click_through", False))),
                mi("底色透明", self.toggle_hidden,
                   checked=lambda i: bool(self.cfg.get("hidden_bg", False))),
                mi("显示窗格", self.toggle_pane,
                   checked=lambda i: bool(self.cfg.get("show_pane", True))),
                pystray.Menu.SEPARATOR,
                mi("到点通知", self.toggle_notify,
                   checked=lambda i: bool(self.cfg.get("notify", True))),
                mi("开机自启", self.toggle_autostart,
                   checked=lambda i: bool(self.cfg.get("autostart", True))),
                pystray.Menu.SEPARATOR,
                mi("退出", lambda i: self.root.after(0, self.quit)),
            )
            self.tray = pystray.Icon(APP, img, DISPLAY + " · 日历面板", menu)
            threading.Thread(target=self.tray.run, daemon=True).start()
        except Exception as ex:
            log("tray error: " + traceback.format_exc())

    def set_flag(self, key, value):
        """v10：托盘与设置窗共用的唯一状态入口。

        写配置 -> 保存 -> 主线程副作用 -> 同步 UI 变量 -> 主动刷新托盘对勾。
        禁止任何路径整体替换 self.cfg（改 update），否则设置窗变量会漂。
        """
        if key == "mode":
            value = "desktop"          # v10：唯一模式
        self.cfg[key] = value
        if key == "show_pane":
            self._user_hidden = not bool(value)
        if key == "alpha_link" and bool(value):
            self.cfg["alpha_bar"] = self.cfg.get("alpha", 0.80)
        save_config(self.cfg)

        def side_effect():
            try:
                if key == "click_through" or key == "mode":
                    self.apply_window_style()
                elif key == "autostart":
                    set_autostart(bool(value))
                elif key == "hidden_bg":
                    self.C = palette(self.cfg)
                    self._apply_ghost()
                    self._schedule_text_sync()
                elif key == "show_pane":
                    if bool(value):
                        self.root.deiconify()
                        try:
                            if getattr(self, "_txt", None) is not None:
                                self._txt.deiconify()
                        except Exception:
                            pass
                        self._z_key = None
                        self.apply_window_style()
                        self._schedule_text_sync()
                    else:
                        self._hide_tip()
                        try:
                            if getattr(self, "_txt", None) is not None:
                                self._txt.withdraw()
                        except Exception:
                            pass
                        self.root.withdraw()
                else:
                    self._schedule_text_sync()
            except Exception as ex:
                log("set_flag side effect error: " + repr(ex))
            # v10：托盘菜单的 checked 动态读 cfg，这里主动刷新，杜绝两边不同步
            try:
                if getattr(self, "tray", None) is not None:
                    self.tray.update_menu()
            except Exception:
                pass

        try:
            self.root.after(0, side_effect)
        except Exception:
            side_effect()
        cv = getattr(self, "_chk_vars", None)
        if cv and key in cv:
            try:
                cv[key].set(bool(value))
            except Exception:
                pass

    def toggle_visible(self):
        """v10：与托盘「显示窗格」共用同一状态入口。"""
        try:
            self.set_flag("show_pane", self.root.state() == "withdrawn")
        except Exception:
            pass

    def toggle_pane(self, icon=None, item=None):
        """v10：托盘「显示窗格」持久开关（带对勾，点了确实有作用）。"""
        self.set_flag("show_pane", not bool(self.cfg.get("show_pane", True)))
        log("show_pane -> %s" % self.cfg.get("show_pane"))

    def toggle_hidden(self, icon=None, item=None):
        """v9：底色透明 = 画面层底色像素 alpha 置 0；不重建窗口、不闪。"""
        self.set_flag("hidden_bg", not bool(self.cfg.get("hidden_bg", False)))
        log("hidden_bg -> %s" % self.cfg.get("hidden_bg"))

    def restore_window(self):
        """v10：从托盘/最小化恢复主窗口，并同步「显示窗格」勾选。"""
        self.set_flag("show_pane", True)

    def toggle_autostart(self, icon, item):
        self.set_flag("autostart", not bool(self.cfg.get("autostart", True)))

    def toggle_through(self, icon, item):
        self.set_flag("click_through", not bool(self.cfg.get("click_through", False)))

    def toggle_notify(self, icon, item):
        self.set_flag("notify", not bool(self.cfg.get("notify", True)))
        log("notify -> %s" % self.cfg["notify"])

    # ---- 设置窗口（左侧目录/右侧内容）
    def open_settings(self):
        import tkinter.font as _tkfont
        _fpool, _fbase = {}, {}
        _delta = getattr(self, "font_delta", FONT_STD_DELTA)

        def FZ(n, bold=False):
            """返回共享 Font 对象；窗口缩放时统一改 size，所有控件自动跟着变。"""
            key = (int(n), bool(bold))
            if key not in _fpool:
                sz = max(8, int(round(n * 1.45 * (1.0 + _delta * 0.10))))
                f = _tkfont.Font(root=self.root, family=self.FCN, size=sz,
                                 weight="bold" if bold else "normal")
                _fpool[key] = f
                _fbase[key] = sz
            return _fpool[key]
        tk = self.tk
        win = tk.Toplevel(self.root)
        win.title(DISPLAY + " · 设置")
        # v8：普通窗口，不再永远置顶（浏览器/日记可以盖住它）
        win.geometry("%dx%d" % (int(self.cfg.get("settings_w") or 860),
                                int(self.cfg.get("settings_h") or 900)))
        win.configure(bg="#f5f6f8")
        win.resizable(True, True)
        win.minsize(680, 560)
        _BW, _BH = 860, 900
        _kw, _kh = "settings_w", "settings_h"
        _last = [None]

        def _cfg(e):
            if e.widget is not win:
                return
            w, h = win.winfo_width(), win.winfo_height()
            if w < 200 or h < 200:
                return
            r = max(0.65, min(2.4, min(w/_BW, h/_BH)))
            if _last[0] is not None and abs(r - _last[0]) < 0.015:
                return
            _last[0] = r
            for k, f in _fpool.items():
                try:
                    f.configure(size=max(8, int(round(_fbase[k] * r))))
                except Exception:
                    pass
            self.cfg[_kw], self.cfg[_kh] = int(w), int(h)
            try:
                if getattr(self, "_dlg_job", None):
                    self.root.after_cancel(self._dlg_job)
            except Exception:
                pass
            self._dlg_job = self.root.after(600, lambda: save_config(self.cfg))

        win.bind("<Configure>", _cfg)


        left = tk.Frame(win, bg="#e8ecf4", width=220)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        right = tk.Frame(win, bg="#f5f6f8")
        right.pack(side="left", fill="both", expand=True)

        tk.Label(left, text="设 置", bg="#e8ecf4", fg="#32417A",
                 font=FZ(12, bold=True)).pack(pady=(16, 12))
        pages = {}
        SECTIONS = [
            ("account", "CalDAV 账号"),
            ("window", "窗口层级"),
            ("colors", "配色主题"),
            ("alpha", "不透明度与内容密度"),
            ("view", "日历展示"),
            ("help", "帮助说明"),
        ]
        for key, name in SECTIONS:
            f = tk.Frame(right, bg="#f5f6f8")
            pages[key] = f
        nav_btns = {}

        def show(key):
            for k, f in pages.items():
                f.pack_forget()
            pages[key].pack(fill="both", expand=True, padx=8, pady=6)
            if key == "alpha":
                try:
                    _sync_opa()
                    _sync_density()
                except Exception:
                    pass
            if key == "window":
                # v9：托盘改过的状态，切回本页时立即同步勾选
                try:
                    mode_var.set(self.cfg.get("mode", "desktop"))
                except Exception:
                    pass
                try:
                    for k2, v2 in self._chk_vars.items():
                        v2.set(bool(self.cfg.get(k2, False)))
                except Exception:
                    pass
            for k, b in nav_btns.items():
                b.config(bg="#e8ecf4" if k != key else "#32417A",
                         fg="#33405c" if k != key else "#FFFFFF")

        for key, name in SECTIONS:
            b = tk.Button(left, text=name, command=lambda k=key: show(k),
                          bg="#e8ecf4", fg="#33405c", bd=0, anchor="w",
                          font=FZ(10), padx=14, pady=8)
            b.pack(fill="x", padx=8, pady=2)
            nav_btns[key] = b

        def head(parent, text, sub=None):
            # v8：说明文字统一迁到「帮助说明」页，这里只留标题
            tk.Label(parent, text=text, bg="#f5f6f8", fg="#32417A",
                     font=FZ(13, bold=True), anchor="w").pack(fill="x", pady=(6, 2))

        def sep(parent, text):
            tk.Label(parent, text=text, bg="#f5f6f8", fg="#3a68c8",
                     font=FZ(9, bold=True), anchor="w").pack(fill="x", pady=(10, 3))

        # ---------------- 页 1：CalDAV 账号 ----------------
        p = pages["account"]
        head(p, "CalDAV 账号",
             "三项留空 = 本地 .ics 模式（可直接读写）；填入后自动切到云端，"
             "与手机小米日历共用一个云端日历。账号、缓存、日程数据均保留不清除。")
        form = tk.Frame(p, bg="#f5f6f8")
        form.pack(fill="x")
        vars_ = {}
        rows = [("服务器地址", "server", False), ("用户名", "username", False),
                ("CalDAV 密码", "password", True), ("本地 ICS 路径", "local_ics", False),
                ("刷新间隔（秒）", "interval_sec", False)]
        for i, (label, key, secret) in enumerate(rows):
            tk.Label(form, text=label, bg="#f5f6f8", fg="#33405c", width=16, anchor="w",
                     font=FZ(9)).grid(row=i, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=str(self.cfg.get(key, "")))
            tk.Entry(form, textvariable=v, width=44, show="*" if secret else "",
                     font=FZ(9)).grid(row=i, column=1, pady=3)
            vars_[key] = v
        # v8：说明已迁到「帮助说明」页
        fbtn = tk.Frame(p, bg="#f5f6f8")
        fbtn.pack(fill="x", pady=12)
        tk.Button(fbtn, text="测试云端写入能力", command=self.do_probe,
                  bg="#526BA4", fg="white", font=FZ(9), bd=0,
                  padx=10).pack(side="left")
        tk.Button(fbtn, text="保存并刷新", command=lambda: save_account(win),
                  bg="#3a68c8", fg="white", font=FZ(10, bold=True),
                  bd=0, padx=16).pack(side="left", padx=8)

        # ---------------- 页 2：窗口层级 ----------------
        p = pages["window"]
        head(p, "窗口层级", "默认「仅桌面」：沉在壁纸层，不置顶、不进任务栏；Win+D 看桌面时可见。")
        # v11：唯一窗口模式，不再展示「窗口模式」块；解释话语统一放「帮助说明」
        sep(p, "窗口尺寸")
        # v8：说明已迁到「帮助说明」页
        tk.Button(p, text="恢复 1:1 默认尺寸", bg="#526BA4", fg="white", bd=0,
                  font=FZ(9),
                  command=lambda: (self.cfg.update(win_w=0, win_h=0),
                                   save_config(self.cfg), self.build_window(),
                                   self.apply_window_style(), self.render())
                  ).pack(anchor="w", padx=14, pady=8)
        sep(p, "其它")
        self._chk_vars = {}          # 保持 Variable 引用，避免被 GC 导致勾选态丢失
        self._chk_vars["autostart"] = tk.BooleanVar(value=bool(self.cfg.get("autostart", True)))
        self._chk_vars["click_through"] = tk.BooleanVar(value=bool(self.cfg.get("click_through", False)))
        self._chk_vars["notify"] = tk.BooleanVar(value=bool(self.cfg.get("notify", True)))
        self._chk_vars["hidden_bg"] = tk.BooleanVar(value=bool(self.cfg.get("hidden_bg", False)))
        self._chk_vars["show_pane"] = tk.BooleanVar(value=bool(self.cfg.get("show_pane", True)))
        tk.Checkbutton(p, text="开机自启动", variable=self._chk_vars["autostart"],
                       bg="#f5f6f8", font=FZ(9),
                       command=lambda: self.set_flag(
                           "autostart", bool(self._chk_vars["autostart"].get()))
                       ).pack(anchor="w", padx=14)
        tk.Checkbutton(p, text="鼠标穿透", variable=self._chk_vars["click_through"],
                       bg="#f5f6f8", font=FZ(9),
                       command=lambda: self.set_flag(
                           "click_through", bool(self._chk_vars["click_through"].get()))
                       ).pack(anchor="w", padx=14, pady=2)
        tk.Checkbutton(p, text="底色透明",
                       variable=self._chk_vars["hidden_bg"],
                       bg="#f5f6f8", font=FZ(9),
                       command=lambda: self.set_flag(
                           "hidden_bg", bool(self._chk_vars["hidden_bg"].get()))
                       ).pack(anchor="w", padx=14, pady=2)
        tk.Checkbutton(p, text="显示窗格", variable=self._chk_vars["show_pane"],
                       bg="#f5f6f8", font=FZ(9),
                       command=lambda: self.set_flag(
                           "show_pane", bool(self._chk_vars["show_pane"].get()))
                       ).pack(anchor="w", padx=14, pady=2)
        tk.Checkbutton(p, text="到点通知", variable=self._chk_vars["notify"],
                       bg="#f5f6f8", font=FZ(9),
                       command=lambda: self.set_flag(
                           "notify", bool(self._chk_vars["notify"].get()))
                       ).pack(anchor="w", padx=14, pady=2)

        # ---------------- 页 3：配色主题（3 角色 + 文字黑白 + 30 色块 + 字体）----------------
        p = pages["colors"]
        head(p, "配色主题",
             "窗口底色/日程条/文字 三个角色可分别指定颜色；边框恒等于窗口底色、"
             "主面板不画格线，不再单独设置。文字另有黑、白两个快捷按钮，"
             "也能从下面 30 个色块里任选。")
        role_var = tk.StringVar(value="bg")
        role_row = tk.Frame(p, bg="#f5f6f8")
        role_row.pack(fill="x", pady=(4, 2))
        cur_labels = {}
        for key, name in ROLES:
            cell = tk.Frame(role_row, bg="#f5f6f8")
            cell.pack(side="left", padx=6)
            tk.Radiobutton(cell, text=name, variable=role_var, value=key,
                           bg="#f5f6f8", fg="#33405c",
                           font=FZ(8, bold=True), anchor="w").pack()
            sw = tk.Label(cell, text="      ", bg=(self.cfg.get("colors") or {}).get(key, DEFAULT_COLORS[key]),
                          relief="solid", bd=1, width=8)
            sw.pack()
            cur_labels[key] = sw

        def refresh_cur():
            for k, _ in ROLES:
                cur_labels[k].config(bg=(self.cfg.get("colors") or {}).get(k, DEFAULT_COLORS[k]))

        sep(p, "文字颜色")
        tw = tk.Frame(p, bg="#f5f6f8")
        tw.pack(fill="x", padx=6)
        tk.Button(tw, text="黑  #000000", bg="#1A1A1A", fg="white", bd=0,
                  font=FZ(9), padx=10,
                  command=lambda: (self.set_role_color("text", "#000000"), refresh_cur())
                  ).pack(side="left", padx=2)
        tk.Button(tw, text="白  #FFFFFF", bg="#FFFFFF", fg="#1A1A1A", bd=0,
                  relief="solid", font=FZ(9), padx=10,
                  command=lambda: (self.set_role_color("text", "#FFFFFF"), refresh_cur())
                  ).pack(side="left", padx=2)
        # v8：说明已迁到「帮助说明」页
        sep(p, "30 个色块")
        sw_frame = tk.Frame(p, bg="#f5f6f8")
        sw_frame.pack(fill="x", padx=6)
        for ri, tname in enumerate(THEME_ORDER):
            tk.Label(sw_frame, text=tname, bg="#f5f6f8", fg="#33405c", width=6,
                     anchor="w", font=FZ(8)).grid(row=ri, column=0, pady=2)
            for ci, c in enumerate(THEMES[tname]):
                b = tk.Button(sw_frame, text="", bg=c, activebackground=c,
                              width=7, height=1, bd=1, relief="solid",
                              command=lambda role=None, cc=c: (
                                  self.set_role_color(role_var.get(), cc), refresh_cur()))
                b.grid(row=ri, column=ci + 1, padx=2, pady=2)
        sep(p, "一键套用整套色卡")
        preset_row = tk.Frame(p, bg="#f5f6f8")
        preset_row.pack(fill="x", padx=6)
        for tname in THEME_ORDER:
            tk.Button(preset_row, text=tname, bg=THEMES[tname][0], fg="#FFFFFF",
                      font=FZ(8), bd=0, width=7,
                      command=lambda n=tname: (self.set_theme_preset(n), refresh_cur())
                      ).pack(side="left", padx=2, pady=2)
        tk.Button(p, text="恢复默认配色",
                  bg="#32417A", fg="white", font=FZ(9), bd=0,
                  command=lambda: (self.reset_colors(), refresh_cur())
                  ).pack(anchor="w", padx=8, pady=6)

        # ---- 字体（中文 4 种/英文 2 种/字号 -3~+6 档）----
        sep(p, "字体")
        frow = tk.Frame(p, bg="#f5f6f8")
        frow.pack(fill="x", padx=8)
        tk.Label(frow, text="中文字体", bg="#f5f6f8", fg="#33405c", width=10, anchor="w",
                 font=FZ(9)).grid(row=0, column=0, sticky="w", pady=3)
        cn_var = tk.StringVar(value=self.font_cn)
        tk.OptionMenu(frow, cn_var, *CN_FONTS,
                      command=lambda v: self.set_fonts(cn=v)).grid(
                          row=0, column=1, sticky="w", padx=4)
        tk.Label(frow, text="英文字体", bg="#f5f6f8", fg="#33405c", width=10, anchor="w",
                 font=FZ(9)).grid(row=1, column=0, sticky="w", pady=3)
        en_var = tk.StringVar(value=self.font_en)
        tk.OptionMenu(frow, en_var, *EN_FONTS,
                      command=lambda v: self.set_fonts(en=v)).grid(
                          row=1, column=1, sticky="w", padx=4)
        tk.Label(frow, text="字号档", bg="#f5f6f8", fg="#33405c", width=10, anchor="w",
                 font=FZ(9)).grid(row=2, column=0, sticky="w", pady=3)
        d_pct = tk.IntVar(value=_font_delta_to_pct(self.font_delta))
        d_lbl = tk.Label(frow, text="%d%%（%d 档）" %
                         (_font_delta_to_pct(self.font_delta), self.font_delta),
                         bg="#f5f6f8", fg="#3a68c8",
                         font=FZ(9, bold=True))
        d_lbl.grid(row=2, column=2, sticky="w", padx=6)

        def on_delta(v):
            pct = int(float(v))
            d = _font_pct_to_delta(pct)     # 50% = 3 档 = 标准档
            d_lbl.config(text="%d%%（%d 档）" % (pct, d))
            self.set_fonts(delta=d)

        tk.Scale(frow, from_=0, to=100, resolution=5,
                 orient="horizontal", length=300, variable=d_pct, command=on_delta,
                 showvalue=False, bg="#f5f6f8",
                 highlightthickness=0).grid(row=2, column=1, sticky="w")
        # v8：说明已迁到「帮助说明」页

        # ---------------- 页 4：透明度/缩放 ----------------
        p = pages["alpha"]
        head(p, "不透明度与内容密度")
        OPA_ROWS = [
            ("bg",   "窗口底色",  "alpha",       0.80),
            ("bar",  "日程条",    "alpha_bar",   0.80),
            ("text", "文字/字体", "alpha_text", 1.00),
        ]
        opa_vars = {}
        opa_lbls = {}
        for role, name, key, dflt in OPA_ROWS:
            row = tk.Frame(p, bg="#f5f6f8")
            row.pack(fill="x", padx=8, pady=2)
            tk.Label(row, text=name, bg="#f5f6f8", fg="#33405c",
                     font=FZ(9), width=12, anchor="w").pack(side="left")
            v = tk.DoubleVar(value=float(self.cfg.get(key, dflt)))
            opa_vars[role] = v
            lbl = tk.Label(row, text="%d%%" % int(float(self.cfg.get(key, dflt)) * 100),
                           bg="#f5f6f8", fg="#33405c",
                           font=FZ(9, bold=True), width=6)
            lbl.pack(side="right")
            opa_lbls[role] = lbl

            def on_opa(val, rr=role, ll=lbl):
                a = round(float(val), 2)
                self.set_opacity(rr, a)
                # v8：联动时把另一条滑块与右侧百分比一起刷新（双向同步）
                if self.cfg.get("alpha_link", True) and rr in ("bg", "bar"):
                    other = "bar" if rr == "bg" else "bg"
                    k2 = "alpha_bar" if other == "bar" else "alpha"
                    v2 = float(self.cfg.get(k2, a))
                    if other in opa_vars:
                        opa_vars[other].set(v2)
                for r3, _n3, k3, d3 in OPA_ROWS:
                    v3 = float(self.cfg.get(k3, d3))
                    if r3 in opa_lbls:
                        opa_lbls[r3].config(text="%d%%" % int(v3 * 100))
            tk.Scale(row, from_=0.00, to=1.00, resolution=0.05, orient="horizontal",
                     length=380, variable=v, command=on_opa, bg="#f5f6f8",
                     highlightthickness=0, showvalue=False).pack(side="left", fill="x", expand=True)
        def _sync_opa():
            """把三个滑块与右侧百分比统一刷成 cfg 当前值。"""
            for r2, _n2, k2, d2 in OPA_ROWS:
                v2 = float(self.cfg.get(k2, d2))
                opa_vars[r2].set(v2)
                opa_lbls[r2].config(text="%d%%" % int(v2 * 100))

        link_var = tk.BooleanVar(value=bool(self.cfg.get("alpha_link", True)))
        tk.Checkbutton(p, text="窗口底色与日程条联动",
                       variable=link_var, bg="#f5f6f8", fg="#33405c",
                       font=FZ(9), anchor="w",
                       command=lambda: (self.set_alpha_link(link_var.get()), _sync_opa())).pack(
                           fill="x", padx=8, pady=(2, 6))
        sep(p, "内容密度")
        sc_row = tk.Frame(p, bg="#f5f6f8")
        sc_row.pack(fill="x", padx=8)
        density_pct = tk.IntVar(value=_density_val_to_pct(
            float(self.cfg.get("density", DENSITY_STD))))
        density_lbl = tk.Label(sc_row, text="%d%%" % density_pct.get(),
                               bg="#f5f6f8", fg="#33405c",
                               font=FZ(9, bold=True), width=6)
        density_lbl.pack(side="right")

        def on_density(v):
            pct = int(float(v))
            density_lbl.config(text="%d%%" % pct)
            self.set_density(_density_pct_to_val(pct))   # 50% = 0.70 标准档

        tk.Scale(sc_row, from_=0, to=100, resolution=5, orient="horizontal",
                 length=440, variable=density_pct, command=on_density, bg="#f5f6f8",
                 highlightthickness=0, showvalue=False).pack(side="left")

        def _sync_density():
            p2 = _density_val_to_pct(float(self.cfg.get("density", DENSITY_STD)))
            density_pct.set(p2)
            density_lbl.config(text="%d%%" % p2)

        # v8：窗口大小与最大化说明已迁到「帮助说明」页

        # ---------------- 页 5：日历展示 ----------------
        p = pages["view"]
        head(p, "日历展示", "桌面透明窗口默认按这里选中的视图渲染；面板顶部也有 5 个快捷切换按钮。")
        sep(p, "五种视图")
        view_var = tk.StringVar(value=self.cfg.get("view", "month"))
        for key, name in VIEWS:
            tk.Radiobutton(p, text=name, variable=view_var, value=key,
                           bg="#f5f6f8", fg="#33405c",
                           font=FZ(10), anchor="w",
                           command=lambda: self.set_view(view_var.get())
                           ).pack(fill="x", padx=16, pady=3)
        sep(p, "到点系统通知")
        tk.Checkbutton(p, text="日程时间到（按提前提醒）弹 Windows 系统通知",
                       variable=self._chk_vars["notify"],
                       bg="#f5f6f8", font=FZ(9),
                       command=lambda: self.set_flag(
                           "notify", bool(self._chk_vars["notify"].get()))
                       ).pack(anchor="w", padx=16, pady=2)
        sep(p, "新建日程的默认提醒")
        ad_row = tk.Frame(p, bg="#f5f6f8")
        ad_row.pack(fill="x", padx=16)
        _def_alarms = _alarm_default(self.cfg)
        ad_vars = {}

        def _ad_toggle(val):
            if val == -1:
                if ad_vars[-1].get():
                    for k, v in ad_vars.items():
                        if k != -1:
                            v.set(False)
            else:
                if ad_vars[val].get():
                    ad_vars[-1].set(False)
                elif not any(ad_vars[k].get() for k in ALARM_VALUES):
                    ad_vars[-1].set(True)
            self.set_flag("alarm_default",
                          _alarm_list([k for k in ALARM_VALUES if ad_vars[k].get()]))

        for i, (val, lab) in enumerate(ALARM_CHOICES):
            v = tk.BooleanVar(value=(not _def_alarms) if val == -1
                              else (val in _def_alarms))
            ad_vars[val] = v
            tk.Checkbutton(ad_row, text=lab, variable=v, bg="#f5f6f8",
                           font=FZ(8), anchor="w",
                           command=lambda vv=val: _ad_toggle(vv)
                           ).grid(row=i // 2, column=i % 2, sticky="w")
        # v8：说明已迁到「帮助说明」页

        # ---------------- 页 6：帮助说明 ----------------
        p = pages["help"]
        head(p, "帮助说明")
        help_box = tk.Frame(p, bg="#f5f6f8")
        help_box.pack(fill="both", expand=True, padx=6, pady=4)
        hsb = tk.Scrollbar(help_box)
        hsb.pack(side="right", fill="y")
        htext = tk.Text(help_box, wrap="char", bg="#ffffff", fg="#33405c",
                        relief="solid", bd=1, font=FZ(9),
                        yscrollcommand=hsb.set, padx=10, pady=8)
        htext.pack(side="left", fill="both", expand=True)
        hsb.config(command=htext.yview)
        HELP = r"""【一、数据来源与三端同步】对应目录「CalDAV 账号」
· 三项留空 = 本地 .ics 模式，日程读写都在本机「本地 ICS 路径」那个文件里。
· 填入服务器/用户名/密码后自动切到云端（你用的是 Framagenda，本质是 Nextcloud 的 CalDAV 服务）。
· 三端链路：桌面日程 = 本地端，也是你新建、编辑、删除的地方；每次写操作先写本地 日程.ics（写前自动备份），再上传 Framagenda 云端；手机小米日历从同一个云端日历同步。桌面与手机互不直连，云端是中间人。
· 从云端每次刷新拉取后，也会把全部日程覆盖回本地 日程.ics，保证本地与云端一致。
· 把「本地 ICS 路径」改成你电脑上坚果云的同步文件夹，本地文件就会被坚果云自动上传，等于多一份云备份/多电脑同步/历史版本。
· 刷新间隔是本机面板自己的定时器（30 秒起）；小米日历的同步节奏由手机决定，本程序不控制。
· 账号、缓存、日程数据在改设置时都不会被清除。

【二、窗口层级与显示】对应目录「窗口层级」
· 仅桌面是唯一窗口模式：贴在桌面壁纸层之上、其它应用窗口之下，不置顶、不进任务栏、不进 alt+Tab；置顶图层与普通窗口已删掉，旧设置会自动归一。设置窗「窗口层级」页不再单列「窗口模式」块，解释集中在本页；Win+D 之后窗格仍显示在桌面。
· Win+D 看桌面时，系统会强制把桌面壁纸层提到最顶，普通窗口会被压住；程序自动识别这个状态并临时提层压过它，300ms 巡检持续维持，所以窗格始终留在桌面。其它应用窗口此时都已被系统最小化，临时提层不会盖住任何窗口；再按一次 Win+D 恢复后立即退出临时提层、回到仅桌面，自动刷新也不会把窗口抬到上层。
· 托盘右键顺序：鼠标穿透 → 底色透明 → 显示窗格，三项相邻、都带对勾，和设置窗「窗口层级」页是同一状态。
· 显示窗格：持久开关，勾上显示画面，取消则隐藏（含标题栏按钮「—」最小化）；托盘随时可以再勾回来。
· 底色透明（只留文字和日程条）：勾选后画面层把底色像素 alpha 置 0，只保留文字和日程条；农历与日期数字不会消失、不会叠字。设置窗与托盘里都叫「底色透明」。
· 鼠标穿透（点不到面板）：勾选后鼠标事件直接穿过到桌面；此状态下程序绝不会偷偷把窗口提到最前。
· 开机自启动：随 Windows 登录自动运行。到点通知：按日程的提前提醒弹 Windows 系统通知。
· 标题栏从左到右：＋ 新建、设置、—、□、×；「×」退出，「—」最小化到托盘并同步关掉「显示窗格」，「□」最大化；双击标题栏或把窗口拖到屏幕上边缘 = 最大化（只占工作区，不盖任务栏）。
· 鼠标停在日程上会弹深色白字的详情窗（标题、日期时间、位置、备注、提醒）；鼠标划走、离开触发区域、刷新或切视图时立即收起，最长 6 秒也会自动关闭，不会残留在屏幕上。
· 主面板四条边/四个角都能拖动改大小，手柄只在最外缘 6px 命中，不盖标题栏按钮；Ctrl+滚轮 = 等比缩放窗口大小（上滚放大、下滚缩小，宽高比不变，按视图分别记住）；设置窗、新建窗、编辑窗是普通窗口，不再永远置顶，拖边缘四角时字号会自适应放大缩小。

【三、配色主题与字体】对应目录「配色主题」
· 三个颜色角色：窗口底色、日程条/标题、文字，可分别指定。边框恒等于窗口底色、主面板不画格线，所以不再单独设置边框。
· 文字颜色另有黑、白两个快捷按钮，也能从 30 个色块里任选（6 类 × 每类 5 色，每行一类，先选上方角色再点色块）；一键套用整套色卡只改窗口底色与日程条，文字默认恒为白色，不会变成浅红/绿/紫。
· 恢复默认配色 = 靛蓝底 · 黛紫条 · 白字。
· 中文 4 种（黑体/宋体/仿宋/楷体）、英文 2 种（Times New Roman/Arial）：中文标题文字与日程文字用中文字体，英文时间、日期数字用英文字体，字号档在字体区最下面单独调。
· 字号滑块用 0~100% 标尺，50% = 3 档标准档（实测刚好的那个尺寸），实际字体大小不变；改完即时生效并记住。

【四、不透明度与内容密度】对应目录「不透明度与内容密度」
· 三个滑块各自 0~100%，能调到 0。窗口底色、日程条默认 80%，文字默认 100%。
· 窗口底色与日程条联动（一起调）：勾上后拖任一条，另一条的滑块和右侧百分比数字会一起跟着变；不勾则各调各的。
· 文字不透明度完全独立，不跟底色/日程条联动；调到 0 时文字消失。
· 底色调到 0 = 底色全透，只剩文字和日程条，效果与「底色透明」开关一致。
· 所有可见内容（底色、色块、日程条、全部文字）一次画进单张 RGBA 图，文字统一一色纯白、最后绘制所以永远在最顶层；三路不透明度直接写进像素 alpha。没有第二层文字、黑色描边、重影或忽明忽暗。
· 内容密度只在这一页用滑块调（窗口不变，内部显示更多/更少），0~100% 标尺，50% = 标准档（实际值 70%）：只改内部行高。Ctrl+滚轮现在用于缩放窗口，不再改密度。

【五、五种视图与日程显示规则】对应目录「日历展示」
· 月历：只显示本月、动态 4~6 行、农历与阳历并排、今天窗格加深，格内滚轮可看当天全部日程。
· 周历/日历：0:00–23:00 完整 24 小时都能滚到；打开时不再死从 0 点，若当天有日程就从当天第一个日程的整点小时开始（例如 09:50 就从 09:00 起），当天没日程才从 0 点开始。
· 列表：只显示今天及未来的日程，跨月、按日期分组，昨天及之前一律不进列表；想看过去的日程请翻月历/周历/日历/年历。
· 年历：全年 12 个月总览。
· 切换视图会自动套默认比例（1080p 屏幕、不盖任务栏、宽不超过屏幕一半）：月历/年历 1:1（840×840）、周历 16:9（960×540）、日历/列表 9:16（540×960）。你手动拉过或 Ctrl+滚轮缩放过的尺寸会按视图分别记住。
· 顶部状态栏显示数据源、更新时间、总条数与「未来 x 条」（x = 今天及未来的日程条数）；窄窗口（例如 9:16）会按可用宽度分级省略并自动降字号，保证文字不越界、不裁切。

【六、新建/编辑/删除与自动备份】对应「＋ 新建」和双击日程
· 字段：标题、日期、开始时间、结束时间、位置 LOCATION、备注 DESCRIPTION、提前提醒 VALARM、全天日程。
· 提前提醒可多选：8 个复选框（不提醒/开始时/5 分/10 分/15 分/30 分/1 小时/1 天），「不提醒」与其余互斥；同一日程会写入多个标准 VALARM，读时全部读回，到点按每个提醒各弹一次通知。设置页「新建日程的默认提醒」同样是多选。
· 写操作前自动备份到 %APPDATA%\DeskCalendar\backups\（.ics 快照），删除日程前还会二次确认，避免误删。
· 新建/修改/删除成功后立即刷新，本地 日程.ics 与 Framagenda 云端同时更新。
· 若云端拒绝写入，可清空用户名/密码切回本地日历继续编辑。

【七、其它小约定】
· 所有「/」两侧不再留空格，例如 不透明度与内容密度、日程条/标题。
· 底部原来那一排操作提示已删除，全部说明集中在本页。
"""
        htext.insert("1.0", HELP)
        htext.config(state="disabled")

        # ---------------- 保存账号 ----------------
        def save_account(w):
            old_cred = (self.cfg.get("username"), self.cfg.get("password"))
            for k, v in vars_.items():
                val = v.get().strip()
                if k == "interval_sec":
                    try:
                        val = max(30, int(val))
                    except Exception:
                        val = 60
                self.cfg[k] = val
            if (self.cfg.get("username"), self.cfg.get("password")) != old_cred:
                self.cfg["writable"] = "unknown"
            save_config(self.cfg)
            log("account saved (username set: %s, interval: %s)" %
                (bool(self.cfg.get("username")), self.cfg.get("interval_sec")))
            w.destroy()
            self.render()
            self.refresh_async()

        show("account")

    def quit(self):
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)


def main():
    ensure_base()
    log("start v4 argv=" + repr(sys.argv[1:]) + " exe=" + os.path.abspath(sys.executable))
    args = [a.lower() for a in sys.argv[1:]]
    if "--selftest" in args:
        res = {"ok": False, "error": ""}
        try:
            selftest()
            res["ok"] = True
        except Exception:
            res["error"] = traceback.format_exc()
        try:
            with open(os.path.join(BASE, "selftest_result.json"), "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return
    if "--writetest" in args:
        res = {"ok": False, "error": ""}
        try:
            writetest()
            res["ok"] = True
        except Exception:
            res["error"] = traceback.format_exc()
        try:
            with open(os.path.join(BASE, "writetest_result.json"), "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return
    if "--autostart-on" in args:
        print(set_autostart(True))
        return
    if "--autostart-off" in args:
        print(set_autostart(False))
        return
    try:
        cfg = load_config()
        ensure_local_ics(cfg)
        if cfg.get("autostart", True):
            set_autostart(True)
        App()
    except Exception:
        log("FATAL: " + traceback.format_exc())
        print("FATAL, see " + LOG)
        raise


if __name__ == "__main__":
    main()
