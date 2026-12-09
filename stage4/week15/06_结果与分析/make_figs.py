# -*- coding: utf-8 -*-
"""第 15 周 · 结果图（图 1—图 3）

数据全部来自 03_数据文件/feature_dataset.csv（也就是数据库导出的那份），
不手写任何数字。运行：
    python make_figs.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent
CSV = HERE.parent / "03_数据文件" / "feature_dataset.csv"
OUT = HERE / "图"
OUT.mkdir(parents=True, exist_ok=True)

# 中文字体
for name in ("SimHei", "Microsoft YaHei", "SimSun"):
    try:
        font_manager.findfont(name, fallback_to_default=False)
        plt.rcParams["font.sans-serif"] = [name]
        break
    except Exception:
        continue
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150

df = pd.read_csv(CSV, encoding="utf-8-sig")
df["cal_date"] = pd.to_datetime(df["cal_date"])
TRAIN_END = pd.Timestamp("2026-11-25")

# ---------------- 图 1：全店日销量时序 ----------------
daily = df.groupby("cal_date").agg(qty=("qty", "sum")).reset_index()
holidays = df[df.is_holiday == 1].groupby("cal_date").agg(
    qty=("qty", "sum"), name=("holiday_name", "first")).reset_index()
promos = df[df.is_promo == 1].groupby("cal_date").agg(
    qty=("qty", "sum"), name=("promo_name", "first")).reset_index()

fig, ax = plt.subplots(figsize=(9.6, 4.2))
ax.plot(daily.cal_date, daily.qty, color="#2b6cb0", lw=1.6, marker="o", ms=2.6,
        label="全店日销量（件）")
ax.axvspan(TRAIN_END, daily.cal_date.max(), color="#f6ad55", alpha=0.16)
ax.axvline(TRAIN_END, color="#dd6b20", ls="--", lw=1.2)
ax.text(TRAIN_END, daily.qty.max() * 1.02, " 训练 / 测试分界 2026-11-25",
        color="#dd6b20", fontsize=9, va="top")
for _, r in holidays.iterrows():
    ax.scatter(r.cal_date, r.qty, color="#c53030", s=26, zorder=5)
ax.annotate("中秋", xy=(holidays.cal_date.iloc[0], holidays.qty.iloc[0]),
            xytext=(0, 12), textcoords="offset points", fontsize=9, color="#c53030")
ax.annotate("国庆 10-01~10-07", xy=(pd.Timestamp("2026-10-03"),
            daily.loc[daily.cal_date == pd.Timestamp("2026-10-03"), "qty"].iloc[0]),
            xytext=(-8, 16), textcoords="offset points", fontsize=9, color="#c53030")
for _, r in promos.iterrows():
    ax.annotate(str(r["name"]), xy=(r.cal_date, r.qty), xytext=(0, 8),
                textcoords="offset points", fontsize=9, color="#6b46c1")
    ax.scatter(r.cal_date, r.qty, color="#6b46c1", s=30, marker="^", zorder=5)
ax.set_title("图 1　近 90 天全店日销量：周末抬升、节假日成峰、双十一突出")
ax.set_xlabel("日期")
ax.set_ylabel("件")
ax.legend(loc="upper left", fontsize=9)
ax.grid(alpha=0.25, ls=":")
fig.autofmt_xdate(rotation=25)
fig.tight_layout()
fig.savefig(OUT / "图1_全店日销量时序.png")
plt.close(fig)

# ---------------- 图 2：分商品 train / test 日均 ----------------
g = df.groupby(["product_id", "product_name", "split_flag"]).qty.mean().unstack("split_flag")
g = g.sort_values("train")
fig, ax = plt.subplots(figsize=(8.4, 4.4))
y = range(len(g))
ax.barh([i + 0.2 for i in y], g["train"], height=0.38, color="#2b6cb0", label="训练期日均（76 天）")
ax.barh([i - 0.2 for i in y], g["test"], height=0.38, color="#ed8936", label="测试期日均（14 天）")
ax.set_yticks(list(y))
labels = [f"{p} {n}" for p, n in zip(g.index.get_level_values(0), g.index.get_level_values(1))]
ax.set_yticklabels(labels, fontsize=9)
for i, (tr, te) in enumerate(zip(g["train"], g["test"])):
    ax.text(tr + 0.15, i + 0.2, f"{tr:.2f}", va="center", fontsize=8, color="#2b6cb0")
    ax.text(te + 0.15, i - 0.2, f"{te:.2f}", va="center", fontsize=8, color="#c05621")
ax.set_title("图 2　10 个商品的训练期 / 测试期日均销量（件/天）")
ax.set_xlabel("日均销量（件）")
ax.legend(fontsize=9, loc="lower right")
ax.grid(axis="x", alpha=0.25, ls=":")
fig.tight_layout()
fig.savefig(OUT / "图2_分商品日均销量.png")
plt.close(fig)

# ---------------- 图 3：慢动销商品补 0 的证据 ----------------
slow = df[df.product_id == "P0009"].sort_values("cal_date")
zeros = int((slow.qty == 0).sum())
fig, ax = plt.subplots(figsize=(9.6, 3.6))
for d in slow.loc[slow.qty == 0, "cal_date"]:
    ax.axvspan(d - pd.Timedelta(hours=12), d + pd.Timedelta(hours=12),
               color="#cbd5e0", alpha=0.85, lw=0)
ax.bar(slow.cal_date, slow.qty, color="#2b6cb0", width=0.55)
ax.set_ylim(-0.1, max(2, slow.qty.max() + 0.5))
ax.set_title(f"图 3　P0009 得力订书机：{zeros} 天零销量（灰色竖带）也各占一行，不能缺行")
ax.set_xlabel("日期")
ax.set_ylabel("件")
ax.grid(axis="y", alpha=0.25, ls=":")
fig.autofmt_xdate(rotation=25)
fig.tight_layout()
fig.savefig(OUT / "图3_慢动销商品补零.png")
plt.close(fig)

print("图 1—图 3 已生成：")
for p in sorted(OUT.glob("*.png")):
    print(f"  {p.name}  {p.stat().st_size/1024:.1f} KB")
print(f"零销量行数：{int((df.qty == 0).sum())} / {len(df)}")