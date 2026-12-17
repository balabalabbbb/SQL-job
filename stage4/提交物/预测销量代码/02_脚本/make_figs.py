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

    for p in (p1, p2, p3):
        print(f"saved {p.name} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()