# -*- coding: utf-8 -*-
"""第 15 周 · 数据集就绪检查（不连数据库，只查交付的 CSV）

目的：给第 16 周建模前的最后一道关。质量检查 SQL 验证的是"库里那张表"，
这个脚本验证的是"真正要拿去训练的三个 CSV 文件"——两者都过，才说明交付物本身可用。

检查内容：
  1. 结构统一：三个文件列名与顺序完全一致，且等于预期 22 列
  2. 日期连续：每商品覆盖窗口内每一天，不缺天、不越界、不重复
  3. 统计标签明确：星期/周末/节假日/促销标记与日期自洽，split_flag 无交叉
  4. 指标自洽：amount = qty × 售价；qty_ma7 / qty_lag1 / qty_lag7 可从 qty 复算出来
  5. 汇总口径：总销量 5,005 件、总金额 18,022.50 元

运行：
    python 05_质量检查\\check_dataset_ready.py
输出：
    控制台 PASS/FAIL 清单（FAIL 会让退出码为 1）
"""
import argparse
import csv
import datetime as dt
import sys
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

# 两版数据集的口径常量：v1 是第 15 周交付快照，v2 是把窗口延到 2026-12-17 的当前版本
PROFILES = {
    "v1": {"rows": 900, "train": 760, "test": 140, "days": 90,
           "qty": 5005, "amount": Decimal("18022.50")},
    "v2": {"rows": 980, "train": 840, "test": 140, "days": 98,
           "qty": 5504, "amount": Decimal("19863.00")},
}

parser = argparse.ArgumentParser(description="第 15 周数据集就绪检查（只看 CSV）")
parser.add_argument("--data-dir", default=str(BASE / "03_数据文件"), help="CSV 所在目录")
parser.add_argument("--profile", default="v1", choices=sorted(PROFILES), help="口径版本")
args = parser.parse_args()
DATA = Path(args.data_dir).resolve()
P = PROFILES[args.profile]

EXPECTED_COLS = [
    "product_id", "product_name", "category_name", "sale_price",
    "cal_date", "day_index", "day_of_week", "dow_name",
    "is_weekend", "is_holiday", "holiday_name", "is_promo", "promo_name",
    "qty", "amount", "order_cnt", "end_qty", "min_threshold",
    "qty_lag1", "qty_lag7", "qty_ma7", "split_flag",
]
DOW_NAME = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日"}

results = []


def check(name, ok, detail=""):
    results.append((ok, name, detail))


def load(fname):
    with (DATA / fname).open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return reader.fieldnames, rows


def to_int(v):
    return None if v in ("", None) else int(v)


def to_dec(v):
    return None if v in ("", None) else Decimal(v)


fieldnames = {}
rows = {}
for f in ("feature_dataset.csv", "train.csv", "test.csv"):
    fieldnames[f], rows[f] = load(f)

# ---------- 1. 结构统一 ----------
for f in ("feature_dataset.csv", "train.csv", "test.csv"):
    check(f"{f} 列名与顺序 = 约定 22 列", fieldnames[f] == EXPECTED_COLS,
          "" if fieldnames[f] == EXPECTED_COLS else f"实际 {fieldnames[f]}")

# ---------- 2. 行数与日期 ----------
full = rows["feature_dataset.csv"]
tr = rows["train.csv"]
te = rows["test.csv"]
check(f"行数 {P['rows']} / {P['train']} / {P['test']}",
      (len(full), len(tr), len(te)) == (P["rows"], P["train"], P["test"]),
      f"实际 {len(full)} / {len(tr)} / {len(te)}")

dates_full = sorted({r["cal_date"] for r in full})
check(f"日期数 {P['days']} 天", len(dates_full) == P["days"], f"实际 {len(dates_full)}")
check("商品数 10 个", len({r["product_id"] for r in full}) == 10)

# 每商品日期连续、不缺天
expected_dates = [dt.date.fromisoformat(dates_full[0]) + dt.timedelta(days=i) for i in range(P["days"])]
missing = []
for pid in sorted({r["product_id"] for r in full}):
    got = sorted(r["cal_date"] for r in full if r["product_id"] == pid)
    if got != [d.isoformat() for d in expected_dates]:
        missing.append(pid)
check(f"每商品 {P['days']} 天连续无缺天", not missing,
      "" if not missing else f"异常商品 {missing}")

# 主键唯一
keys = [(r["product_id"], r["cal_date"]) for r in full]
check("商品×日期唯一（无重复行）", len(keys) == len(set(keys)),
      f"重复 {len(keys) - len(set(keys))} 行")

# ---------- 3. 划分不交叉 ----------
tr_dates = [r["cal_date"] for r in tr]
te_dates = [r["cal_date"] for r in te]
check("train 最大日期 < test 最小日期", max(tr_dates) < min(te_dates),
      f"train 至 {max(tr_dates)}，test 自 {min(te_dates)}")
check("train ∪ test = 全量且无交集", len(tr) + len(te) == len(full) and not (set(tr_dates) & set(te_dates)))
check("split_flag 与文件归属一致",
      all(r["split_flag"] == "train" for r in tr) and all(r["split_flag"] == "test" for r in te))

# ---------- 4. 统计标签自洽 ----------
bad_dow, bad_weekend, bad_holiday, bad_promo, bad_qty = [], [], [], [], []
for r in full:
    d = dt.date.fromisoformat(r["cal_date"])
    dow = d.isoweekday()
    if to_int(r["day_of_week"]) != dow or r["dow_name"] != DOW_NAME[dow]:
        bad_dow.append(r["cal_date"])
    if to_int(r["is_weekend"]) != (1 if dow >= 6 else 0):
        bad_weekend.append(r["cal_date"])
    if to_int(r["is_holiday"]) == 1 and not r["holiday_name"]:
        bad_holiday.append(r["cal_date"])
    if to_int(r["is_promo"]) == 1 and not r["promo_name"]:
        bad_promo.append(r["cal_date"])
    q = to_int(r["qty"])
    if q is None or q < 0 or str(q) != str(r["qty"]):
        bad_qty.append(r["cal_date"])

check("day_of_week / dow_name 与日期一致", not bad_dow, f"异常 {len(bad_dow)} 行")
check("is_weekend 与星期几一致", not bad_weekend, f"异常 {len(bad_weekend)} 行")
check("is_holiday=1 时 holiday_name 非空", not bad_holiday, f"异常 {len(bad_holiday)} 行")
check("is_promo=1 时 promo_name 非空", not bad_promo, f"异常 {len(bad_promo)} 行")
check("qty 全是非负整数、无空值", not bad_qty, f"异常 {len(bad_qty)} 行")

# ---------- 5. 指标自洽 ----------
bad_amt = []
for r in full:
    if abs(to_dec(r["amount"]) - to_int(r["qty"]) * to_dec(r["sale_price"])) > Decimal("0.005"):
        bad_amt.append(r["cal_date"])
check("amount = qty × sale_price", not bad_amt, f"异常 {len(bad_amt)} 行")

bad_lag1, bad_lag7, bad_ma7, bad_cnt = [], [], [], []
for pid in sorted({r["product_id"] for r in full}):
    series = sorted([r for r in full if r["product_id"] == pid], key=lambda x: x["cal_date"])
    q = [to_int(x["qty"]) for x in series]
    for i, r in enumerate(series):
        if to_int(r["qty_lag1"]) != (q[i - 1] if i >= 1 else None):
            bad_lag1.append((pid, r["cal_date"]))
        if to_int(r["qty_lag7"]) != (q[i - 7] if i >= 7 else None):
            bad_lag7.append((pid, r["cal_date"]))
        expect = None if i < 7 else (sum(q[i - 7:i]) / Decimal(7)).quantize(Decimal("0.01"))
        got = to_dec(r["qty_ma7"])
        if (expect is None) != (got is None) or (expect is not None and abs(expect - got) > Decimal("0.005")):
            bad_ma7.append((pid, r["cal_date"], str(expect), str(got)))
        oc = to_int(r["order_cnt"])
        if (q[i] > 0) != (oc > 0) or oc > q[i]:
            bad_cnt.append((pid, r["cal_date"]))

check("qty_lag1 可由 qty 复算", not bad_lag1, f"异常 {len(bad_lag1)} 行")
check("qty_lag7 可由 qty 复算", not bad_lag7, f"异常 {len(bad_lag7)} 行")
check("qty_ma7 可由 qty 复算（2 位小数）", not bad_ma7,
      "" if not bad_ma7 else f"异常 {len(bad_ma7)} 行，例 {bad_ma7[:2]}")
check("order_cnt 与 qty 同步", not bad_cnt, f"异常 {len(bad_cnt)} 行")

# ---------- 6. 汇总口径 ----------
total_qty = sum(to_int(r["qty"]) for r in full)
total_amt = sum(to_dec(r["amount"]) for r in full)
check(f"总销量 {P['qty']:,} 件", total_qty == P["qty"], f"实际 {total_qty}")
check(f"总金额 {P['amount']:,} 元", total_amt == P["amount"], f"实际 {total_amt}")

# ---------- 输出 ----------
print("=" * 62)
print(f"第 15 周 数据集就绪检查（只看交付的 CSV，不连数据库）· 口径 {args.profile} · {DATA}")
print("=" * 62)
for ok, name, detail in results:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"　{detail}" if detail else ""))
passed = sum(1 for ok, _, _ in results if ok)
print("-" * 62)
print(f"共 {len(results)} 项：PASS {passed}，FAIL {len(results) - passed}")
print(f"汇总：{len(full)} 行 / {total_qty} 件 / {total_amt} 元；"
      f"训练 {len(tr)} 行、测试 {len(te)} 行")
sys.exit(0 if passed == len(results) else 1)