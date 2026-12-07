# -*- coding: utf-8 -*-
"""目录模板工坊 —— 自定义目录模板 + 批量创建

双击「目录模板工坊.bat」打开界面：左边写模板结构，右边看效果，一键批量建目录。

模板语法（缩进代表层级，两个空格或一个 Tab 都行）：

    {YYYYMM}/           日期片段直接写进名字 → 202612
      {MM}{01..31}/     范围 {01..31} → 1201、1202 … 1231
        1.对标文件/
        2.成品/

    {date}/
      作品{n}/            {n} 按「数量」复制 → 作品1、作品2 …
                          {n:02} → 作品01、作品02（补零）

  · 行尾带 / 的算文件夹，不带的算文件（文件会建成空文件）
  · 以 # 开头的行是注释，会被忽略
  · 日期片段：{YYYY} {YY} {YYYYMM} {YYMM} {YYYYMMDD} {YYMMDD}
             {MMDD} {MM} {DD} {M} {D} {date}
  · 范围：{01..31} / {1-31} / {01~31} / {01至31}
  · 模板存在同目录 templates.json，可随时切换

命令行用法：

    python new_project.py --list
    python new_project.py --date 2026-12-07 --count 3
    python new_project.py --template "月份31天" --date 202612 --dry-run
    python new_project.py --import "D:\\视频项目\\261117" --save-as "九段结构"
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

APP_TITLE = "目录模板工坊"

# 打包成 exe 后 __file__ 指向临时解压目录，配置必须跟着 exe 走；
# 源码放在 src\ 里时，配置要与同级的 exe 共用一份，而不是自己另生一份
FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    SCRIPT_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _here = os.path.dirname(os.path.abspath(__file__))
    _parent = os.path.dirname(_here)
    SCRIPT_DIR = _parent if os.path.exists(os.path.join(_parent, "templates.json")) else _here
TEMPLATES_FILE = os.path.join(SCRIPT_DIR, "templates.json")
LOG_FILE = os.path.join(SCRIPT_DIR, "运行日志.txt")
# 默认根目录：用户主目录，界面上可改，改完会记住
DEFAULT_ROOT = os.path.expanduser("~")

DATE_TOKEN = "{date}"
INDEX_TOKEN = "{n}"
# 序号：{n} 或补零写法 {n:02} / {n:3}
INDEX_RE = re.compile(r"\{n(?::(\d+))?\}")

INVALID_CHARS = r'[\\/:*?"<>|]'

DEFAULT_TEMPLATE_NAME = "视频作品(9段)"
DEFAULT_TEMPLATE_TEXT = """# 行尾带 / 是文件夹，不带是空文件；{date}=日期，{n}=序号
{date}/
  作品{n}/
    1.对标文件/
    2.文案/
      2.文案改写-脚本.md
    3.音频字幕/
    4.导出音频/
    5.导出静帧/
    6.ai素材/
      AI提示词.txt
    7.其他素材/
    8.临时导出/
    9.成品/
"""


# ------------------------------------------------------------------ 基础工具

def today_name() -> str:
    return dt.date.today().strftime("%y%m%d")


# 日期格式预设：直接写 YYYY / YY / MM / DD，不用记 strftime
DATE_FORMATS = [
    "YYMMDD",
    "YYYYMMDD",
    "YYYY-MM-DD",
    "YY-MM-DD",
    "YYYY.MM.DD",
    "YYYY年MM月DD日",
    "MMDD",
]


def format_date(pattern: str, d: dt.date | None = None) -> str:
    """把 YYYY-MM-DD 这种格式串换成真实日期，例如 2026-12-07"""
    d = d or dt.date.today()
    p = (pattern or "").strip().upper()
    if not p:
        p = "YYMMDD"
    p = p.replace("YYYY", f"{d.year:04d}")
    p = p.replace("YY", f"{d.year % 100:02d}")
    p = p.replace("MM", f"{d.month:02d}")
    p = p.replace("DD", f"{d.day:02d}")
    p = p.replace("M", str(d.month)).replace("D", str(d.day))
    return p


def sanitize(name: str) -> str:
    return re.sub(INVALID_CHARS, "_", name or "").strip().strip(".")


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def open_folder(path: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


# ------------------------------------------------------------------ 模板存储

def default_store() -> dict:
    return {
        "templates": [{"name": DEFAULT_TEMPLATE_NAME, "text": DEFAULT_TEMPLATE_TEXT, "count": 3}],
        "last_root": DEFAULT_ROOT,
        "last_template": DEFAULT_TEMPLATE_NAME,
    }


def load_store() -> dict:
    data = None
    if os.path.exists(TEMPLATES_FILE):
        try:
            with open(TEMPLATES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = None
    if not isinstance(data, dict) or not data.get("templates"):
        data = default_store()
        save_store(data)
    data.setdefault("last_root", DEFAULT_ROOT)
    data.setdefault("last_template", data["templates"][0]["name"])
    for t in data["templates"]:
        t.setdefault("count", 3)
    return data


def save_store(data: dict) -> None:
    try:
        with open(TEMPLATES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"保存模板失败：{e}")


def get_template(store: dict, name: str | None) -> dict:
    tpls = store["templates"]
    if name:
        for t in tpls:
            if t["name"] == name:
                return t
    return tpls[0]


# ------------------------------------------------------------------ 结构解析

class Node:
    __slots__ = ("name", "is_dir", "children", "depth")

    def __init__(self, name: str, is_dir: bool, depth: int):
        self.name = name
        self.is_dir = is_dir
        self.children: list["Node"] = []
        self.depth = depth


def parse_structure(text: str) -> list[Node]:
    """缩进文本 -> 节点树"""
    roots: list[Node] = []
    stack: list[Node] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        if raw.lstrip().startswith("#"):
            continue
        line = raw.expandtabs(2)
        indent = len(line) - len(line.lstrip(" "))
        body = line.strip()
        is_dir = body.endswith("/") or body.endswith("\\")
        name = body.rstrip("/\\").strip()
        if not name:
            continue
        depth = max(1, indent // 2 + 1)
        node = Node(name, is_dir, depth)
        while stack and stack[-1].depth >= depth:
            stack.pop()
        if stack:
            stack[-1].children.append(node)
        else:
            roots.append(node)
        stack.append(node)
    # 有子节点的必然是目录
    def fix(n: Node):
        if n.children:
            n.is_dir = True
        for c in n.children:
            fix(c)
    for r in roots:
        fix(r)
    return roots


def has_token(nodes: list[Node], token: str) -> bool:
    for n in nodes:
        if token in n.name or has_token(n.children, token):
            return True
    return False


def has_index(name: str) -> bool:
    return INDEX_RE.search(name) is not None


def render_index(text: str, n: int) -> str:
    def repl(m):
        w = m.group(1)
        return str(n).zfill(int(w)) if w else str(n)

    return INDEX_RE.sub(repl, text)


def min_index_depth(nodes: list[Node], depth: int = 1) -> int | None:
    """带 {n} 的节点里最浅的那层深度，决定哪一块被复制"""
    found = []
    if any(has_index(n.name) for n in nodes):
        found.append(depth)
    for n in nodes:
        d = min_index_depth(n.children, depth + 1)
        if d is not None:
            found.append(d)
    return min(found) if found else None


# 范围语法：{01..31}、{1-31}、{01~31}、{01至31}
RANGE_RE = re.compile(r"\{(\d+)\s*(?:\.\.|-|~|至)\s*(\d+)\}")
# 日期片段：{YYYY} {YY} {YYYYMM} {YYMM} {YYYYMMDD} {YYMMDD} {MMDD} {MM} {DD} {M} {D} {date}
TOKEN_RE = re.compile(r"\{([A-Za-z]+)\}")


def _mk_date(y: int, m: int, d: int) -> dt.date | None:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def parse_date(text: str) -> dt.date | None:
    """从「日期」框里的文字反推是哪一天，推不出就返回 None（按今天算）

    认：20261207 / 261207 / 202612 / 2612 / 2026-12-07 / 26-12-07
        2026.12.07 / 2026年12月07日 / 12-07 / 12月7日
    """
    t = re.sub(r"\s+", "", (text or ""))
    if not t:
        return None
    today = dt.date.today()

    if t.isdigit():
        n = len(t)
        if n == 8:
            return _mk_date(int(t[:4]), int(t[4:6]), int(t[6:8]))
        if n == 6:
            y4 = int(t[:4])
            if 1900 <= y4 <= 2100:          # 202612 → 2026-12-01
                return _mk_date(y4, int(t[4:6]), 1)
            return _mk_date(2000 + int(t[:2]), int(t[2:4]), int(t[4:6]))  # 261207
        if n == 4:
            a, b = int(t[:2]), int(t[2:])
            if 1 <= a <= 12 and 1 <= b <= 31:   # 1201 → 12 月 1 日
                return _mk_date(today.year, a, b)
            if 1 <= b <= 12:                     # 2612 → 2026 年 12 月
                return _mk_date(2000 + a, b, 1)
        return None

    m = re.fullmatch(r"(\d{4})[-./_年](\d{1,2})[-./_月](\d{1,2})日?", t)
    if m:
        return _mk_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{2})[-./_](\d{2})[-./_](\d{2})", t)
    if m:
        return _mk_date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{4})[-./_年](\d{1,2})月?", t)
    if m:
        return _mk_date(int(m.group(1)), int(m.group(2)), 1)
    m = re.fullmatch(r"(\d{1,2})[-./_月](\d{1,2})日?", t)
    if m:
        return _mk_date(today.year, int(m.group(1)), int(m.group(2)))
    return None


def token_value(key: str, d: dt.date, date_name: str) -> str | None:
    table = {
        "date": date_name,
        "YYYY": f"{d.year:04d}",
        "YY": f"{d.year % 100:02d}",
        "YYYYMM": f"{d.year:04d}{d.month:02d}",
        "YYMM": f"{d.year % 100:02d}{d.month:02d}",
        "YYYYMMDD": f"{d.year:04d}{d.month:02d}{d.day:02d}",
        "YYMMDD": f"{d.year % 100:02d}{d.month:02d}{d.day:02d}",
        "MMDD": f"{d.month:02d}{d.day:02d}",
        "MM": f"{d.month:02d}",
        "DD": f"{d.day:02d}",
        "M": str(d.month),
        "D": str(d.day),
    }
    return table.get(key)


DATE_KEYS = {"YYYY", "YY", "YYYYMM", "YYMM", "YYYYMMDD", "YYMMDD", "MMDD", "MM", "DD", "M", "D"}


def uses_date_token(nodes: list[Node]) -> bool:
    """模板里有没有用到 {YYYY}/{MMDD} 这类日期片段"""
    for n in nodes:
        for m in TOKEN_RE.finditer(n.name):
            if m.group(1) in DATE_KEYS:
                return True
        if uses_date_token(n.children):
            return True
    return False


def render_text(text: str, d: dt.date, date_name: str, n: int) -> str:
    def repl(m):
        v = token_value(m.group(1), d, date_name)
        return v if v is not None else m.group(0)

    out = TOKEN_RE.sub(repl, text)
    return render_index(out, n)


def render_name(name: str, d: dt.date, date_name: str, n: int) -> str:
    return sanitize(render_text(name, d, date_name, n))


def range_values(name: str) -> tuple[re.Match, list[str]] | None:
    m = RANGE_RE.search(name)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    width = max(len(m.group(1)), len(m.group(2)))
    step = 1 if b >= a else -1
    vals = [str(v).zfill(width) for v in range(a, b + step, step)]
    return m, vals


def expand(nodes: list[Node], date_name: str, count: int, start: int) -> list:
    """把模板展开成 (name, is_dir, children) 虚拟树

    {n}      -> 按 数量/起始编号 复制
    {01..31} -> 按范围复制，节点名里的这段换成每一个值
    """
    d = parse_date(date_name) or dt.date.today()
    idx_depth = min_index_depth(nodes)

    def rec(src: list[Node], n: int, depth: int):
        out = []
        for nd in src:
            rng = range_values(nd.name)
            if rng:
                m, vals = rng
                for v in vals:
                    nm = nd.name[:m.start()] + v + nd.name[m.end():]
                    kids = rec(nd.children, n, depth + 1)
                    out.append((render_name(nm, d, date_name, n), True, kids))
                continue
            if idx_depth is not None and depth == idx_depth and has_index(nd.name):
                for i in range(start, start + count):
                    kids = rec(nd.children, i, depth + 1)
                    out.append((render_name(nd.name, d, date_name, i), True, kids))
                continue
            kids = rec(nd.children, n, depth + 1) if nd.children else []
            out.append((render_name(nd.name, d, date_name, n), nd.is_dir or bool(kids), kids))
        return out

    return rec(nodes, start, 1)


def tree_lines(vnodes: list, prefix: str = "", out: list | None = None) -> list[str]:
    out = [] if out is None else out
    for i, (name, is_dir, kids) in enumerate(vnodes):
        last = i == len(vnodes) - 1
        out.append(prefix + ("└── " if last else "├── ") + name + ("/" if is_dir else ""))
        if kids:
            tree_lines(kids, prefix + ("    " if last else "│   "), out)
    return out


def count_nodes(vnodes: list) -> tuple[int, int]:
    dirs = files = 0
    for _name, is_dir, kids in vnodes:
        if is_dir:
            dirs += 1
        else:
            files += 1
        d, f = count_nodes(kids)
        dirs += d
        files += f
    return dirs, files


def index_parent_path(nodes: list[Node], date: str, n: int) -> list[str]:
    """带 {n} 的节点所在的父路径（相对根目录），用于自动接续时定位扫描目录"""
    d = min_index_depth(nodes)
    if d is None:
        return []

    def find(src: list[Node], depth: int, acc: list[str]):
        for nd in src:
            if depth == d and has_index(nd.name):
                return acc
            r = find(nd.children, depth + 1, acc + [nd.name])
            if r is not None:
                return r
        return None

    p = find(nodes, 1, [])
    dd = parse_date(date) or dt.date.today()
    return [render_name(x, dd, date, n) for x in (p or [])]


def repeat_prefix(nodes: list[Node]) -> str | None:
    d = min_index_depth(nodes)
    if d is None:
        return None

    def find(src, depth):
        for n in src:
            if depth == d and has_index(n.name):
                m = INDEX_RE.search(n.name)
                return n.name[:m.start()] if m else n.name
            r = find(n.children, depth + 1)
            if r is not None:
                return r
        return None

    prefix = find(nodes, 1)
    if not prefix:
        return None
    # 前缀里可能带日期片段，渲染成真实文字再去扫描目录
    dd = parse_date(today_name()) or dt.date.today()
    return render_text(prefix, dd, today_name(), 1)


def next_index(base: str, prefix: str | None) -> int:
    if not prefix or not base or not os.path.isdir(base):
        return 1
    pat = re.compile(re.escape(prefix) + r"(\d+)$")
    found = []
    for entry in os.listdir(base):
        m = pat.match(entry)
        if m and os.path.isdir(os.path.join(base, entry)):
            found.append(int(m.group(1)))
    return (max(found) + 1) if found else 1


def create_tree(vnodes: list, path: str) -> tuple[int, int]:
    dirs = files = 0
    for name, is_dir, kids in vnodes:
        target = os.path.join(path, name)
        if is_dir:
            if not os.path.isdir(target):
                os.makedirs(target, exist_ok=True)
                dirs += 1
            d, f = create_tree(kids, target)
            dirs += d
            files += f
        else:
            parent = os.path.dirname(target)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent, exist_ok=True)
                dirs += 1
            if not os.path.exists(target):
                with open(target, "w", encoding="utf-8"):
                    pass
                files += 1
    return dirs, files


# ------------------------------------------------------------------ 从现有文件夹生成模板

def folder_to_template(path: str, max_depth: int = 6,
                       include_files: bool = False, dedupe: bool = True) -> str:
    """把一个真实文件夹读成缩进模板文本

    include_files=False 时只取目录骨架（推荐，不会把素材文件名带进来）
    dedupe=True 时 作品1/作品2/作品3 这种同前缀重复目录只保留第一个
    """
    lines: list[str] = []

    def walk(cur: str, depth: int):
        if depth > max_depth:
            return
        try:
            entries = sorted(os.listdir(cur), key=natural_key)
        except Exception:
            return
        seen_prefix: set[str] = set()
        for e in entries:
            if e.startswith(".") or e.startswith("~$"):
                continue
            full = os.path.join(cur, e)
            pad = "  " * depth
            if os.path.isdir(full):
                if dedupe:
                    m = re.fullmatch(r"(.*?)(\d+)", e)
                    if m and m.group(1):
                        if m.group(1) in seen_prefix:
                            continue
                        seen_prefix.add(m.group(1))
                lines.append(f"{pad}{e}/")
                walk(full, depth + 1)
            elif include_files:
                lines.append(f"{pad}{e}")

    walk(path, 0)
    return "\n".join(lines) + "\n"


def wrap_date_layer(text: str, folder_name: str) -> str:
    """导入的文件夹本身叫 261117 这种日期名时，自动套一层 {date}/"""
    if re.fullmatch(r"\d{6}", folder_name) and text.strip():
        body = "\n".join(("  " + ln) if ln.strip() else ln for ln in text.rstrip("\n").splitlines())
        return f"{DATE_TOKEN}/\n{body}\n"
    return text


def auto_tokenize(text: str) -> str:
    """把 261117 换成 {date}，作品1 换成 作品{n}，作品01 换成 作品{n:02}"""
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        name = stripped.rstrip("/")
        pad = line[: len(line) - len(line.lstrip(" "))]
        suffix = "/" if stripped.endswith("/") else ""
        if name.isdigit() and len(name) == 6:
            line = f"{pad}{DATE_TOKEN}{suffix}"
        elif re.fullmatch(r"\D+\d+", name):
            digits = re.search(r"(\d+)$", name).group(1)
            head = name[: len(name) - len(digits)]
            if len(digits) > 1 and digits.startswith("0"):
                tok = "{n:0" + str(len(digits)) + "}"
            else:
                tok = INDEX_TOKEN
            line = f"{pad}{head}{tok}{suffix}"
        out.append(line)
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ 图形界面

def run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    store = load_store()

    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("1000x810")
    root.minsize(900, 700)

    font_ui = ("Microsoft YaHei UI", 10)
    font_small = ("Microsoft YaHei UI", 9)
    font_edit = ("Microsoft YaHei UI", 10)
    font_mono = ("Consolas", 10)

    style = ttk.Style()
    try:
        style.theme_use("vista")
    except Exception:
        pass
    style.configure("TLabel", font=font_ui)
    style.configure("TButton", font=font_ui)
    style.configure("TCheckbutton", font=font_ui)
    style.configure("TRadiobutton", font=font_ui)
    style.configure("TNotebook.Tab", font=font_ui)
    style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"))

    outer = ttk.Frame(root, padding=12)
    outer.pack(fill="both", expand=True)
    outer.columnconfigure(0, weight=1)
    outer.rowconfigure(1, weight=1)

    # ---------------- 第一行：模板选择
    bar = ttk.Frame(outer)
    bar.grid(row=0, column=0, sticky="we", pady=(0, 8))
    ttk.Label(bar, text="模板").pack(side="left")
    var_tpl = tk.StringVar()
    cmb = ttk.Combobox(bar, textvariable=var_tpl, state="readonly", width=26, font=font_ui)
    cmb.pack(side="left", padx=(8, 10))

    ttk.Button(bar, text="保存模板", width=10, command=lambda: on_save(True)).pack(side="left")
    ttk.Button(bar, text="另存为", width=8, command=lambda: on_save_as()).pack(side="left", padx=6)
    ttk.Button(bar, text="新建空白", width=9, command=lambda: on_new_blank()).pack(side="left")
    ttk.Button(bar, text="删除", width=7, command=lambda: on_delete()).pack(side="left", padx=6)
    ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=8)
    ttk.Button(bar, text="从文件夹导入模板", command=lambda: on_import()).pack(side="left")
    ttk.Button(bar, text="语法帮助", width=9, command=lambda: show_help()).pack(side="right")

    # ---------------- 中间：编辑器 + 预览
    pane = ttk.PanedWindow(outer, orient="horizontal")
    pane.grid(row=1, column=0, sticky="nsew")

    left = ttk.LabelFrame(pane, text=" 模板结构（缩进=层级，/ 结尾=文件夹，支持 {YYYYMM}、{01..31}） ", padding=8)
    pane.add(left, weight=3)
    left.rowconfigure(0, weight=1)
    left.columnconfigure(0, weight=1)

    editor = tk.Text(left, font=font_edit, wrap="none", undo=True,
                     relief="solid", bd=1, padx=10, pady=8,
                     tabs=("1c",), spacing1=2, spacing3=2)
    editor.grid(row=0, column=0, sticky="nsew")
    vsb = ttk.Scrollbar(left, orient="vertical", command=editor.yview)
    vsb.grid(row=0, column=1, sticky="ns")
    editor.configure(yscrollcommand=vsb.set)

    right = ttk.LabelFrame(pane, text=" 生成预览 ", padding=8)
    pane.add(right, weight=4)
    right.rowconfigure(0, weight=1)
    right.columnconfigure(0, weight=1)

    preview = tk.Text(right, font=font_mono, wrap="none", relief="solid", bd=1,
                      padx=10, pady=8, bg="#FBFBFB")
    preview.grid(row=0, column=0, sticky="nsew")
    pvsb = ttk.Scrollbar(right, orient="vertical", command=preview.yview)
    pvsb.grid(row=0, column=1, sticky="ns")
    preview.configure(yscrollcommand=pvsb.set)

    # ---------------- 第三行：参数
    params = ttk.LabelFrame(outer, text=" 生成参数 ", padding=10)
    params.grid(row=2, column=0, sticky="we", pady=(10, 0))
    params.columnconfigure(1, weight=1)

    ttk.Label(params, text="根目录").grid(row=0, column=0, sticky="w")
    var_root = tk.StringVar(value=store.get("last_root", DEFAULT_ROOT))
    ttk.Entry(params, textvariable=var_root, font=font_ui).grid(row=0, column=1, sticky="we", padx=8)

    def pick_root():
        d = filedialog.askdirectory(initialdir=var_root.get() or DEFAULT_ROOT)
        if d:
            var_root.set(os.path.normpath(d))

    ttk.Button(params, text="浏览", width=6, command=pick_root).grid(row=0, column=2)

    var_dfmt = tk.StringVar(value=str(store.get("date_format", "YYMMDD")))
    var_date = tk.StringVar(value=sanitize(format_date(var_dfmt.get())) or today_name())

    def apply_date_format(*_):
        var_date.set(sanitize(format_date(var_dfmt.get())) or today_name())

    ttk.Label(params, text="日期").grid(row=1, column=0, sticky="w", pady=(8, 0))
    ttk.Entry(params, textvariable=var_date, font=font_ui).grid(
        row=1, column=1, sticky="we", padx=8, pady=(8, 0))
    ttk.Button(params, text="今天", width=6, command=apply_date_format).grid(row=1, column=2, pady=(8, 0))

    ttk.Label(params, text="日期格式").grid(row=2, column=0, sticky="w", pady=(8, 0))
    cmb_dfmt = ttk.Combobox(params, textvariable=var_dfmt, values=DATE_FORMATS, font=font_ui)
    cmb_dfmt.grid(row=2, column=1, sticky="we", padx=8, pady=(8, 0))
    ttk.Label(params, text="YY=年 MM=月 DD=日，可自己敲", font=font_small,
              foreground="#777777").grid(row=2, column=2, sticky="w", pady=(8, 0))
    cmb_dfmt.bind("<<ComboboxSelected>>", apply_date_format)
    cmb_dfmt.bind("<Return>", apply_date_format)
    cmb_dfmt.bind("<FocusOut>", apply_date_format)

    ttk.Label(params, text="数量").grid(row=3, column=0, sticky="w", pady=(8, 0))
    var_count = tk.StringVar(value="3")
    spn_count = ttk.Spinbox(params, from_=1, to=99, textvariable=var_count, width=6, font=font_ui)
    spn_count.grid(row=3, column=1, sticky="w", padx=8, pady=(8, 0))
    var_auto = tk.BooleanVar(value=True)
    ttk.Checkbutton(params, text="自动接续", variable=var_auto).grid(
        row=3, column=2, sticky="w", pady=(8, 0))

    ttk.Label(params, text="起始编号").grid(row=4, column=0, sticky="w", pady=(8, 0))
    var_start = tk.StringVar(value="1")
    spn_start = ttk.Spinbox(params, from_=0, to=999, textvariable=var_start, width=6, font=font_ui)
    spn_start.grid(row=4, column=1, sticky="w", padx=8, pady=(8, 0))
    var_open = tk.BooleanVar(value=True)
    ttk.Checkbutton(params, text="生成后打开文件夹", variable=var_open).grid(
        row=4, column=2, sticky="w", pady=(8, 0))

    # ---------------- 第四行：状态 + 生成
    bottom = ttk.Frame(outer)
    bottom.grid(row=3, column=0, sticky="we", pady=(10, 0))
    status = ttk.Label(bottom, text="", font=font_small, foreground="#555555")
    status.pack(side="left")
    btn_gen = ttk.Button(bottom, text="批量生成目录", style="Accent.TButton", command=lambda: on_generate())
    btn_gen.pack(side="right")

    # ---------------- 逻辑
    state = {"current": None, "loading": False}

    def refresh_names(select: str | None = None):
        names = [t["name"] for t in store["templates"]]
        cmb["values"] = names
        want = select if select in names else (state["current"] if state["current"] in names else names[0])
        var_tpl.set(want)
        state["current"] = want

    def load_template(name: str):
        tpl = get_template(store, name)
        state["loading"] = True
        editor.delete("1.0", "end")
        editor.insert("1.0", tpl.get("text", ""))
        state["loading"] = False
        state["current"] = tpl["name"]
        store["last_template"] = tpl["name"]
        var_tpl.set(tpl["name"])
        var_count.set(str(tpl.get("count", 3)))
        update_preview()

    def current_text() -> str:
        return editor.get("1.0", "end-1c")

    def on_save(notify: bool = True):
        # 始终存回「当前正在编辑的那个模板」，避免切换下拉框时写错对象
        name = state["current"]
        tpl = next((t for t in store["templates"] if t["name"] == name), None)
        if tpl is None:
            on_save_as()
            return
        tpl["text"] = current_text()
        try:
            tpl["count"] = max(1, min(99, int(var_count.get())))
        except ValueError:
            pass
        store["last_template"] = name
        save_store(store)
        if notify:
            set_status(f"已保存模板「{name}」")

    def on_save_as():
        name = simpledialog.askstring(APP_TITLE, "新模板名称：", initialvalue=(var_tpl.get() or "") + " 副本")
        if not name or not name.strip():
            return
        name = name.strip()
        try:
            cnt = max(1, min(99, int(var_count.get())))
        except ValueError:
            cnt = 3
        existing = next((t for t in store["templates"] if t["name"] == name), None)
        if existing is not None:
            if not messagebox.askyesno(APP_TITLE, f"模板「{name}」已存在，用当前内容覆盖吗？"):
                return
            existing["text"] = current_text()
            existing["count"] = cnt
        else:
            store["templates"].append({"name": name, "text": current_text(), "count": cnt})
        store["last_template"] = name
        save_store(store)
        refresh_names(name)
        load_template(name)
        set_status(f"已保存模板「{name}」")

    def on_new_blank():
        name = simpledialog.askstring(APP_TITLE, "新模板名称：", initialvalue="新模板")
        if not name or not name.strip():
            return
        name = name.strip()
        if any(t["name"] == name for t in store["templates"]):
            messagebox.showwarning(APP_TITLE, f"模板「{name}」已存在，换个名字或用「另存为」。")
            return
        store["templates"].append({"name": name, "text": f"{DATE_TOKEN}/\n  ", "count": 3})
        save_store(store)
        refresh_names(name)
        load_template(name)
        editor.focus_set()
        set_status("输入结构：缩进表示层级，行尾加 / 表示文件夹")

    def on_delete():
        name = var_tpl.get()
        if len(store["templates"]) <= 1:
            messagebox.showwarning(APP_TITLE, "至少保留一个模板。")
            return
        if not messagebox.askyesno(APP_TITLE, f"确定删除模板「{name}」吗？"):
            return
        store["templates"] = [t for t in store["templates"] if t["name"] != name]
        store["last_template"] = store["templates"][0]["name"]
        save_store(store)
        refresh_names()
        load_template(var_tpl.get())
        set_status(f"已删除「{name}」")

    def on_import():
        d = filedialog.askdirectory(title="选一个已有的文件夹，把它变成模板")
        if not d:
            return
        d = os.path.normpath(d)
        mode = messagebox.askyesnocancel(
            APP_TITLE,
            "导入方式：\n\n"
            "【是】只导入文件夹骨架（推荐，不会把素材文件名带进来）\n"
            "【否】连文件名一起导入（素材多的时候会很长）\n"
            "【取消】放弃")
        if mode is None:
            return
        text = folder_to_template(d, include_files=not mode)
        if not text.strip():
            messagebox.showwarning(APP_TITLE, "这个文件夹是空的，没什么可导入。")
            return
        base_name = os.path.basename(d)
        text = wrap_date_layer(text, base_name)
        if messagebox.askyesno(APP_TITLE, "要不要把名字换成变量？\n\n  261117 → {date}\n  作品1 → 作品{n}\n\n"
                                          "换掉以后才能按日期、按数量复用；不换就是死结构。"):
            text = auto_tokenize(text)
        name = simpledialog.askstring(APP_TITLE, "存成哪个模板名？", initialvalue=base_name)
        if not name or not name.strip():
            return
        name = name.strip()
        idx = next((i for i, t in enumerate(store["templates"]) if t["name"] == name), None)
        if idx is not None:
            if not messagebox.askyesno(APP_TITLE, f"模板「{name}」已存在，覆盖吗？"):
                return
            store["templates"][idx]["text"] = text
        else:
            store["templates"].append({"name": name, "text": text, "count": 3})
        save_store(store)
        refresh_names(name)
        load_template(name)
        set_status(f"已从「{base_name}」导入模板「{name}」")

    def set_status(msg: str):
        status.configure(text=msg)

    def show_help():
        messagebox.showinfo(
            "模板语法",
            "【结构】用缩进表示层级，两个空格或一个 Tab 都可以。\n"
            "  行尾带 /     → 建文件夹\n"
            "  行尾不带 /   → 建一个空文件（.md、.txt 这类）\n"
            "  # 开头       → 注释，不会创建\n\n"
            "【日期片段】直接写进名字里，按「日期」框那天算\n"
            "  {YYYY}      2026       {YY}     26\n"
            "  {YYYYMM}    202612     {YYMM}   2612\n"
            "  {YYYYMMDD}  20261207   {YYMMDD} 261207\n"
            "  {MMDD}      1207       {MM}     12     {DD} 07\n"
            "  {M}、{D}    月、日不补零\n"
            "  {date}      整个日期文件夹名（跟日期格式走）\n\n"
            "【序号】{n} 按「数量」复制：作品{n} → 作品1、作品2……\n"
            "  想补零就写 {n:02} → 作品01、作品02；{n:3} → 001\n\n"
            "【范围】{01..31} 按范围复制，名字里这一段换成每个值\n"
            "  {01..31} 得 01、02…31（补零）\n"
            "  {1-31}   得 1、2…31（不补零）\n"
            "  也认 {01~31}、{01至31}\n"
            "  带范围的那一行一定建成文件夹，不用加 /\n\n"
            "【例：202612 里建 1201…1231】\n"
            "{YYYYMM}/\n"
            "  {MM}{01..31}/\n"
            "    1.对标文件/\n"
            "    2.成品/\n\n"
            "日期框填 2026-12-07（或 202612），就生成\n"
            "202612/1201 … 202612/1231，每个里面带同样的子目录。\n")

    def current_params():
        root_dir = os.path.normpath(var_root.get().strip()) if var_root.get().strip() else ""
        date = sanitize(var_date.get()) or today_name()
        try:
            count = max(1, min(99, int(var_count.get())))
        except ValueError:
            count = 3
        nodes = parse_structure(current_text())
        if var_auto.get():
            try:
                probe = max(0, int(var_start.get()))
            except ValueError:
                probe = 1
            scan = os.path.join(root_dir, *index_parent_path(nodes, date, probe)) if root_dir else ""
            start = next_index(scan, repeat_prefix(nodes))
        else:
            try:
                start = max(0, int(var_start.get()))
            except ValueError:
                start = 1
        return root_dir, date, nodes, root_dir, start, count

    def update_preview(*_):
        if state["loading"]:
            return
        try:
            root_dir, date, nodes, base, start, count = current_params()
        except Exception as e:
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("end", f"参数有误：{e}")
            preview.configure(state="disabled")
            return
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        if not nodes:
            preview.insert("end", "（模板是空的，先在上面写点结构）")
            preview.configure(state="disabled")
            set_status("")
            return
        vnodes = expand(nodes, date, count, start)
        dirc, filec = count_nodes(vnodes)
        repeat = min_index_depth(nodes) is not None
        preview.insert("end", base + "\n")
        for line in tree_lines(vnodes):
            preview.insert("end", line + "\n")
        preview.configure(state="disabled")
        tip = f"{dirc} 个目录 / {filec} 个空文件"
        if repeat:
            tip += f"，复制 {count} 份（{start} ~ {start + count - 1}）"
        else:
            tip += "，模板里没有 {n}，只创建一份"
        if uses_date_token(nodes) and parse_date(date) is None:
            tip += "｜日期框不是日期，日期片段按今天算"
        set_status(tip)

    def on_generate():
        root_dir, date, nodes, base, start, count = current_params()
        if not nodes:
            messagebox.showwarning(APP_TITLE, "模板是空的，先写点结构。")
            return
        if not root_dir:
            messagebox.showwarning(APP_TITLE, "请先填写根目录。")
            return
        if not os.path.isdir(root_dir):
            if not messagebox.askyesno(APP_TITLE, f"根目录不存在：\n{root_dir}\n\n要新建吗？"):
                return
            try:
                os.makedirs(root_dir, exist_ok=True)
            except Exception as e:
                messagebox.showerror(APP_TITLE, f"建根目录失败：\n{e}")
                return
        on_save(notify=False)
        store["last_root"] = root_dir
        store["date_format"] = var_dfmt.get().strip() or "YYMMDD"
        save_store(store)
        try:
            vnodes = expand(nodes, date, count, start)
            total_dirs, total_files = count_nodes(vnodes)
            if total_dirs + total_files > 800:
                if not messagebox.askyesno(
                        APP_TITLE, f"这次要建 {total_dirs} 个目录、{total_files} 个文件，\n数量有点多，确定继续吗？"):
                    return
            if not os.path.isdir(base):
                os.makedirs(base, exist_ok=True)
            dirs, files = create_tree(vnodes, base)
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"创建失败：\n{e}")
            return
        messagebox.showinfo(APP_TITLE, f"完成：{base}\n\n新建目录 {dirs} 个，空文件 {files} 个")
        if var_open.get():
            open_folder(base)
        update_preview()

    # 编辑器：Tab 插入两空格
    def on_tab(event):
        editor.insert("insert", "  ")
        return "break"

    editor.bind("<Tab>", on_tab)
    editor.bind("<KeyRelease>", lambda e: update_preview())
    editor.bind("<Control-s>", lambda e: (on_save(), "break")[1])

    cmb.bind("<<ComboboxSelected>>", lambda e: (on_save(notify=False), load_template(var_tpl.get())))
    for v in (var_root, var_date, var_count, var_start):
        v.trace_add("write", lambda *_: update_preview())
    var_auto.trace_add("write", lambda *_: (
        spn_start.configure(state="disabled" if var_auto.get() else "normal"), update_preview()))
    spn_start.configure(state="disabled" if var_auto.get() else "normal")
    root.bind("<Return>", lambda e: None)

    refresh_names(store.get("last_template"))
    load_template(var_tpl.get())

    def on_close():
        store["date_format"] = var_dfmt.get().strip() or "YYMMDD"
        store["last_root"] = os.path.normpath(var_root.get().strip()) if var_root.get().strip() else store.get("last_root")
        on_save(notify=False)
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()
    return 0


# ------------------------------------------------------------------ 命令行

def run_cli(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="按模板批量创建目录")
    ap.add_argument("--root", default=None, help=f"根目录，默认用上次的或 {DEFAULT_ROOT}")
    ap.add_argument("--date", default=None, help="直接指定日期文件夹名（会覆盖格式）")
    ap.add_argument("--date-format", default=None,
                    help="日期格式，如 YYYY-MM-DD / YYYYMMDD / YYMMDD，默认用上次的")
    ap.add_argument("--count", type=int, default=None, help="生成数量")
    ap.add_argument("--start", type=int, default=None, help="起始编号，默认自动接续")
    ap.add_argument("--template", default=None, help="模板名，默认用上次使用的")
    ap.add_argument("--list", action="store_true", help="列出所有模板")
    ap.add_argument("--import", dest="import_dir", default=None, help="从已有文件夹导入模板")
    ap.add_argument("--save-as", default=None, help="导入时保存的模板名")
    ap.add_argument("--tokenize", action="store_true", help="导入时自动替换成 {date}/{n}")
    ap.add_argument("--with-files", action="store_true", help="导入时连文件名一起导入")
    ap.add_argument("--dry-run", action="store_true", help="只打印结构，不创建")
    args = ap.parse_args(argv)

    store = load_store()

    if args.list:
        for t in store["templates"]:
            print(f"- {t['name']}  （默认数量 {t.get('count', 3)}）")
        return 0

    if args.import_dir:
        src = os.path.normpath(args.import_dir)
        if not os.path.isdir(src):
            print(f"文件夹不存在：{src}")
            return 1
        text = folder_to_template(src, include_files=args.with_files)
        text = wrap_date_layer(text, os.path.basename(src))
        if args.tokenize:
            text = auto_tokenize(text)
        name = args.save_as or os.path.basename(src)
        idx = next((i for i, t in enumerate(store["templates"]) if t["name"] == name), None)
        if idx is None:
            store["templates"].append({"name": name, "text": text, "count": 3})
        else:
            store["templates"][idx]["text"] = text
        store["last_template"] = name
        save_store(store)
        print(text)
        print(f"已保存模板「{name}」-> {TEMPLATES_FILE}")
        return 0

    tpl = get_template(store, args.template or store.get("last_template"))
    root_dir = os.path.normpath(args.root or store.get("last_root", DEFAULT_ROOT))
    fmt = (args.date_format or store.get("date_format") or "YYMMDD").strip()
    if args.date:
        date = sanitize(args.date) or today_name()
    else:
        date = sanitize(format_date(fmt)) or today_name()
    count = args.count if args.count is not None else int(tpl.get("count", 3) or 3)
    count = max(1, count)
    nodes = parse_structure(tpl.get("text", ""))
    if not nodes:
        print("模板是空的。")
        return 1
    base = root_dir
    if args.start is not None:
        start = args.start
    else:
        scan = os.path.join(root_dir, *index_parent_path(nodes, date, 1))
        start = next_index(scan, repeat_prefix(nodes))
    vnodes = expand(nodes, date, count, start)

    print(f"模板：{tpl['name']}")
    print(base)
    for line in tree_lines(vnodes):
        print(line)
    if args.dry_run:
        print("\n[dry-run] 未创建任何内容")
        return 0
    os.makedirs(base, exist_ok=True)
    dirs, files = create_tree(vnodes, base)
    store["last_root"] = root_dir
    store["last_template"] = tpl["name"]
    store["date_format"] = fmt
    save_store(store)
    print(f"\n完成：新建目录 {dirs} 个，空文件 {files} 个")
    return 0


def main() -> int:
    if FROZEN:
        # 无控制台模式下 stdout/stderr 为 None，直接 print 会抛异常
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
    argv = sys.argv[1:]
    if argv:
        return run_cli(argv)
    try:
        return run_gui()
    except Exception:
        import traceback

        detail = traceback.format_exc()
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(detail + "\n")
        except Exception:
            pass
        try:
            import tkinter.messagebox as mb

            mb.showerror(
                APP_TITLE,
                f"启动失败，详细信息已写入：\n{LOG_FILE}\n\n{detail.strip().splitlines()[-1][:200]}",
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
