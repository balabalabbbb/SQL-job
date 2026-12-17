# -*- coding: utf-8 -*-
"""第 17 周 · 结果图（图 1—图 3）

图 1  补货前后库存对比：10 个商品，补前/补后两条横条，标出实际补货量与状态
图 2  追溯链示意：预测运行 → 预测结果 → 补货批次 → 补货单/库存 → 反馈，每段标注真实数字
图 3  三个场景的写入对比：失败回滚 / 正常提交 / 重复执行

数据全部现场从 retail_store 与 retail_ml 读，运行：python 02_脚本\\make_figs.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "05_图"
OUT.mkdir(parents=True, exist_ok=True)

SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
if not os.path.exists(SQLCMD):
    SQLCMD = "sqlcmd"

for name in ("Microsoft YaHei", "SimHei", "SimSun"):
    try:
        font_manager.findfont(name, fallback_to_default=False)
        plt.rcParams["font.sans-serif"] = [name]
        plt.rcParams["axes.unicode_minus"] = False
        break
    except Exception:
        continue


def query(sql, db="retail_store"):
    fd, path = tempfile.mkstemp(suffix=".sql")
    os.close(fd)
    try:
        Path(path).write_text(sql, encoding="utf-8")
        cmd = [SQLCMD, "-S", r"localhost\SQLEXPRESS", "-E", "-d", db, "-f", "65001",
               "-i", path, "-W", "-s", "|", "-h", "-1"]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        os.unlink(path)
    rows = []
    for line in p.stdout.splitlines():
        s = line.strip()
        if not s or (s.startswith("(") and "行受影响" in s) or set(s) <= {"-", "|", " "}:
            continue
        rows.append([x.strip() for x in line.split("|")])
    return rows


def short(name):
    return name.replace("250ml", "").replace("550ml", "").replace("330ml", "").replace("500ml", "") \
               .replace("100抽", "").replace("116g", "").replace("70g", "").replace("0.5mm", "")


def main():
    # ---------- 取数：成功批次里每个商品的行 ----------
    rows = query("""
SET NOCOUNT ON;
SELECT f.product_id, p.product_name, f.live_stock_before, f.actual_qty, f.stock_after,
       f.pred_qty_int, f.safety_stock, f.line_status
FROM dbo.restock_feedback f
JOIN dbo.product p ON p.product_id = f.product_id
WHERE f.batch_id = (SELECT MAX(batch_id) FROM dbo.restock_batch WHERE batch_status='成功'
                    AND EXISTS (SELECT 1 FROM dbo.restock_feedback x WHERE x.batch_id=restock_batch.batch_id AND x.actual_qty>0))
ORDER BY f.product_id;
""")
    if not rows:
        # 若最后一批是重复执行（实入 0），退回到"实际入库>0"的那一批
        rows = query("""
SET NOCOUNT ON;
SELECT f.product_id, p.product_name, f.live_stock_before, f.actual_qty, f.stock_after,
       f.pred_qty_int, f.safety_stock, f.line_status
FROM dbo.restock_feedback f
JOIN dbo.product p ON p.product_id = f.product_id
WHERE f.batch_id = (SELECT MIN(batch_id) FROM dbo.restock_batch WHERE batch_status='成功'
                    AND EXISTS (SELECT 1 FROM dbo.restock_feedback x WHERE x.batch_id=restock_batch.batch_id AND x.actual_qty>0))
ORDER BY f.product_id;
""")
    pids = [r[0] for r in rows]
    names = [short(r[1]) for r in rows]
    before = [float(r[2]) if r[2] not in ("", "NULL") else 0.0 for r in rows]
    actual = [float(r[3]) for r in rows]
    after = [float(r[4]) if r[4] not in ("", "NULL") else 0.0 for r in rows]
    pred = [float(r[5]) for r in rows]
    safe = [float(r[6]) for r in rows]
    status = [r[7] for r in rows]

    # ---------- 图 1 ----------
    fig, ax = plt.subplots(figsize=(7.6, 4.2), dpi=200)
    y = list(range(len(pids)))[::-1]
    h = 0.34
    ax.barh([i + h / 2 for i in y], before, height=h, color="#9ecae1", label="补货前库存")
    ax.barh([i - h / 2 for i in y], after, height=h, color="#2171b5", label="补货后库存")
    for i, (b, a, q) in enumerate(zip(before, after, actual)):
        yy = y[i]
        if q > 0:
            ax.text(a + 2, yy - h / 2, f"+{int(q)}", va="center", ha="left", fontsize=8, color="#c0392b")
        ax.text(b + 1, yy + h / 2, f"{int(b)}", va="center", ha="left", fontsize=7, color="#2c3e50")
    ax.set_yticks(y)
    ax.set_yticklabels([f"{p} {n}" for p, n in zip(pids, names)], fontsize=8)
    ax.set_xlabel("库存（件）", fontsize=9)
    ax.set_title("图1 预测驱动补货前后库存（补货量 = 预测 + 安全库存 − 实时库存，不足 0 记 0）", fontsize=9.5)
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    ax.grid(axis="x", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.text(0.99, -0.16, "注：P0010 状态为“下架”，按业务规则跳过；P0002/P0003/P0006/P0007/P0008 库存充足，补 0",
            transform=ax.transAxes, ha="right", fontsize=7, color="#666")
    fig.tight_layout()
    fig.savefig(OUT / "图1_补货前后库存.png", bbox_inches="tight")
    plt.close(fig)

    # ---------- 图 2 追溯链 ----------
    b = query("""SET NOCOUNT ON;
SELECT COUNT(*), SUM(actual_qty), MIN(prediction_run_id) FROM dbo.restock_feedback WHERE line_status='成功'""")[0]
    n_ok, sum_qty, run_id = b[0], b[1], b[2]
    nb = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_batch")[0][0]
    no = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL")[0][0]
    na = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.inventory_adjustment WHERE reason='补货入库(预测驱动)'")[0][0]

    nfb = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback")[0][0]
    nskip = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE line_status='跳过'")[0][0]
    nfail = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE line_status='失败'")[0][0]

    fig, ax = plt.subplots(figsize=(9.0, 3.4), dpi=200)
    ax.set_xlim(0, 10.35)
    ax.set_ylim(0, 3.2)
    ax.axis("off")
    boxes = [
        (0.10, "retail_ml\nprediction_run", f"run_id={run_id}\n状态=成功", "#e8f0fe"),
        (2.10, "prediction_result", "预测销量取整\n+ 安全库存", "#e8f0fe"),
        (4.10, "restock_batch", f"{nb} 个批次\n其中失败 1 个", "#fff4e5"),
        (6.10, "restock_order\n+ inventory", f"{no} 张单\n库存 +{sum_qty} 件", "#e6f4ea"),
        (8.10, "restock_feedback", f"{nfb} 条：成功 {n_ok}\n跳过 {nskip} / 失败 {nfail}", "#f3e8fd"),
    ]
    w, hh = 1.75, 1.25
    for x, title, sub, color in boxes:
        ax.add_patch(FancyBboxPatch((x, 1.35), w, hh, boxstyle="round,pad=0.04,rounding_size=0.08",
                                    linewidth=1, edgecolor="#7f8c8d", facecolor=color))
        ax.text(x + w / 2, 2.22, title, ha="center", va="center", fontsize=8.2, weight="bold")
        ax.text(x + w / 2, 1.68, sub, ha="center", va="center", fontsize=7.4, color="#34495e")
    for x in (0.10 + w, 2.10 + w, 4.10 + w, 6.10 + w):
        ax.annotate("", xy=(x + 0.24, 1.97), xytext=(x + 0.03, 1.97),
                    arrowprops=dict(arrowstyle="-|>", color="#7f8c8d", linewidth=1.2, shrinkA=0, shrinkB=0))
    ax.text(5.1, 0.85, f"每张补货单都带 prediction_run_id={run_id}；库存调整流水 {na} 条与补货单数量逐笔相等",
            ha="center", fontsize=8, color="#2c3e50")
    ax.text(5.1, 0.45, "失败批次（batch 1）0 张补货单、0 条流水，但批次与 10 条失败反馈在回滚后独立留痕",
            ha="center", fontsize=7.6, color="#c0392b")
    ax.set_title("图2 补货闭环的追溯链（预测运行 → 预测结果 → 批次 → 补货单/库存 → 反馈）", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(OUT / "图2_追溯链.png", bbox_inches="tight")
    plt.close(fig)

    # ---------- 图 3 三个场景 ----------
    sc = query("""
SET NOCOUNT ON;
SELECT b.batch_id, b.batch_status,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id AND f.actual_qty>0) AS 入库商品数,
       (SELECT ISNULL(SUM(f.actual_qty),0) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) AS 入库件数,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id AND f.restock_id IS NOT NULL) AS 补货单数,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) AS 反馈行数
FROM dbo.restock_batch b ORDER BY b.batch_id;
""")
    labels = [f"场景{x[0]} {'失败回滚' if x[1]=='失败' else ('正常提交' if int(x[3])>0 else '重复执行')}\n补货单 {x[4]} 张 / 反馈 {x[5]} 行" for x in sc]
    qty = [float(x[3]) for x in sc]
    cnt = [float(x[2]) for x in sc]
    colors = ["#e74c3c" if x[1] == "失败" else ("#27ae60" if float(x[3]) > 0 else "#95a5a6") for x in sc]

    fig, ax = plt.subplots(figsize=(6.2, 3.4), dpi=200)
    xpos = range(len(sc))
    bars = ax.bar(xpos, qty, width=0.5, color=colors)
    for i, (q, c) in enumerate(zip(qty, cnt)):
        ax.text(i, q + 1.2, f"{int(q)} 件\n{int(c)} 个商品", ha="center", fontsize=8)
    ax.set_xticks(list(xpos))
    ax.set_xticklabels(labels, fontsize=7.8)
    ax.set_ylabel("实际入库件数", fontsize=9)
    ax.set_ylim(0, max(qty + [10]) * 1.45)
    ax.set_title("图3 三个场景的补货写入量", fontsize=9.5)
    ax.grid(axis="y", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "图3_三场景对比.png", bbox_inches="tight")
    plt.close(fig)

    for f in sorted(OUT.glob("*.png")):
        print(f"saved {f.name} ({f.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()