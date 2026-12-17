# -*- coding: utf-8 -*-
"""第 16 周 · 结果图（图 1—图 3）

图 1  测试集实际销量 vs 模型预测（10 个商品，每个 14 天）
图 2  分商品 MAE：模型 vs 两个朴素基线（昨日销量 / 7 日均值）
图 3  次日预测与库存对比；以及"建议补货量随库存变化"的曲线（说明为什么这次全是 0）

数据全部现场从数据库读、模型用 train_predict.py 里同一套函数现算，
不手写任何数字。运行：python 02_脚本\\make_figs.py
"""
import math
import re
import sys
from datetime import timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent          # .../week16/02_脚本
sys.path.insert(0, str(HERE))
import train_predict as tp                      # 复用读库、特征、OLS 求解，保证与写回数字同源

OUT = HERE.parent / "05_图"
OUT.mkdir(parents=True, exist_ok=True)

def short(name):
    """去掉规格后缀（250ml / 70g / 0.5mm），只留品类名，避免子图标题被截断"""
    return re.sub(r"\s*\d.*$", "", name)


for name in ("Microsoft YaHei", "SimHei", "SimSun"):
    try:
        font_manager.findfont(name, fallback_to_default=False)
        plt.rcParams["font.sans-serif"] = [name]
        plt.rcParams["axes.unicode_minus"] = False
        break
    except Exception:
        continue


def main():
    rows = tp.load_rows()
    usable = [r for r in rows if r["lag1"] is not None and r["ma7"] is not None]
    products = sorted({r["product_id"] for r in rows})
    train_end = max(r["cal_date"] for r in rows if r["split"] == "train")
    dates = sorted({r["cal_date"] for r in rows})

    # ---- 逐商品：评估模型（只用训练段）+ 生产模型（全段）------------------
    info = {}
    for pid in products:
        pr = sorted([r for r in usable if r["product_id"] == pid], key=lambda x: x["cal_date"])
        tr = [r for r in pr if r["cal_date"] <= train_end]
        te = [r for r in pr if r["cal_date"] > train_end]
        Xtr = [tp.feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in tr]
        beta_eval = tp.solve_normal_equations(Xtr, [float(r["qty"]) for r in tr], tp.DEFAULT_RIDGE)
        pred_te = [max(0.0, tp.dot(beta_eval, tp.feature_vector(
            r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]))) for r in te]
        actual_te = [r["qty"] for r in te]
        mae, rmse, _ = tp.metrics([float(a) for a in actual_te], pred_te)

        # 训练段自身的拟合误差（in-sample）：和测试段放一起才是“有没有过拟合”的证据
        pred_tr = [max(0.0, tp.dot(beta_eval, x)) for x in Xtr]
        actual_tr = [r["qty"] for r in tr]
        mae_tr, rmse_tr, _ = tp.metrics([float(a) for a in actual_tr], pred_tr)

        Xall = [tp.feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in pr]
        beta_full = tp.solve_normal_equations(Xall, [float(r["qty"]) for r in pr], tp.DEFAULT_RIDGE)
        last7 = [r["qty"] for r in pr[-7:]]
        nd = dates[-1] + timedelta(days=1)
        cf = tp.query(tp.CAL_SQL.format(d=nd.isoformat()))[0].split("|")
        x_next = tp.feature_vector(int(cf[1]), int(cf[2]), int(cf[3]), int(cf[4]),
                                   float(pr[-1]["qty"]), sum(last7) / 7.0)
        raw = tp.dot(beta_full, x_next)
        pred_int = int(math.ceil(round(max(0.0, raw), 6)))

        info[pid] = {
            "name": pr[0]["product_name"], "te_dates": [r["cal_date"] for r in te],
            "actual": actual_te, "pred": pred_te, "mae": mae, "rmse": rmse,
            "actual_tr": actual_tr, "pred_tr": pred_tr, "mae_tr": mae_tr, "rmse_tr": rmse_tr,
            "beta": beta_eval,
            "base1": sum(abs(r["qty"] - r["lag1"]) for r in te) / len(te),
            "base7": sum(abs(r["qty"] - r["ma7"]) for r in te) / len(te),
            "stock": pr[-1]["end_qty"], "safety": pr[-1]["min_threshold"],
            "pred_int": pred_int, "pred_raw": raw,
        }

    # ---- 图 1：测试集实际 vs 预测 --------------------------------------
    fig, axes = plt.subplots(2, 5, figsize=(12.6, 5.0), sharex=True)
    for ax, pid in zip(axes.ravel(), products):
        v = info[pid]
        x = list(range(1, len(v["actual"]) + 1))
        ax.plot(x, v["actual"], color="#9aa0a6", marker="o", ms=3.2, lw=1.2, label="实际")
        ax.plot(x, v["pred"], color="#1a73e8", marker="^", ms=3.0, lw=1.2, ls="--", label="预测")
        ax.set_title(f'{pid} {short(v["name"])}\nMAE {v["mae"]:.2f}', fontsize=8.5, pad=2)
        ax.tick_params(labelsize=7)
        ax.grid(alpha=.25, lw=.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0, 0].legend(fontsize=7, frameon=False, loc="upper left")
    for ax in axes.ravel():                     # 天数刻度取整，避免出现 2.5 / 7.5 这类小数天
        ax.set_xticks([1, 4, 7, 10, 14])
    fig.supylabel("销量（件）", fontsize=9)
    fig.supxlabel(f"测试集第 n 天（{info[products[0]]['te_dates'][0]} ~ {info[products[0]]['te_dates'][-1]}）", fontsize=9)
    fig.suptitle("图 1　测试集（最后 14 天）实际销量与模型预测", fontsize=11)
    fig.tight_layout(rect=(0.01, 0.03, 1, 0.95))
    p1 = OUT / "图1_测试集实际vs预测.png"
    fig.savefig(p1, dpi=150, bbox_inches="tight")
    plt.close(fig)

    # ---- 图 2：MAE 对比 -------------------------------------------------
    fig, ax = plt.subplots(figsize=(10.6, 4.2))
    w = 0.27
    xs = range(len(products))
    ax.bar([i - w for i in xs], [info[p]["mae"] for p in products], w, label="模型（线性回归）", color="#1a73e8")
    ax.bar(list(xs), [info[p]["base1"] for p in products], w, label="基线：昨日销量", color="#c9cdd2")
    ax.bar([i + w for i in xs], [info[p]["base7"] for p in products], w, label="基线：7 日均值", color="#f2b880")
    ax.set_xticks(list(xs))
    ax.set_xticklabels([f"{p}\n{short(info[p]['name'])}" for p in products], fontsize=8)
    ax.set_ylabel("测试集 MAE（件）", fontsize=9)
    ax.grid(axis="y", alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    avg_m = sum(info[p]["mae"] for p in products) / len(products)
    avg_1 = sum(info[p]["base1"] for p in products) / len(products)
    avg_7 = sum(info[p]["base7"] for p in products) / len(products)
    ax.axhline(avg_m, color="#1a73e8", lw=.8, ls=":")
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    ax.set_title(f"图 2　分商品 MAE：模型平均 {avg_m:.2f} 件，昨日销量基线 {avg_1:.2f}，7 日均值基线 {avg_7:.2f}",
                 fontsize=10.5, pad=8)
    fig.tight_layout()
    p2 = OUT / "图2_分商品MAE对比.png"
    fig.savefig(p2, dpi=150, bbox_inches="tight")
    plt.close(fig)

    # ---- 图 3：需求侧 vs 库存；建议量随库存变化 -------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.3), gridspec_kw={"width_ratios": [1.15, 1]})
    ys = list(range(len(products)))[::-1]
    ax1.barh([y + 0.17 for y in ys], [info[p]["stock"] for p in products], color="#d7dbe0", height=.30, label="当前库存")
    ax1.barh([y - 0.17 for y in ys], [info[p]["pred_int"] + info[p]["safety"] for p in products],
             color="#1a73e8", height=.30, label="预测销量 + 安全库存")
    ax1.set_xscale("log")
    ax1.set_yticks(ys)
    ax1.set_yticklabels([f'{p} {short(info[p]["name"])}' for p in products], fontsize=8)
    ax1.set_xlabel("件数（对数轴）", fontsize=9)
    ax1.set_xlim(1, 400)
    ax1.grid(axis="x", alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax1.spines[s].set_visible(False)
    ax1.legend(fontsize=7.5, frameon=False, loc="lower right")
    ax1.set_title("次日需求侧 vs 当前库存（全部建议补货 0）", fontsize=9.5)

    for i, (pid, color) in enumerate((("P0004", "#1a73e8"), ("P0001", "#e8710a"))):
        v = info[pid]
        xs2 = list(range(0, v["stock"] + 30, 5))
        ys2 = [max(0, v["pred_int"] + v["safety"] - s) for s in xs2]
        ax2.plot(xs2, ys2, color=color, lw=1.6, label=f'{pid} {short(v["name"])}（预测 {v["pred_int"]} + 安全 {v["safety"]}）')
        ax2.axvline(v["stock"], color=color, lw=.9, ls=":")
        ax2.annotate(f'当前库存 {v["stock"]} 件 → 建议 0', xy=(v["stock"], 0), xytext=(-10, 10 + i * 18),
                     textcoords="offset points", fontsize=7.5, color=color, ha="right")
    ax2.set_xlabel("假设的当前库存（件）", fontsize=9)
    ax2.set_ylabel("建议补货量（件）", fontsize=9)
    ax2.grid(alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax2.spines[s].set_visible(False)
    ax2.legend(fontsize=7.5, frameon=False)
    ax2.set_title("建议补货量随库存变化（公式的拐点）", fontsize=9.5)

    fig.suptitle("图 3　补货建议：库存高于“预测 + 安全库存”时为 0", fontsize=10.5)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    p3 = OUT / "图3_补货建议与库存.png"
    fig.savefig(p3, dpi=150, bbox_inches="tight")
    plt.close(fig)

    p_all = [p1, p2, p3]
    p_all += draw_fig4_split(info, products, dates, train_end)
    p_all += draw_fig5_train_vs_test(info, products)
    p_all += draw_fig6_residual_by_day(info, products)
    p_all += draw_fig7_residual_hist(info, products)
    p_all += draw_fig8_coef(info, products)
    p_all += draw_fig9_scatter(info, products)

    for p in p_all:
        print(f"saved {p.name} ({p.stat().st_size / 1024:.1f} KB)")


# ---------------------------------------------------------------- 图 4
def draw_fig4_split(info, products, dates, train_end):
    """数据集怎么切：训练段 / 测试段 / 预测日，以及特征只能往前看。"""
    d0, d1 = dates[0], dates[-1]
    nd = d1 + timedelta(days=1)
    n_prod = len(products)
    train_days = sum(1 for d in dates if d <= train_end)
    test_days = len(dates) - train_days
    # 真正进模型的是“lag1 与 ma7 都齐”的那几天，比日历天数少 7 天
    usable_tr = len(info[products[0]]["actual_tr"])
    usable_te = len(info[products[0]]["actual"])

    fig, ax = plt.subplots(figsize=(10.2, 3.2))
    ax.set_xlim(-0.6, len(dates) + 6.2)
    ax.set_ylim(-0.55, 2.75)
    ax.axis("off")
    ax.add_patch(plt.Rectangle((0, 0.55), train_days, 0.8, facecolor="#d7e3f4", edgecolor="#7f8c8d", lw=.8))
    ax.add_patch(plt.Rectangle((train_days, 0.55), test_days, 0.8, facecolor="#fde2c8", edgecolor="#7f8c8d", lw=.8))
    ax.text(train_days / 2, 0.95,
            f"训练段 {train_days} 天 · {train_days * n_prod} 行\n其中特征齐全、真正参与拟合的 {usable_tr} 天 · {usable_tr * n_prod} 行",
            ha="center", va="center", fontsize=8.8, color="#1a3d6d")
    ax.text(train_days + test_days / 2, 0.95, f"测试段\n{usable_te} 天 · {usable_te * n_prod} 行",
            ha="center", va="center", fontsize=8.4, color="#8a4b00")

    # 预测日：测试段之后的那一天，用一条竖虚线挂在时间轴上
    x_pred = len(dates) + 0.6
    ax.plot([x_pred, x_pred], [0.42, 1.9], color="#c0392b", lw=.9, ls=":")
    ax.plot([x_pred], [2.0], marker="*", ms=14, color="#c0392b")
    ax.text(x_pred + 0.18, 1.72, f"预测日\n{nd}", ha="left", va="center", fontsize=8, color="#c0392b")

    # 时间轴刻度
    ax.plot([0, len(dates)], [0.42, 0.42], color="#555", lw=.9)
    ax.text(0, 0.12, f"{d0}", fontsize=8, ha="left")
    ax.text(train_days, 0.12, f"train_end\n{train_end}", fontsize=7.6, ha="center", color="#555")
    ax.text(len(dates), 0.12, f"{d1}", fontsize=8, ha="center", color="#555")
    ax.plot([train_days, train_days], [0.42, 1.35], color="#555", lw=.8, ls="--")

    # 特征窗口说明
    ax.annotate("", xy=(len(dates) - 0.25, 2.3), xytext=(len(dates) - 1.5, 2.3),
                arrowprops=dict(arrowstyle="-|>", color="#1a73e8", lw=1.1))
    ax.text(len(dates) - 1.6, 2.48, "特征 qty_lag1（t−1）、qty_ma7（t−7…t−1）只向前取数，预测日的销量从不进模型",
            fontsize=8.2, color="#1a73e8", ha="right")
    ax.set_title("图 4　数据集按时间切分：训练段拟合、测试段留出评价、预测日只用已知日历特征", fontsize=10)
    fig.tight_layout()
    p = OUT / "图4_数据切分.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return [p]


# ---------------------------------------------------------------- 图 5
def draw_fig5_train_vs_test(info, products):
    """训练段拟合误差 vs 测试段误差：两者接近说明没有把训练集背下来。"""
    fig, ax = plt.subplots(figsize=(10.6, 4.0))
    w = 0.34
    xs = list(range(len(products)))
    tr = [info[p]["mae_tr"] for p in products]
    te = [info[p]["mae"] for p in products]
    ax.bar([x - w / 2 for x in xs], tr, w, color="#9ecae1", label="训练段 MAE（in-sample）")
    ax.bar([x + w / 2 for x in xs], te, w, color="#1a73e8", label="测试段 MAE（out-of-sample）")
    for x, a, b in zip(xs, tr, te):
        ax.text(x - w / 2, a + .04, f"{a:.2f}", ha="center", fontsize=7.2, color="#2c3e50")
        ax.text(x + w / 2, b + .04, f"{b:.2f}", ha="center", fontsize=7.2, color="#1a3d6d")
    ax.axhline(sum(tr) / len(tr), color="#6baed6", ls=":", lw=.9)
    ax.axhline(sum(te) / len(te), color="#1a73e8", ls=":", lw=.9)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{p}\n{short(info[p]['name'])}" for p in products], fontsize=8)
    ax.set_ylabel("MAE（件）", fontsize=9)
    ax.grid(axis="y", alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    n_close = sum(1 for a, b in zip(tr, te) if abs(b - a) <= 0.4)
    worst = max(products, key=lambda q: info[q]["mae"] - info[q]["mae_tr"])
    ax.set_title(f"图 5　训练段与测试段误差对照：平均 {sum(tr)/len(tr):.2f} vs {sum(te)/len(te):.2f} 件；"
                 f"{n_close}/10 个商品两段差距 ≤ 0.4 件，偏差最大的是 {worst}", fontsize=10)
    fig.tight_layout()
    p = OUT / "图5_训练与测试MAE.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return [p]


# ---------------------------------------------------------------- 图 6
def draw_fig6_residual_by_day(info, products):
    """测试集逐日残差（预测 − 实际）：看误差是集中在某几天，还是每天都有。"""
    days = len(info[products[0]]["actual"])
    fig, ax = plt.subplots(figsize=(9.4, 4.0))
    for k, pid in enumerate(products):
        res = [p - a for p, a in zip(info[pid]["pred"], info[pid]["actual"])]
        ax.plot(range(1, days + 1), res, color="#b0b7c3", lw=.9, marker="o", ms=2.2, alpha=.85)
    mean_res = []
    for i in range(days):
        vals = [info[pid]["pred"][i] - info[pid]["actual"][i] for pid in products]
        mean_res.append(sum(vals) / len(vals))
    ax.plot(range(1, days + 1), mean_res, color="#c0392b", lw=1.8, marker="s", ms=3.4, label="当日 10 商品平均残差")
    ax.axhline(0, color="#2c3e50", lw=.9)
    ax.set_xticks([1, 4, 7, 10, 14])
    ax.set_xlabel(f"测试集第 n 天（{info[products[0]]['te_dates'][0]} ~ {info[products[0]]['te_dates'][-1]}）", fontsize=9)
    ax.set_ylabel("残差 = 预测 − 实际（件）", fontsize=9)
    ax.grid(alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    mx = max(abs(info[q]["pred"][i] - info[q]["actual"][i]) for q in products for i in range(days))
    worst_day = max(range(days), key=lambda i: abs(mean_res[i]))
    ax.set_title(f"图 6　测试集逐日残差：单点最大 {mx:.0f} 件，按天平均后落在 {min(mean_res):+.1f} ~ {max(mean_res):+.1f} 件"
                 f"（偏差最大是第 {worst_day + 1} 天）", fontsize=10)
    fig.tight_layout()
    p = OUT / "图6_逐日残差.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return [p]


# ---------------------------------------------------------------- 图 7
def draw_fig7_residual_hist(info, products):
    """140 个测试点的残差分布，标出平均偏差（系统性高估/低估）。"""
    res = []
    for pid in products:
        res += [p - a for p, a in zip(info[pid]["pred"], info[pid]["actual"])]
    bias = sum(res) / len(res)
    mae = sum(abs(r) for r in res) / len(res)
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.hist(res, bins=18, color="#9ecae1", edgecolor="white")
    ax.axvline(0, color="#2c3e50", lw=1.0)
    ax.axvline(bias, color="#c0392b", lw=1.4, ls="--")
    ax.text(bias, ax.get_ylim()[1] * .92, f" 平均偏差 {bias:+.2f} 件", color="#c0392b", fontsize=8.4, ha="left")
    ax.set_xlabel("残差 = 预测 − 实际（件）", fontsize=9)
    ax.set_ylabel("测试点个数", fontsize=9)
    ax.grid(axis="y", alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    pos = sum(1 for r in res if r > 0)
    ax.set_title(f"图 7　{len(res)} 个测试点残差分布：平均偏差 {bias:+.2f} 件，MAE {mae:.2f} 件，"
                 f"高估 {pos} 点 / 低估 {len(res) - pos} 点", fontsize=10)
    fig.tight_layout()
    p = OUT / "图7_残差分布.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return [p]


# ---------------------------------------------------------------- 图 8
def draw_fig8_coef(info, products):
    """周末 / 节假日 / 促销三个哑变量的系数：模型到底把“周末多卖”学成了多少。"""
    idx = {"周末": 5, "节假日": 6, "促销": 7}
    fig, ax = plt.subplots(figsize=(10.4, 4.0))
    w = .26
    xs = list(range(len(products)))
    for k, (lab, i) in enumerate(idx.items()):
        vals = [info[p]["beta"][i] for p in products]
        ax.bar([x + (k - 1) * w for x in xs], vals, w, label=f"系数 {lab}", color=["#1a73e8", "#e8710a", "#27ae60"][k])
    ax.axhline(0, color="#2c3e50", lw=.9)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{p}\n{short(info[p]['name'])}" for p in products], fontsize=8)
    ax.set_ylabel("系数值（件）", fontsize=8.6, labelpad=8)
    ax.grid(axis="y", alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    cnt = {lab: sum(1 for q in products if info[q]["beta"][i] > 0) for lab, i in idx.items()}
    ax.set_title("图 8　周末/节假日/促销的回归系数（基准组 = 周一、非节假日、非促销；括号内为系数为正的商品数）："
                 f"周末 {cnt['周末']}/10、节假日 {cnt['节假日']}/10、促销 {cnt['促销']}/10", fontsize=10)
    fig.tight_layout()
    p = OUT / "图8_日历系数.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return [p]


# ---------------------------------------------------------------- 图 9
def draw_fig9_scatter(info, products):
    """预测 vs 实际散点（140 点）：点越贴 45° 线越准。"""
    fig, ax = plt.subplots(figsize=(6.4, 5.6))
    all_p, all_a = [], []
    for pid in products:
        ax.scatter(info[pid]["actual"], info[pid]["pred"], s=26, alpha=.75, label=f"{pid} {short(info[pid]['name'])}")
    for pid in products:
        all_a += info[pid]["actual"]
        all_p += info[pid]["pred"]
    hi = max(all_a + all_p) + 2
    ax.plot([0, hi], [0, hi], color="#2c3e50", lw=1.0, ls="--", label="完美预测 y = x")
    mae, rmse, r2 = tp.metrics([float(v) for v in all_a], all_p)
    ax.set_xlim(0, hi)
    ax.set_ylim(0, hi)
    ax.set_xlabel("实际销量（件）", fontsize=9)
    ax.set_ylabel("预测销量（件）", fontsize=9)
    ax.grid(alpha=.25, lw=.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=6.6, frameon=False, loc="upper left", ncol=2)
    ax.set_title(f"图 9　测试集预测 vs 实际（{len(all_a)} 点）：MAE {mae:.2f} / RMSE {rmse:.2f} / R² {r2:.2f}", fontsize=10)
    fig.tight_layout()
    p = OUT / "图9_预测实际散点.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return [p]


if __name__ == "__main__":
    main()