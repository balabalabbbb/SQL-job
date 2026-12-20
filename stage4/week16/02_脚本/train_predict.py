# -*- coding: utf-8 -*-
"""
第 16 周：按商品训练简单线性回归，预测次日销量，并把运行信息、预测结果和补货建议写回 SQL Server。

整体流程（每一步都在控制台有输出，便于截图取证）：
  1. 从 retail_ml.dbo.feature_dataset 读入第 15 周的每日销量数据集（10 商品 × 90 天）；
  2. 按商品建模型：特征 = 星期哑变量（周二—周五）、周末标记、节假日标记、促销标记、
     前一日销量 lag1、近 7 日均值 ma7；因变量 = 当日销量 qty；
  3. 评估：只用 split_flag='train' 的 76 天拟合，用其后 14 天（11-26 ~ 12-09）做测试，
     与"昨日销量""7 日均值"两个朴素基线对比；
  4. 预测次日（数据最后一天 + 1）：特征里的 lag1/ma7 只用到 12-09 及更早，不碰未来；
  5. 补货建议 = max(0, 向上取整(非负预测) + 安全库存 - 当前库存)；
  6. 写回：prediction_run 记这次运行，prediction_result 记 10 条预测；
     失败时事务回滚，并写一条 status='失败' 的运行记录，不留下半套数据。

为什么是纯 Python 实现 OLS：本机没有 numpy / scikit-learn / pyodbc，
数据库读写统一走 sqlcmd（导出用 -W -s "|"，写回用生成好的 .sql 文件），
这样"输入来自数据库、输出写回数据库"是真的，且不依赖任何第三方包。

用法：
  python 02_脚本\\train_predict.py                     # 正常一轮
  python 02_脚本\\train_predict.py --no-write          # 只算不写库（核对用）
  python 02_脚本\\train_predict.py --simulate-failure  # 故意制造写库失败，验证失败留痕
  python 02_脚本\\train_predict.py --ridge 1e-6        # 调正规方程的岭项（默认 1e-8）
"""

import argparse
import csv
import hashlib
import math
import os
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

# ----------------------------------------------------------------------------
# 运行配置（写进 prediction_run，便于追溯）
# ----------------------------------------------------------------------------
SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
if not os.path.exists(SQLCMD):
    SQLCMD = "sqlcmd"
SERVER = r"localhost\SQLEXPRESS"
DB = "retail_ml"
SCRIPT_VERSION = "week16-train_predict v1.0"
MODEL_NAME = "per-product OLS (pure python, normal equations + tiny ridge)"
FEATURE_LIST = "intercept,d_Tue,d_Wed,d_Thu,d_Fri,is_weekend,is_holiday,is_promo,qty_lag1,qty_ma7"
SAFETY_RULE = "安全库存 = 库存快照的 min_threshold（日均强度×6，下限 10）"
DEFAULT_RIDGE = 1e-8
PREDICT_AHEAD_DAYS = 1

# 取整与舍入统一口径（审计脚本用同一套规则复算，避免“训练端 round + 审计端 HALF_UP”不一致）：
#   1) 原始预测先量化到 6 位小数（HALF_UP），CSV 与库都按 6 位小数保存；
#   2) 非负截断后，向上取整得到 pred_qty_int；
#   3) pred_qty 由同一个 6 位小数值量化到 2 位小数（HALF_UP）。
Q6 = Decimal("0.000001")
Q2 = Decimal("0.01")


def q6(v):
    return Decimal(str(v)).quantize(Q6, rounding=ROUND_HALF_UP)


def q2(v):
    return Decimal(str(v)).quantize(Q2, rounding=ROUND_HALF_UP)


def ceil_qty(v):
    return int(max(Decimal(0), q6(v)).to_integral_value(rounding=ROUND_CEILING))

BASE = Path(__file__).resolve().parents[1]        # .../stage4/week16
OUT_DIR = BASE / "03_结果"
OUT_DIR.mkdir(parents=True, exist_ok=True)


# ----------------------------------------------------------------------------
# 与数据库打交道的两个小工具（全部走 sqlcmd，不依赖 pyodbc）
# ----------------------------------------------------------------------------
def _sqlcmd(args):
    """运行 sqlcmd，返回 (exit_code, stdout, stderr)。统一 UTF-8 处理，避免中文乱码。"""
    cmd = [SQLCMD, "-S", SERVER, "-E", "-d", DB, "-f", "65001"] + args
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def query(sql):
    """执行只读查询，返回去掉表头/统计行的数据行（管道符分隔的字符串列表）。"""
    fd, path = tempfile.mkstemp(suffix=".sql")
    os.close(fd)
    try:
        Path(path).write_text(sql, encoding="utf-8")
        code, out, err = _sqlcmd(["-i", path, "-W", "-s", "|", "-h", "-1"])
    finally:
        os.unlink(path)
    if code != 0:
        raise RuntimeError(f"查询失败（exit={code}）：{err.strip() or out.strip()}")
    rows = []
    for line in out.splitlines():
        s = line.strip()
        if not s or s.startswith("(") and "行受影响" in s:
            continue
        if set(s) <= {"-", "|", " "}:
            continue
        rows.append(line)
    return rows


def run_sql_script(text):
    """执行一段可能带事务的写操作脚本，返回 (exit_code, stdout, stderr)。"""
    fd, path = tempfile.mkstemp(suffix=".sql")
    os.close(fd)
    try:
        Path(path).write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        return _sqlcmd(["-i", path, "-b"])
    finally:
        os.unlink(path)


def sql_str(s):
    return "N'" + str(s).replace("'", "''") + "'"


# ----------------------------------------------------------------------------
# 线性代数：正规方程 + 部分主元高斯消元（带极小岭项）
# ----------------------------------------------------------------------------
def solve_normal_equations(X, y, ridge):
    """解 (X'X + λI)β = X'y。λ 只加在非截距项上，量级按特征平方和的均值缩放。"""
    n, p = len(X), len(X[0])
    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for i in range(n):
        xi, yi = X[i], y[i]
        for a in range(p):
            xa = xi[a]
            if xa == 0.0:
                continue
            xty[a] += xa * yi
            row = xtx[a]
            for b in range(a, p):
                row[b] += xa * xi[b]
    for a in range(p):
        for b in range(a + 1, p):
            xtx[b][a] = xtx[a][b]
    scale = sum(xtx[a][a] for a in range(1, p)) / max(1, p - 1)
    lam = ridge * scale
    for a in range(1, p):
        xtx[a][a] += lam

    # 增广矩阵 + 部分主元高斯消元
    aug = [xtx[i][:] + [xty[i]] for i in range(p)]
    for col in range(p):
        pivot = max(range(col, p), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise RuntimeError(f"正规方程在列 {col} 上奇异，请调大 --ridge")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        pv = aug[col][col]
        for r in range(col + 1, p):
            f = aug[r][col] / pv
            if f == 0.0:
                continue
            for c in range(col, p + 1):
                aug[r][c] -= f * aug[col][c]
    beta = [0.0] * p
    for r in range(p - 1, -1, -1):
        s = aug[r][p] - sum(aug[r][c] * beta[c] for c in range(r + 1, p))
        beta[r] = s / aug[r][r]
    return beta


def dot(beta, x):
    return sum(b * v for b, v in zip(beta, x))


def metrics(actual, pred):
    n = len(actual)
    mae = sum(abs(a - p) for a, p in zip(actual, pred)) / n
    rmse = math.sqrt(sum((a - p) ** 2 for a, p in zip(actual, pred)) / n)
    mean = sum(actual) / n
    ss_tot = sum((a - mean) ** 2 for a in actual)
    ss_res = sum((a - p) ** 2 for a, p in zip(actual, pred))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return mae, rmse, r2


# ----------------------------------------------------------------------------
# 数据读取与特征构造
# ----------------------------------------------------------------------------
DATA_SQL = """
SET NOCOUNT ON;
SELECT product_id, product_name,
       CONVERT(varchar(10), cal_date, 23)                    AS cal_date,
       day_of_week, is_weekend, is_holiday, is_promo, qty,
       end_qty, min_threshold,
       ISNULL(CONVERT(varchar(20), qty_lag1), 'NULL')        AS lag1,
       ISNULL(FORMAT(qty_ma7, '0.00'), 'NULL')               AS ma7,
       split_flag
FROM dbo.feature_dataset
ORDER BY product_id, cal_date;
"""

CAL_SQL = """
SET NOCOUNT ON;
SELECT CONVERT(varchar(10), cal_date, 23), day_of_week, is_weekend, is_holiday, is_promo,
       ISNULL(holiday_name, ''), ISNULL(promo_name, '')
FROM dbo.dim_calendar
WHERE cal_date = '{d}';
"""


def load_rows():
    rows = []
    for line in query(DATA_SQL):
        f = line.split("|")
        if len(f) < 13:
            continue
        rows.append({
            "product_id": f[0].strip(),
            "product_name": f[1].strip(),
            "cal_date": date.fromisoformat(f[2].strip()),
            "dow": int(f[3]),
            "is_weekend": int(f[4]),
            "is_holiday": int(f[5]),
            "is_promo": int(f[6]),
            "qty": int(f[7]),
            "end_qty": int(f[8]),
            "min_threshold": int(f[9]),
            "lag1": None if f[10].strip() == "NULL" else float(f[10]),
            "ma7": None if f[11].strip() == "NULL" else float(f[11]),
            "split": f[12].strip(),
        })
    if not rows:
        raise RuntimeError("没有读到 feature_dataset，先确认第 15 周的数据集是否存在")
    return rows


def feature_vector(dow, is_weekend, is_holiday, is_promo, lag1, ma7):
    """10 维特征。

    星期用 4 个哑变量（周二—周五）而不是 7 个：周六、周日合并成一个周末哑变量，
    这样"星期"和"周末标记"能同时进模型又不至于完全共线（周一是基准组）。
    """
    return [1.0,
            1.0 if dow == 2 else 0.0,
            1.0 if dow == 3 else 0.0,
            1.0 if dow == 4 else 0.0,
            1.0 if dow == 5 else 0.0,
            float(is_weekend), float(is_holiday), float(is_promo),
            float(lag1), float(ma7)]


def data_fingerprint(rows):
    """数据指纹：行数 + 日期范围 + 内容 SHA256，写进 prediction_run 说明"用的是哪份数据"。"""
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda x: (x["product_id"], x["cal_date"])):
        h.update(f'{r["product_id"]}|{r["cal_date"]}|{r["qty"]}|{r["lag1"]}|{r["ma7"]}\n'.encode())
    dates = [r["cal_date"] for r in rows]
    return f"feature_dataset rows={len(rows)} {min(dates)}~{max(dates)} sha256={h.hexdigest()[:16]}"


def script_sha():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


# ----------------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="第16周：按商品线性回归预测次日销量并写回数据库")
    ap.add_argument("--no-write", action="store_true", help="只计算，不写回数据库")
    ap.add_argument("--simulate-failure", action="store_true", help="故意写一个不存在的商品，验证失败回滚与失败留痕")
    ap.add_argument("--ridge", type=float, default=DEFAULT_RIDGE, help="正规方程的岭项系数")
    ap.add_argument("--out-dir", default=None,
                    help="结果输出目录；默认 03_结果，另存跑可用 03_结果/v2 避免覆盖已有证据")
    args = ap.parse_args()

    global OUT_DIR
    if args.out_dir:
        OUT_DIR = Path(args.out_dir).resolve()
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    print("=" * 78)
    print(f"第16周 · 简单线性回归预测    {datetime.now():%Y-%m-%d %H:%M:%S}")
    print("=" * 78)

    # ---- 1. 读数据 --------------------------------------------------------
    rows = load_rows()
    dates = sorted({r["cal_date"] for r in rows})
    products = sorted({r["product_id"] for r in rows})
    print(f"[1] 读入数据集：{len(rows)} 行 / {len(products)} 商品 / {len(dates)} 天（{dates[0]} ~ {dates[-1]}）")

    usable = [r for r in rows if r["lag1"] is not None and r["ma7"] is not None]
    dropped = len(rows) - len(usable)
    print(f"    可用行（lag1、ma7 齐备）：{len(usable)} 行；因前 7 天缺滞后特征丢弃 {dropped} 行")
    if dropped:
        print(f"    —— 这是第 15 周就写明的结构性空值，不是数据缺失")

    train_end = max(r["cal_date"] for r in rows if r["split"] == "train")
    test_start = train_end + timedelta(days=1)
    predict_date = dates[-1] + timedelta(days=PREDICT_AHEAD_DAYS)
    print(f"[2] 切分：训练 ≤ {train_end}，测试 {test_start} ~ {dates[-1]}（按时间，不随机打乱）")
    print(f"    预测目标日：{predict_date}（数据最后一天 + {PREDICT_AHEAD_DAYS} 天）")

    cal = query(CAL_SQL.format(d=predict_date.isoformat()))
    if not cal:
        raise RuntimeError(f"dim_calendar 里没有 {predict_date} 的日历行，无法构造次日特征")
    cf = cal[0].split("|")
    next_dow, next_we, next_hol, next_promo = int(cf[1]), int(cf[2]), int(cf[3]), int(cf[4])
    print(f"    次日日历特征：day_of_week={next_dow}（{['一','二','三','四','五','六','日'][next_dow-1]}）"
          f" 周末={next_we} 节假日={next_hol} 促销={next_promo}")

    # ---- 2. 逐商品训练 / 评估 --------------------------------------------
    print(f"[3] 逐商品拟合（{len(FEATURE_LIST.split(','))} 个特征），测试集评估 + 基线对比")
    print("-" * 78)
    header = f'{"商品":<6}{"训练":>6}{"测试":>6}{"MAE":>8}{"RMSE":>8}{"R2":>8}{"基线MAE(lag1)":>14}{"基线MAE(ma7)":>14}'
    print(header)
    print("-" * 78)

    per_product = {}
    for pid in products:
        pr = [r for r in usable if r["product_id"] == pid]
        tr = [r for r in pr if r["cal_date"] <= train_end]
        te = [r for r in pr if r["cal_date"] > train_end]
        Xtr = [feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in tr]
        ytr = [float(r["qty"]) for r in tr]
        beta_eval = solve_normal_equations(Xtr, ytr, args.ridge)

        Xte = [feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in te]
        yte = [float(r["qty"]) for r in te]
        pred_te = [max(0.0, dot(beta_eval, x)) for x in Xte]
        mae, rmse, r2 = metrics(yte, pred_te)
        base_lag1 = sum(abs(r["qty"] - r["lag1"]) for r in te) / len(te)
        base_ma7 = sum(abs(r["qty"] - r["ma7"]) for r in te) / len(te)

        # 生产模型：把 90 天里可用的行全部用上，再预测次日
        Xall = [feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in pr]
        yall = [float(r["qty"]) for r in pr]
        beta_full = solve_normal_equations(Xall, yall, args.ridge)

        last7 = [r["qty"] for r in sorted(pr, key=lambda x: x["cal_date"])[-7:]]
        lag1_next = float(sorted(pr, key=lambda x: x["cal_date"])[-1]["qty"])
        ma7_next = sum(last7) / 7.0
        x_next = feature_vector(next_dow, next_we, next_hol, next_promo, lag1_next, ma7_next)
        raw = dot(beta_full, x_next)

        last_row = sorted(pr, key=lambda x: x["cal_date"])[-1]
        per_product[pid] = {
            "product_name": last_row["product_name"],
            "train_rows": len(tr), "test_rows": len(te),
            "pred_raw": raw, "pred_nonneg": max(0.0, raw),
            "lag1_next": lag1_next, "ma7_next": ma7_next,
            "cur_stock": last_row["end_qty"], "safety": last_row["min_threshold"],
            "mae": mae, "rmse": rmse, "r2": r2,
            "base_lag1": base_lag1, "base_ma7": base_ma7,
        }
        flag = "  ← 优于两个基线" if (mae < base_lag1 and mae < base_ma7) else ""
        print(f'{pid:<8}{len(tr):>5}{len(te):>6}{mae:>8.2f}{rmse:>8.2f}{r2:>8.2f}{base_lag1:>13.2f}{base_ma7:>14.2f}{flag}')

    # 汇总
    all_mae = sum(v["mae"] for v in per_product.values()) / len(per_product)
    all_rmse = sum(v["rmse"] for v in per_product.values()) / len(per_product)
    all_base1 = sum(v["base_lag1"] for v in per_product.values()) / len(per_product)
    all_base7 = sum(v["base_ma7"] for v in per_product.values()) / len(per_product)
    better = sum(1 for v in per_product.values() if v["mae"] < v["base_lag1"] and v["mae"] < v["base_ma7"])
    print("-" * 78)
    print(f"平均 MAE：模型 {all_mae:.2f} 件 / 基线 lag1 {all_base1:.2f} / 基线 ma7 {all_base7:.2f}")
    print(f"优于两个基线的商品：{better}/{len(per_product)}")

    # ---- 3. 次日预测与补货建议 ------------------------------------------
    print("[4] 次日预测与补货建议：max(0, 向上取整(预测) + 安全库存 - 当前库存)")
    print("-" * 78)
    print(f'{"商品":<8}{"lag1":>6}{"ma7":>7}{"原始预测":>10}{"非负":>7}{"取整":>6}{"库存":>6}{"安全":>6}{"建议补货":>9}')
    print("-" * 78)
    results = []
    for pid in products:
        v = per_product[pid]
        raw6 = q6(v["pred_raw"])
        pred_int = ceil_qty(raw6)
        pred_qty = q2(max(Decimal(0), raw6))
        suggest = max(0, pred_int + v["safety"] - v["cur_stock"])
        results.append({
            "product_id": pid, "product_name": v["product_name"],
            "pred_raw": v["pred_raw"], "pred_raw6": raw6, "pred_qty": pred_qty,
            "pred_int": pred_int, "cur_stock": v["cur_stock"], "safety": v["safety"],
            "suggest": suggest, "mae": v["mae"], "rmse": v["rmse"], "r2": v["r2"],
            "lag1_used": v["lag1_next"], "ma7_used": v["ma7_next"],
            "train_rows": v["train_rows"], "test_rows": v["test_rows"],
        })
        print(f'{pid:<8}{v["lag1_next"]:>6.0f}{v["ma7_next"]:>7.2f}{v["pred_raw"]:>10.2f}'
              f'{v["pred_nonneg"]:>7.2f}{pred_int:>6}{v["cur_stock"]:>6}{v["safety"]:>6}{suggest:>9}')

    zero = sum(1 for r in results if r["suggest"] == 0)
    print("-" * 78)
    print(f"建议补货为 0 的商品：{zero}/{len(results)}（库存 200+ 件、远高于安全库存，符合“库存充足补 0”的规则）")

    # 落盘 CSV（无论是否写库都输出，便于先看数再决定写）
    csv_path = OUT_DIR / "预测结果.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["product_id", "product_name", "predict_date", "lag1_used", "ma7_used",
                    "pred_qty_raw", "pred_qty",
                    "pred_qty_int", "cur_stock", "safety_stock", "suggest_qty",
                    "test_mae", "test_rmse", "test_r2", "train_rows", "test_rows"])
        for r in results:
            w.writerow([r["product_id"], r["product_name"], predict_date.isoformat(),
                        f'{r["lag1_used"]:.0f}', f'{r["ma7_used"]:.2f}',
                        f'{float(r["pred_raw6"]):.6f}', f'{float(r["pred_qty"]):.2f}', r["pred_int"],
                        r["cur_stock"], r["safety"], r["suggest"],
                        f'{r["mae"]:.3f}', f'{r["rmse"]:.3f}', f'{r["r2"]:.4f}',
                        r["train_rows"], r["test_rows"]])
    print(f"[5] 已写出 {csv_path.name}")

    # 情景演练：本库库存一直在 200 件以上（第 15 周设定每周一补到 240），
    # 按任务公式算出来全是 0。为了证明公式在缺货时确实会给正数，
    # 这里再用两个假设库存算一遍，单独存文件，不写库、不影响正式结果。
    scen_path = OUT_DIR / "补货建议_情景演练.csv"
    with open(scen_path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["product_id", "product_name", "predict_date", "pred_qty_int", "safety_stock",
                    "情景A_库存0_建议量", "情景B_库存等于安全库存_建议量", "情景C_库存安全库存+预测_建议量"])
        for r in results:
            a = r["pred_int"] + r["safety"] - 0
            b = max(0, r["pred_int"] + r["safety"] - r["safety"])
            c = max(0, r["pred_int"] + r["safety"] - (r["safety"] + r["pred_int"]))
            w.writerow([r["product_id"], r["product_name"], predict_date.isoformat(),
                        r["pred_int"], r["safety"], a, b, c])
    print(f"    情景演练另存 {scen_path.name}（库存为 0 / 等于安全库存 / 安全库存+预测 三种假设）")

    # 评估明细另存一份，报告里的数字都能从这里复算
    eval_path = OUT_DIR / "测试集评估.txt"
    with open(eval_path, "w", encoding="utf-8") as fh:
        fh.write(f"评估方式：训练 ≤ {train_end}（每商品 {results[0]['train_rows']} 行），测试 {test_start} ~ {dates[-1]}（每商品 {results[0]['test_rows']} 行）\n")
        fh.write("指标均在测试集上计算；pred 为截断到 0 之后的预测值\n")
        fh.write(f'{"product_id":<9}{"MAE":>7}{"RMSE":>8}{"R2":>8}{"基线lag1":>10}{"基线ma7":>10}\n')
        for pid in products:
            v = per_product[pid]
            fh.write(f'{pid:<9}{v["mae"]:>7.2f}{v["rmse"]:>8.2f}{v["r2"]:>8.2f}{v["base_lag1"]:>10.2f}{v["base_ma7"]:>10.2f}\n')
        fh.write(f'\n平均：MAE {all_mae:.2f} / RMSE {all_rmse:.2f} / 基线lag1 {all_base1:.2f} / 基线ma7 {all_base7:.2f}\n')
        fh.write(f"优于两个基线的商品数：{better}/{len(per_product)}\n")

    if args.no_write:
        print("[6] --no-write：跳过写库。以上结果仅落 CSV。")
        print(f"    总耗时 {time.time() - t0:.1f}s")
        return

    # ---- 4. 写回数据库 ---------------------------------------------------
    fp = data_fingerprint(rows)
    sha = script_sha()
    train_start = min(r["cal_date"] for r in usable)

    values_final = []
    for i, r in enumerate(results):
        pid = r["product_id"]
        if args.simulate_failure and i == 3:
            pid = "P9999"     # 不存在的商品：触发外键错误，验证回滚与失败留痕
        values_final.append(
            f"(@rid, {sql_str(pid)}, '{predict_date.isoformat()}', {r['lag1_used']:.2f}, {r['ma7_used']:.2f}, "
            f"{float(r['pred_raw6']):.6f}, {float(r['pred_qty']):.2f}, "
            f"{r['pred_int']}, {r['cur_stock']}, {r['safety']}, {r['suggest']}, "
            f"{r['mae']:.3f}, {r['rmse']:.3f}, {r['r2']:.4f})")

    run_sql = f"""
SET NOCOUNT ON;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRAN;
    INSERT INTO dbo.prediction_run
        (predict_date, train_start, train_end, train_rows, test_rows, model_name,
         feature_list, safety_rule, data_version, script_sha, status)
    VALUES ('{predict_date.isoformat()}', '{train_start.isoformat()}',
            '{train_end.isoformat()}', {results[0]['train_rows']}, {results[0]['test_rows']},
            {sql_str(MODEL_NAME)}, {sql_str(FEATURE_LIST)}, {sql_str(SAFETY_RULE)},
            {sql_str(fp)}, '{sha}', '成功');
    DECLARE @rid int = CAST(SCOPE_IDENTITY() AS int);
    INSERT INTO dbo.prediction_result
        (run_id, product_id, predict_date, lag1_used, ma7_used, pred_qty_raw, pred_qty, pred_qty_int,
         cur_stock, safety_stock, suggest_qty, test_mae, test_rmse, test_r2)
    VALUES
    {",\n    ".join(values_final)};
    COMMIT;
    SELECT @rid AS run_id;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK;
    THROW;
END CATCH
"""

    sql_file = OUT_DIR / "写回脚本.sql" if not args.simulate_failure else OUT_DIR / "写回脚本_失败演示.sql"
    sql_file.write_text(run_sql, encoding="utf-8")

    print(f"[6] 写回数据库（事务）：{sql_file.name}")
    code, out, err = run_sql_script(run_sql)
    if code == 0:
        run_id = None
        for line in out.splitlines():
            s = line.strip()
            if s.isdigit():
                run_id = int(s)
                break
        print(f"    写回成功：run_id = {run_id}，{len(results)} 条预测")
        print(f"    data_version = {fp}")
        print(f"    script_sha   = {sha[:16]}…")
    else:
        msg = (err.strip() or out.strip()).replace("\r", " ")
        msg400 = msg[:380]
        print(f"    写回失败（exit={code}），事务已回滚：{msg400[:160]}")
        fail_sql = f"""
SET NOCOUNT ON;
INSERT INTO dbo.prediction_run
    (predict_date, train_start, train_end, train_rows, test_rows, model_name,
     feature_list, safety_rule, data_version, script_sha, status, error_msg)
VALUES ('{predict_date.isoformat()}', '{min(r['cal_date'] for r in usable).isoformat()}',
        '{train_end.isoformat()}', {results[0]['train_rows']}, {results[0]['test_rows']},
        {sql_str(MODEL_NAME)}, {sql_str(FEATURE_LIST)}, {sql_str(SAFETY_RULE)},
        {sql_str(fp)}, '{sha}', '失败', {sql_str(msg400)});
SELECT CAST(SCOPE_IDENTITY() AS int) AS run_id;
"""
        c2, o2, e2 = run_sql_script(fail_sql)
        rid = next((l.strip() for l in o2.splitlines() if l.strip().isdigit()), "?")
        print(f"    已写入失败运行记录：run_id = {rid}（status='失败'，error_msg 已留痕）")
        sys.exit(1)

    print(f"    总耗时 {time.time() - t0:.1f}s")
    print("=" * 78)


if __name__ == "__main__":
    main()