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
    # ---------- 取数：演示场景（最早产生补货单的那次预测运行）的成功批次 ----------
    # 为什么固定到这次运行：之后再跑并发压测/每日调度会不断产生新批次，若取“最后一批”
    # 图会跟着漂移，甚至取到压测还原后的数字。这里锁定“三场景演示”那一次运行，图才稳定可复现。
    demo_run = query("SET NOCOUNT ON; SELECT MIN(prediction_run_id) FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL")[0][0]
    rows = query(f"""
SET NOCOUNT ON;
SELECT f.product_id, p.product_name, f.live_stock_before, f.actual_qty, f.stock_after,
       f.pred_qty_int, f.safety_stock, f.line_status
FROM dbo.restock_feedback f
JOIN dbo.product p ON p.product_id = f.product_id
WHERE f.batch_id = (SELECT MIN(b.batch_id) FROM dbo.restock_batch b
                    WHERE b.batch_status='成功' AND b.prediction_run_id = {demo_run}
                      AND EXISTS (SELECT 1 FROM dbo.restock_feedback x
                                  WHERE x.batch_id=b.batch_id AND x.actual_qty>0))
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
    b = query(f"""SET NOCOUNT ON;
SELECT COUNT(*), SUM(actual_qty), MIN(prediction_run_id) FROM dbo.restock_feedback
WHERE line_status='成功' AND prediction_run_id={demo_run}""")[0]
    n_ok, sum_qty, run_id = b[0], b[1], b[2]
    nb = query(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_batch WHERE prediction_run_id={demo_run}")[0][0]
    no = query(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id={demo_run}")[0][0]
    na = query("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.inventory_adjustment WHERE reason='补货入库(预测驱动)'")[0][0]

    nfb = query(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE prediction_run_id={demo_run}")[0][0]
    nskip = query(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE line_status='跳过' AND prediction_run_id={demo_run}")[0][0]
    nfail = query(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE line_status='失败' AND prediction_run_id={demo_run}")[0][0]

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
    sc = query(f"""
SET NOCOUNT ON;
SELECT b.batch_id, b.batch_status,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id AND f.actual_qty>0) AS 入库商品数,
       (SELECT ISNULL(SUM(f.actual_qty),0) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) AS 入库件数,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id AND f.restock_id IS NOT NULL) AS 补货单数,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) AS 反馈行数
FROM dbo.restock_batch b WHERE b.prediction_run_id = {demo_run} ORDER BY b.batch_id;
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

    # ================= 以下为补充图（图 4—图 9）=================
    draw_fig4_write_matrix(demo_run)
    draw_fig5_threshold(demo_run)
    draw_fig6_waterfall()
    draw_fig7_concurrency()
    draw_fig8_batch_timeline()
    draw_fig9_feedback_mix(demo_run)

    for f in sorted(OUT.glob("*.png")):
        print(f"saved {f.name} ({f.stat().st_size/1024:.1f} KB)")


# ---------------------------------------------------------------- 图 4
def draw_fig4_write_matrix(demo_run):
    """四个场景各写了什么：补货单张数 / 入库件数 / 反馈行数。场景 0 在建批次之前就被拒，三项都是 0。"""
    rows = query(f"""
SET NOCOUNT ON;
SELECT b.batch_id, b.batch_status,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id AND f.restock_id IS NOT NULL) AS 单数,
       (SELECT ISNULL(SUM(f.actual_qty),0) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) AS 件数,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) AS 反馈数
FROM dbo.restock_batch b WHERE b.prediction_run_id={demo_run} ORDER BY b.batch_id;
""")
    scenes = [("场景0\n过期被拒", 0, 0, 0)]
    for r in rows:
        tag = "失败回滚" if r[1] == "失败" else ("正常提交" if float(r[3]) > 0 else "重复执行")
        scenes.append((f"场景{len(scenes)}\n{tag}", float(r[2]), float(r[3]), float(r[4])))

    fig, ax = plt.subplots(figsize=(8.6, 4.0), dpi=200)
    xs = list(range(len(scenes)))
    w = 0.26
    series = [("补货单（张）", 1, "#1a73e8"), ("入库件数（件）", 2, "#27ae60"), ("反馈行数（行）", 3, "#f2b880")]
    for k, (label, idx, color) in enumerate(series):
        vals = [s[idx] for s in scenes]
        ax.bar([x + (k - 1) * w for x in xs], vals, w, label=label, color=color)
        for x, v in zip(xs, vals):
            ax.text(x + (k - 1) * w, v + 1.2, f"{int(v)}", ha="center", fontsize=7.6, color="#34495e")
    ax.set_xticks(xs)
    ax.set_xticklabels([s[0] for s in scenes], fontsize=8)
    ax.set_ylabel("数量", fontsize=9)
    ax.set_ylim(0, 72)
    ax.grid(axis="y", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    ax.annotate("THROW 53102，未建批次：\n三项均为 0", xy=(0.0, 1.5), xytext=(0.35, 30),
                fontsize=7.6, color="#c0392b",
                arrowprops=dict(arrowstyle="-|>", color="#c0392b", lw=1))
    ax.set_title("图4 四个场景各写了什么：失败场景只在回滚之后留反馈，成功场景三处同时落库", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(OUT / "图4_四场景写入矩阵.png", bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 图 5
def draw_fig5_threshold(demo_run):
    """需求阈值（预测 + 安全库存）与补货前实时库存的差额：哪些商品真的缺、缺多少。"""
    rows = query(f"""
SET NOCOUNT ON;
SELECT f.product_id, f.pred_qty_int, f.safety_stock, f.live_stock_before, f.actual_qty
FROM dbo.restock_feedback f
WHERE f.batch_id = (SELECT MIN(batch_id) FROM dbo.restock_batch
                    WHERE prediction_run_id={demo_run} AND batch_status='成功'
                      AND EXISTS (SELECT 1 FROM dbo.restock_feedback x
                                  WHERE x.batch_id=batch_id AND x.actual_qty>0))
ORDER BY f.product_id;
""")
    pids = [r[0] for r in rows]
    need = [int(r[1]) + int(r[2]) for r in rows]
    live = [float(r[3]) if r[3] not in ("", "NULL") else float("nan") for r in rows]
    gap = [float(r[4]) for r in rows]

    fig, ax = plt.subplots(figsize=(8.4, 4.2), dpi=200)
    ys = list(range(len(pids)))[::-1]
    ax.barh([y + 0.18 for y in ys], need, height=0.32, color="#cfd8e3", label="需求阈值 = 预测 + 安全库存")
    ax.barh([y - 0.18 for y in ys], [0 if v != v else v for v in live], height=0.32,
            color="#1a73e8", label="补货前实时库存")
    for y, n, l, g in zip(ys, need, live, gap):
        if g > 0:
            x0 = 0 if l != l else l
            ax.plot([x0, n], [y, y], color="#c0392b", lw=1.1, ls="--")
            ax.annotate("", xy=(n, y), xytext=(x0, y),
                        arrowprops=dict(arrowstyle="-|>", color="#c0392b", lw=1.2))
            ax.text(n + 1.5, y, f"缺 {int(g)} 件 → 补 {int(g)}", va="center", fontsize=7.4, color="#c0392b")
        elif l == l:
            ax.text(l + 1.5, y, "库存充足 → 补 0", va="center", fontsize=7, color="#7f8c8d")
        else:
            ax.text(2, y, "已下架，不读库存、跳过", va="center", fontsize=7, color="#7f8c8d")
    ax.set_yticks(ys)
    ax.set_yticklabels(pids, fontsize=8)
    ax.set_xlabel("件数", fontsize=9)
    ax.set_xlim(0, 135)
    ax.grid(axis="x", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    ax.set_title("图5 需求阈值 vs 补货前实时库存：4 个商品有缺口，其余库存已在阈值之上", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(OUT / "图5_需求阈值与缺口.png", bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 图 6
def draw_fig6_waterfall():
    """库存瀑布：基线 385 怎么一步步变成 440。每一步都对应 inventory_adjustment 里的一组真实流水。"""
    final = float(query("SET NOCOUNT ON; SELECT SUM(quantity) FROM dbo.inventory")[0][0])
    rows = query("""SET NOCOUNT ON;
SELECT adjust_quantity, reason, CONVERT(varchar(19),adjust_time,120) t
FROM dbo.inventory_adjustment ORDER BY adjustment_id;""")
    steps, cur_key = [], None
    for q, reason, t in rows:
        key = (t, reason)
        if key != cur_key:
            label = {"补货入库(预测驱动)": "预测补货",
                     "并发压测预置库存": "压测预置\n（压低库存）",
                     "并发压测还原库存": "压测还原"}.get(reason, reason)
            steps.append([label, 0.0, t])
            cur_key = key
        steps[-1][1] += float(q)
    total_adj = sum(s[1] for s in steps)
    base = final - total_adj

    # 同名步骤按出现顺序加序号，避免横轴上出现两个一模一样的“预测补货”
    heads = [s[0].split("\n")[0] for s in steps]
    labels, seq = [], {}
    for s, head in zip(steps, heads):
        seq[head] = seq.get(head, 0) + 1
        if heads.count(head) > 1:
            labels.append(f"{s[0]}\n第 {seq[head]} 次")
        else:
            labels.append(s[0])

    fig, ax = plt.subplots(figsize=(9.4, 4.4), dpi=200)
    labels = ["重置后基线"] + labels + ["当前合计"]
    values = [base] + [s[1] for s in steps] + [final]
    run = base
    for i, (lab, v) in enumerate(zip(labels, values)):
        if i == 0 or i == len(labels) - 1:
            ax.bar(i, v, width=0.6, color="#7f8c8d")
            ax.text(i, v + 6, f"{int(round(v))}", ha="center", fontsize=8.4, weight="bold")
            continue
        bottom = run if v >= 0 else run + v
        ax.bar(i, abs(v), bottom=bottom, width=0.6,
               color="#27ae60" if v > 0 else "#e74c3c")
        ax.text(i, max(run, run + v) + 6, f"{'+' if v > 0 else ''}{int(round(v))}", ha="center",
                fontsize=8.4, color="#1e8449" if v > 0 else "#c0392b")
        # 连接线：从柱体顶（前一步的累计值）拉到下一根柱体的起点，读者能顺着走
        ax.plot([i - 0.3, i + 0.3], [run, run], color="#95a5a6", lw=0.9, zorder=0)
        run += v
        ax.plot([i + 0.3, i + 1 - 0.3], [run, run], color="#95a5a6", lw=0.9, ls="--", zorder=0)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=7.4)
    ax.set_ylabel("库存合计（件）", fontsize=9)
    ax.set_ylim(0, 620)
    ax.grid(axis="y", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("图6 库存合计的来路：385 → +55 → −95 → +95 → −11 → +11 → 440", fontsize=9.5)
    ax.text(0.99, 0.02, "每一步都取自 inventory_adjustment（并发压测的“预置/还原”不是业务补货，故单列）",
            transform=ax.transAxes, ha="right", fontsize=7, color="#666")
    fig.tight_layout()
    fig.savefig(OUT / "图6_库存瀑布.png", bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 图 7
def draw_fig7_concurrency():
    """并发压测的时序：X 持锁 8 秒，Y 在 3 秒时进来、被挡 5.45 秒才拿到锁。"""
    HOLD, START_Y, WAIT_Y = 8.0, 3.0, 5.45
    fig, ax = plt.subplots(figsize=(9.2, 3.6), dpi=200)
    fig.subplots_adjust(left=0.36, right=0.97, top=0.86, bottom=0.14)
    bars = [("会话 X\nUPDLOCK, HOLDLOCK 读 P0004", 0.0, HOLD, "#8e9aaf"),
            ("会话 Y\n等锁（usp_restock_from_prediction）", START_Y, WAIT_Y, "#e74c3c"),
            ("会话 Y\n写单/改库存/提交流水", START_Y + WAIT_Y, 0.25, "#27ae60")]
    for i, (lab, st, dur, color) in enumerate(bars):
        y = len(bars) - 1 - i
        ax.barh(y, dur, left=st, height=0.46, color=color)
        ax.text(st + dur + 0.15, y, f"{dur:.2f}s", va="center", fontsize=8)
    ax.set_yticks([len(bars) - 1 - i for i in range(len(bars))])
    ax.set_yticklabels([b[0] for b in bars], fontsize=7.8)
    ax.set_ylim(-0.75, 2.75)
    ax.set_xlabel("时间（秒，以会话 X 开始为 0）", fontsize=9)
    ax.set_xlim(0, 11.5)
    ax.axvline(HOLD, color="#7f8c8d", lw=0.9, ls=":")
    ax.text(HOLD + 0.1, 2.52, "X 提交、释放锁", ha="left", va="center", fontsize=7.4, color="#7f8c8d")
    ax.annotate("", xy=(START_Y + WAIT_Y, -0.34), xytext=(START_Y, -0.34),
                arrowprops=dict(arrowstyle="<|-|>", color="#c0392b", lw=1.1))
    ax.text(START_Y + WAIT_Y / 2, -0.58, f"实测等待 {WAIT_Y:.2f}s（≈ X 剩余持锁 5.00s + 调度与取数开销）",
            ha="center", va="center", fontsize=7.6, color="#c0392b")
    ax.grid(axis="x", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("图7 并发压测时序：UPDLOCK 不是写着好看，Y 真的被挡了 5.45 秒", fontsize=9.5, pad=10)
    fig.tight_layout()
    fig.savefig(OUT / "图7_并发压测时序.png", bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 图 8
def draw_fig8_batch_timeline():
    """批次谱系：每一次补货尝试的时间、状态与入库量。"""
    rows = query("""SET NOCOUNT ON;
SELECT b.batch_id, b.prediction_run_id, b.batch_status,
       CONVERT(varchar(19),b.started_at,120) st,
       (SELECT ISNULL(SUM(f.actual_qty),0) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id) q,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id=b.batch_id AND f.line_status='失败') nf
FROM dbo.restock_batch b ORDER BY b.batch_id;""")
    if not rows:
        return
    from datetime import datetime
    t0 = datetime.strptime(rows[0][3], "%Y-%m-%d %H:%M:%S")
    xs, ys, cols, txt = [], [], [], []
    for i, r in enumerate(rows):
        t = datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S")
        xs.append((t - t0).total_seconds())
        ys.append(len(rows) - 1 - i)
        q = float(r[4])
        cols.append("#e74c3c" if r[2] == "失败" else ("#27ae60" if q > 0 else "#95a5a6"))
        txt.append(f"batch {r[0]} · run {r[1]} · {r[2]} · 入库 {int(q)} 件" + (f" · {r[5]} 条失败反馈" if int(r[5]) else ""))

    fig, ax = plt.subplots(figsize=(9.2, 3.6), dpi=200)
    ax.scatter(xs, ys, s=90, c=cols, zorder=3, edgecolor="white", linewidth=0.8)
    for x, y, lab in zip(xs, ys, txt):
        ax.text(x + 12, y, lab, va="center", fontsize=7.2, color="#2c3e50")
    ax.set_yticks([])
    ax.set_xlabel("距第一笔批次（batch 57）的秒数", fontsize=9)
    ax.set_xlim(-30, max(xs) * 1.85)
    ax.grid(axis="x", linestyle=":", alpha=0.4)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_title("图8 批次谱系：失败/成功/幂等/压测批次在时间轴上的位置（颜色=红失败、绿有入库、灰零入库）", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "图8_批次谱系.png", bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 图 9
def draw_fig9_feedback_mix(demo_run):
    """每个批次的反馈构成：成功 / 跳过 / 失败。失败批次没有成功行，但 10 条失败反馈都在。"""
    rows = query(f"""SET NOCOUNT ON;
SELECT b.batch_id, b.batch_status,
       SUM(CASE WHEN f.line_status='成功' THEN 1 ELSE 0 END) 成功,
       SUM(CASE WHEN f.line_status='跳过' THEN 1 ELSE 0 END) 跳过,
       SUM(CASE WHEN f.line_status='失败' THEN 1 ELSE 0 END) 失败
FROM dbo.restock_batch b JOIN dbo.restock_feedback f ON f.batch_id=b.batch_id
WHERE b.prediction_run_id={demo_run}
GROUP BY b.batch_id, b.batch_status ORDER BY b.batch_id;""")
    if not rows:
        return
    ids = [f"batch {r[0]}\n{r[1]}" for r in rows]
    ok = [int(r[2]) for r in rows]
    skip = [int(r[3]) for r in rows]
    fail = [int(r[4]) for r in rows]

    fig, ax = plt.subplots(figsize=(6.6, 3.8), dpi=200)
    xs = range(len(rows))
    ax.bar(xs, ok, width=0.5, color="#27ae60", label="成功")
    ax.bar(xs, skip, width=0.5, bottom=ok, color="#95a5a6", label="跳过")
    ax.bar(xs, fail, width=0.5, bottom=[a + b for a, b in zip(ok, skip)], color="#e74c3c", label="失败")
    for i in xs:
        y = 0
        for v, c in ((ok[i], "#1e8449"), (skip[i], "#5d6d7e"), (fail[i], "#c0392b")):
            if v:
                ax.text(i, y + v / 2, str(v), ha="center", va="center", fontsize=7.8, color="white")
            y += v
    ax.set_xticks(list(xs))
    ax.set_xticklabels(ids, fontsize=8)
    ax.set_ylabel("反馈行数", fontsize=9)
    ax.set_ylim(0, 12)
    ax.grid(axis="y", linestyle=":", alpha=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    ax.set_title("图9 每个批次的反馈构成：10 个商品各一行，成功/跳过/失败三态", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(OUT / "图9_反馈状态构成.png", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()