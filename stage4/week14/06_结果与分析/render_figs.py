# -*- coding: utf-8 -*-
"""把真实 sqlcmd 执行输出按终端样式渲染成 PNG（图 1—图 7）。

这不是屏幕截图，而是对脚本捕获的真实输出的渲染：每条 SQL 都是当场用 sqlcmd 跑出来的，
图内输出与命令行结果逐字一致。本机终端伪控制台不可用（ConPTY 起子进程报 0xD0000008）
时才用这个方式取证；终端可用时可直接运行 show14.ps1 -Fig 1..7 重拍真实画面。

用法（在 06_结果与分析 目录下）：
    python render_figs.py

依赖：Python 3.x + Pillow + 本机 sqlcmd + 运行中的 MSSQL$SQLEXPRESS。
路径全部按本文件位置推导，整个 week14 目录可以整体搬到别的机器上重跑，只需改下面的
SQLCMD / INSTANCE 两个常量。
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent          # 06_结果与分析
BASE = HERE.parent                              # week14
OUT = HERE / "截图"
TMP = Path(tempfile.gettempdir()) / "week14_figs_sql"
OUT.mkdir(parents=True, exist_ok=True)
TMP.mkdir(parents=True, exist_ok=True)

SQLCMD = os.environ.get(
    "SQLCMD_EXE",
    r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE",
)
INSTANCE = os.environ.get("SQL_INSTANCE", r"localhost\SQLEXPRESS")
DATABASE = os.environ.get("SQL_DATABASE", "retail_store")

FONT = "C:/Windows/Fonts/simsun.ttc"
FONT_B = "C:/Windows/Fonts/simhei.ttf"
SIZE = 16
LH = 23
PAD = 20


def dw(s: str) -> int:
    """显示宽度：中文/全角按 2 个字符宽"""
    n = 0
    for ch in s:
        n += 2 if ord(ch) > 0x2E7F else 1
    return n


def pad(s: str, width: int) -> str:
    return s + " " * max(0, width - dw(s))


COL = {
    "banner": (58, 214, 214),
    "sub": (120, 126, 132),
    "label": (232, 197, 71),
    "sql": (230, 230, 230),
    "sep": (90, 96, 102),
    "out": (76, 208, 125),
    "foot": (128, 134, 140),
    "warn": (232, 96, 96),
}


def run_sql(path: Path):
    sql = "\n".join(l for l in path.read_text(encoding="utf-8").splitlines()
                    if not l.strip().startswith("--") and l.strip())
    tmp = TMP / ("r_" + path.stem + ".sql")
    tmp.write_text(sql, encoding="utf-8-sig")
    r = subprocess.run([SQLCMD, "-S", INSTANCE, "-E", "-d", DATABASE,
                        "-i", str(tmp), "-W", "-s", "|", "-f", "65001"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    txt = (r.stdout or "") + (r.stderr or "")
    return sql, txt.rstrip("\n"), r.returncode


def block(label, path, tip=None):
    sql, out, rc = run_sql(path)
    rows = []
    rows.append(("", "label", f"[{label}]" if not tip else f"[{label}]   {tip}"))
    for l in sql.splitlines():
        rows.append(("   " + l, "sql", None))
    rows.append(("   实际执行输出 -------------------------------------", "sep", None))
    for l in out.splitlines():
        rows.append(("   " + l, "out", None))
    rows.append((f"   [sqlcmd 退出码: {rc}]", "foot", None))
    return rows


def batch_table(folder: Path, prefix: str):
    rows = []
    rows.append(("", "label", f"[{folder.name} 批量执行]"))
    rows.append((pad("QID", 8) + pad("RC", 8) + pad("ROWS", 10) + "VERDICT", "sep", None))
    rows.append(("-" * 58, "sep", None))
    for f in sorted(folder.glob(f"{prefix}_q*.sql")):
        qid = f.stem.split("_")[-1].upper()
        sql, out, rc = run_sql(f)
        m = re.findall(r"\((\d+) 行受影响\)", out)
        n = m[-1] if m else "?"
        rows.append((pad(qid, 8) + pad(str(rc), 8) + pad(n, 10), "out", None))
    return rows


FIGS = [
    ("图1_首轮批量执行汇总.png", "第14周 自然语言转SQL | 首轮 prompt_v1 的 14 条 SQL 批量真实执行",
     r"retail_store @ localhost\SQLEXPRESS   |   04_首轮SQL\round1_q01..q14.sql",
     lambda: batch_table(BASE / "04_首轮SQL", "round1") + [
         ("", "sep", None),
         ("可执行 14/14   结果正确 6/14（Q01 Q02 Q04 Q08 Q09 Q12）", "warn", None),
         ("错误 8 题：Q03 日期边界 · Q05/Q06/Q07/Q10 统计口径 · Q11 缺补0 · Q13 基准日 · Q14 连接方式", "warn", None),
     ]),

    ("图2_首轮Q03日期边界.png", "首轮 Q03：datetime 与日期常量等值比较 -> 0 行",
     "应为 6 行 / 合计 85.00；order_time 是 datetime，'2026-09-15' 被截断成 00:00:00",
     lambda: block("首轮 Q03  2026-09-15 当天订单", BASE / "04_首轮SQL" / "round1_q03.sql")),

    ("图3_首轮Q05口径错误.png", "首轮 Q05：未过滤已支付，销售额被退款单抬高",
     "合计 159.50（应 141.00）；饮料 84.00（应 70.00）、食品 64.50（应 60.00）",
     lambda: block("首轮 Q05  按类别统计销售额", BASE / "04_首轮SQL" / "round1_q05.sql")),

    ("图4_二轮Q05口径修正.png", "第二轮 Q05：补上成交口径，销售额回到 141.00",
     "只多了 WHERE o.order_status = '已支付' 一行",
     lambda: block("二轮 Q05  按类别统计销售额", BASE / "05_第二轮SQL" / "round2_q05.sql")),

    ("图5_二轮Q11补0.png", "第二轮 Q11：递归 CTE 造日历 + LEFT JOIN 补 0",
     "6 行齐全，09-11 / 09-13 无成交补 0，合计 151.50（主表口径）",
     lambda: block("二轮 Q11  2026-09-10 至 09-15 日销", BASE / "05_第二轮SQL" / "round2_q11.sql")),

    ("图6_二轮Q12对账.png", "第二轮 Q12：主表金额 vs 明细合计，逐单对账",
     "4 张单，差额 1.50+1.00+7.00+1.00 = 10.50，正好是 Q05 与 Q07 的口径差",
     lambda: block("二轮 Q12  收银对账", BASE / "05_第二轮SQL" / "round2_q12.sql")),

    ("图7_二轮Q14补货清单.png", "第二轮 Q14：库存不足商品的补货优先级（LEFT JOIN 保住 0 销量商品）",
     "2 行：P0009 建议补 5、P0010 建议补 15；两者近 30 天均无成交",
     lambda: block("二轮 Q14  补货建议", BASE / "05_第二轮SQL" / "round2_q14.sql")),
]

font = ImageFont.truetype(FONT, SIZE)
fontb = ImageFont.truetype(FONT_B, SIZE)
FOOT = "内容来源：sqlcmd 对 retail_store 的真实执行输出（按终端样式渲染，非屏幕截图）"

for name, title, subtitle, build in FIGS:
    rows = build()
    ruler = "=" * max(max(dw(r[0]) for r in rows), dw(title), dw(subtitle), dw(FOOT))
    allpw = [font.getlength(ruler), font.getlength(title), font.getlength(subtitle), font.getlength(FOOT)]
    for text, kind, _ in rows:
        allpw.append((fontb if kind in ("label", "warn") else font).getlength(text))
    W = int(max(allpw)) + PAD * 2 + 8
    H = LH * (len(rows) + 6) + PAD
    img = Image.new("RGB", (W, H), (12, 12, 12))
    d = ImageDraw.Draw(img)
    y = PAD
    d.text((PAD, y), ruler, font=font, fill=COL["banner"]); y += LH
    d.text((PAD, y), title, font=fontb, fill=COL["banner"]); y += LH
    d.text((PAD, y), subtitle, font=font, fill=COL["sub"]); y += LH
    d.text((PAD, y), ruler, font=font, fill=COL["banner"]); y += LH
    for text, kind, _ in rows:
        if kind == "label":
            d.text((PAD, y), text, font=fontb, fill=COL["label"])
        elif kind == "sep":
            d.text((PAD, y), text, font=font, fill=COL["sep"])
        elif kind == "warn":
            d.text((PAD, y), text, font=fontb, fill=COL["warn"])
        else:
            d.text((PAD, y), text, font=font, fill=COL[kind])
        y += LH
    d.text((PAD, y + LH // 2), FOOT, font=font, fill=(88, 94, 100))
    img.save(OUT / name)
    print("saved", name, img.size)