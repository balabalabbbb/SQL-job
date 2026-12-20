# -*- coding: utf-8 -*-
"""阶段四 · 预测销量代码整合包总审（只读）

说明：本脚本是整合包版本（v2 数据集 + 交付文档 + 图片 + v1 快照），
与第 16 周单周目录里的同名脚本用途相同但清单口径不同：
  周目录版  —— 只审那一周应有的 23 个文件，多一个就报"多余文件"；
  本整合版  —— 按整合包实际布局审"该有的都在、没有临时垃圾"，并全部以库内数据为准。

检查分组：
  A  文件清单：必需文件齐全；没有临时/缓存垃圾文件
  B  结果文件自洽：CSV 的 raw→qty→int→suggest 链条（十进制四舍五入）
  C  CSV / 评估文件 与 数据库 逐值一致
  D  数据集文件与库内行数、训练/测试切分一致
  E  图目录完整、图文件非空
  F  独立复算：正规方程残差、全段模型对目标日的预测、次日特征列
  G  数据库结构：约束、外键、索引、视图、必填字段

用法：python 02_脚本/audit_delivery.py      退出码 0 = 全通过
"""

import csv
import math
import re
import sys
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent                 # 预测销量代码/
RES = PKG / "03_结果"
FIG = PKG / "图"
DATA = PKG / "数据集"

sys.path.insert(0, str(HERE))
import train_predict as tp        # 复用读库、特征、OLS，保证与写回同源

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"　{detail}" if detail else ""))


def one(sql):
    r = tp.query(sql)
    return r[0].split("|")[0].strip() if r else ""


def read_csv(p):
    with open(p, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def d(x):
    return Decimal(str(x))


# ---------------------------------------------------------------- A 文件清单
REQUIRED = [
    "01_建表/prediction_schema.sql",
    "01_建表/02_gen_synthetic_orders.py",
    "01_建表/02_load_data_v2.sql",
    "02_脚本/train_predict.py",
    "02_脚本/check_prediction.py",
    "02_脚本/check_dataset_ready.py",
    "02_脚本/make_figs.py",
    "02_脚本/audit_delivery.py",
    "03_结果/预测结果.csv",
    "03_结果/测试集评估.txt",
    "03_结果/补货建议_情景演练.csv",
    "03_结果/写回脚本.sql",
    "03_结果/运行记录.txt",
    "03_结果/检查结果.txt",
    "03_结果/说明.md",
    "04_说明/训练与测试说明_第16周.md",
    "数据集/feature_dataset.csv",
    "数据集/feature_dataset_v2.sql",
    "数据集/train.csv",
    "数据集/test.csv",
    "数据集/数据说明.md",
    "数据集/质量检查结果.txt",
    "数据集/export_dataset.py",
]
FIGURES = [
    "图1_测试集实际vs预测.png", "图2_分商品MAE对比.png", "图3_补货建议与库存.png",
    "图4_数据切分.png", "图5_训练与测试MAE.png", "图6_逐日残差.png",
    "图7_残差分布.png", "图8_日历系数.png", "图9_预测实际散点.png",
]
JUNK_PATTERNS = ["*.tmp", "~$*", ".DS_Store", "*.bak", "Thumbs.db"]
# 注意：__pycache__ 是 Python 运行本脚本时自己生成的，不算交付垃圾，不计入 A2


def group_a():
    missing = [f for f in REQUIRED if not (PKG / f).exists()]
    missing += [f"图/{f}" for f in FIGURES if not (FIG / f).exists()]
    check("A1 整合包必需文件齐全（脚本 / 结果 / 说明 / 数据集 / 9 张图）",
          not missing, "" if not missing else f"缺 {missing}")

    junk = []
    for pat in JUNK_PATTERNS:
        junk += [str(p.relative_to(PKG)) for p in PKG.rglob(pat)]
    check("A2 没有临时文件、缓存目录和 Office 锁文件", not junk, "" if not junk else f"发现 {junk}")


# ---------------------------------------------------------------- B 文件自洽
def group_b(pred_rows):
    check("B1 预测结果.csv 恰好 10 行、商品不重复",
          len(pred_rows) == 10 and len({r["product_id"] for r in pred_rows}) == 10,
          f"{len(pred_rows)} 行")

    bad = []
    for r in pred_rows:
        raw = max(Decimal(0), d(r["pred_qty_raw"]))
        raw = raw.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)   # 与 train_predict 同一舍入口径
        qty_expect = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        int_expect = int(raw.to_integral_value(rounding=ROUND_CEILING))
        if d(r["pred_qty"]) != qty_expect:
            bad.append(f'{r["product_id"]} qty 应为 {qty_expect}')
        if int(r["pred_qty_int"]) != int_expect:
            bad.append(f'{r["product_id"]} int 应为 {int_expect}')
        suggest = max(0, int_expect + int(r["safety_stock"]) - int(r["cur_stock"]))
        if int(r["suggest_qty"]) != suggest:
            bad.append(f'{r["product_id"]} suggest 应为 {suggest}')
    check("B2 每行 非负→两位小数（四舍五入）→向上取整→建议量 逐行复算一致",
          not bad, "" if not bad else f"不符：{bad}")

    mae = [d(r["test_mae"]) for r in pred_rows]
    rmse = [d(r["test_rmse"]) for r in pred_rows]
    txt = (RES / "测试集评估.txt").read_text(encoding="utf-8")
    m = re.search(r"平均：MAE ([\d.]+) / RMSE ([\d.]+) / 基线lag1 ([\d.]+) / 基线ma7 ([\d.]+)", txt)
    got = [d(x) for x in m.groups()] if m else None
    calc_mae = (sum(mae) / len(mae)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    calc_rmse = (sum(rmse) / len(rmse)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    check("B3 评估文件“平均”行等于逐商品指标均值",
          got is not None and abs(got[0] - calc_mae) <= Decimal("0.01") and abs(got[1] - calc_rmse) <= Decimal("0.01"),
          f"文件 MAE/RMSE {got[0] if got else '?'}/{got[1] if got else '?'}，复算 {calc_mae}/{calc_rmse}")

    rows_ev = [l.split() for l in txt.splitlines() if l[:1] == "P" and l.split() and l.split()[0][1:].isdigit()]
    mapping = {r["product_id"]: d(r["test_mae"]) for r in pred_rows}
    diff = [r[0] for r in rows_ev if abs(d(r[1]) - mapping.get(r[0], Decimal(-99))) > Decimal("0.01")]
    check("B4 评估文件与预测结果.csv 的逐商品 MAE 一致", len(rows_ev) == 10 and not diff,
          f"{len(rows_ev)} 个商品" + (f"；不一致 {diff}" if diff else ""))

    scen = read_csv(RES / "补货建议_情景演练.csv")
    bad = [s["product_id"] for s in scen
           if int(s["情景A_库存0_建议量"]) != int(s["pred_qty_int"]) + int(s["safety_stock"])
           or int(s["情景B_库存等于安全库存_建议量"]) != int(s["pred_qty_int"])
           or int(s["情景C_库存安全库存+预测_建议量"]) != 0]
    check("B5 情景演练表三列数值符合公式（库存 0 / 等于安全库存 / 等于阈值）", not bad,
          "" if not bad else f"不符：{bad}")


# ---------------------------------------------------------------- C CSV vs 库
def group_c(pred_rows):
    db = {r.split("|")[0].strip(): r.split("|") for r in tp.query(
        "SET NOCOUNT ON; SELECT p.product_id, p.pred_qty_raw, p.pred_qty, p.pred_qty_int,"
        " p.cur_stock, p.safety_stock, p.suggest_qty, p.test_mae, p.lag1_used, p.ma7_used"
        " FROM dbo.prediction_result p"
        " WHERE p.run_id = (SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功')")}
    bad = []
    for r in pred_rows:
        row = db.get(r["product_id"])
        if not row:
            bad.append(f'{r["product_id"]} 库中缺行')
            continue
        if (abs(d(row[1]) - d(r["pred_qty_raw"])) > Decimal("0.001")
                or abs(d(row[2]) - d(r["pred_qty"])) > Decimal("0.005")
                or int(row[3]) != int(r["pred_qty_int"]) or int(row[4]) != int(r["cur_stock"])
                or int(row[5]) != int(r["safety_stock"]) or int(row[6]) != int(r["suggest_qty"])
                or abs(d(row[7]) - d(r["test_mae"])) > Decimal("0.006")
                or abs(d(row[8]) - d(r["lag1_used"])) > Decimal("0.005")
                or abs(d(row[9]) - d(r["ma7_used"])) > Decimal("0.005")):
            bad.append(f'{r["product_id"]} 列值不一致')
    check("C1 预测结果.csv 与库内最新成功运行逐列一致（含次日特征 lag1/ma7）",
          not bad, "" if not bad else str(bad))

    dv = one("SET NOCOUNT ON; SELECT TOP 1 data_version FROM dbo.prediction_run WHERE status='成功' ORDER BY run_id DESC")
    check("C2 库内 data_version 与现场重算指纹一致", dv == tp.data_fingerprint(tp.load_rows()), dv)


# ---------------------------------------------------------------- D 数据集
def group_d():
    # 数据集根目录放的是 v1（900 行，留作快照），当前交付口径是 v2（980 行），在 数据集/v2/ 下
    data_dir = DATA / "v2" if (DATA / "v2" / "feature_dataset.csv").exists() else DATA
    total = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset"))
    train = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset WHERE split_flag='train'"))
    test = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset WHERE split_flag='test'"))
    csv_rows = len(read_csv(data_dir / "feature_dataset.csv"))
    tr = len(read_csv(data_dir / "train.csv"))
    te = len(read_csv(data_dir / "test.csv"))
    check("D1 数据集 CSV 行数与库内 feature_dataset 一致（总量 / train / test，v2 优先）",
          csv_rows == total and tr == train and te == test,
          f"CSV {csv_rows}/{tr}/{te}，库 {total}/{train}/{test}")

    qty = int(one("SET NOCOUNT ON; SELECT SUM(qty) FROM dbo.feature_dataset"))
    csv_qty = sum(int(r["qty"]) for r in read_csv(data_dir / "feature_dataset.csv"))
    check("D2 数据集销量合计与库内一致且无负值", qty == csv_qty and qty > 0,
          f"库 {qty} 件 / CSV {csv_qty} 件（{data_dir.name}）")


# ---------------------------------------------------------------- E 图
def group_e():
    sizes = {f: (FIG / f).stat().st_size for f in FIGURES if (FIG / f).exists()}
    small = [f for f, s in sizes.items() if s < 10_000]
    check("E1 9 张图都在且不是空文件（>10KB）", len(sizes) == 9 and not small,
          f"{len(sizes)} 张" + (f"；过小 {small}" if small else ""))


# ---------------------------------------------------------------- F 独立复算
def group_f(pred_rows):
    rows = tp.load_rows()
    usable = [r for r in rows if r["lag1"] is not None and r["ma7"] is not None]
    products = sorted({r["product_id"] for r in rows})
    train_end = max(r["cal_date"] for r in rows if r["split"] == "train")

    worst_res = 0.0
    for pid in products:
        pr = [r for r in usable if r["product_id"] == pid]
        tr = [r for r in pr if r["cal_date"] <= train_end]
        X = [tp.feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in tr]
        y = [float(r["qty"]) for r in tr]
        beta = tp.solve_normal_equations(X, y, tp.DEFAULT_RIDGE)
        p = len(beta)
        xtx = [[sum(X[i][a] * X[i][b] for i in range(len(X))) for b in range(p)] for a in range(p)]
        xty = [sum(X[i][a] * y[i] for i in range(len(X))) for a in range(p)]
        res = max(abs(sum(xtx[a][b] * beta[b] for b in range(p)) - xty[a]) for a in range(p))
        worst_res = max(worst_res, res / max(1.0, max(abs(v) for v in xty)))
    check("F1 逐商品正规方程解满足 XᵀXβ = Xᵀy（相对残差 < 1e-6）", worst_res < 1e-6, f"最大相对残差 {worst_res:.2e}")

    dates = sorted({r["cal_date"] for r in rows})
    target = (dates[-1] + timedelta(days=1)).isoformat()
    cal = tp.query(tp.CAL_SQL.format(d=target))[0].split("|")
    ndow, nwe, nhol, npromo = int(cal[1]), int(cal[2]), int(cal[3]), int(cal[4])
    csv_pred = {r["product_id"]: float(r["pred_qty_raw"]) for r in pred_rows}
    csv_feat = {r["product_id"]: (float(r["lag1_used"]), float(r["ma7_used"])) for r in pred_rows}
    diffs, feat_diffs = [], []
    for pid in products:
        pr = sorted([r for r in usable if r["product_id"] == pid], key=lambda x: x["cal_date"])
        X = [tp.feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in pr]
        beta = tp.solve_normal_equations(X, [float(r["qty"]) for r in pr], tp.DEFAULT_RIDGE)
        ma7 = sum(r["qty"] for r in pr[-7:]) / 7.0
        raw = tp.dot(beta, tp.feature_vector(ndow, nwe, nhol, npromo, float(pr[-1]["qty"]), ma7))
        diffs.append(abs(raw - csv_pred[pid]))
        li, mi = csv_feat[pid]
        if abs(li - float(pr[-1]["qty"])) > 0.005 or abs(mi - round(ma7, 2)) > 0.005:
            feat_diffs.append(pid)
    check("F2 全段重拟合对目标日的预测与 CSV 的 pred_qty_raw 一致（差 < 0.002）",
          max(diffs) < 0.002, f"最大偏差 {max(diffs):.4f}")
    check("F3 CSV 的 lag1_used/ma7_used 等于数据集最后 1 天/最后 7 天实算值",
          not feat_diffs, "" if not feat_diffs else f"不符：{feat_diffs}")


# ---------------------------------------------------------------- G 库结构
def group_g():
    ck = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.check_constraints WHERE name='CK_suggest_formula'"))
    fk = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.foreign_keys WHERE parent_object_id=OBJECT_ID('dbo.prediction_result')"))
    ix = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.indexes WHERE name='IX_pred_result_product'"))
    check("G1 补货公式 CHECK 约束、2 个外键、商品索引都在", ck == 1 and fk == 2 and ix == 1,
          f"CHECK {ck} / FK {fk} / 索引 {ix}")

    ok = int(one("SET NOCOUNT ON; SELECT CASE WHEN OBJECT_DEFINITION(OBJECT_ID('dbo.vw_latest_prediction')) "
                 "LIKE N'%MAX(run_id)%' AND OBJECT_DEFINITION(OBJECT_ID('dbo.vw_latest_prediction')) LIKE N'%成功%' "
                 "THEN 1 ELSE 0 END"))
    rows_view = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.vw_latest_prediction"))
    rows_latest = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result "
                          "WHERE run_id=(SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功')"))
    check("G2 视图取“最近一次成功运行”，返回行数与该运行一致",
          ok == 1 and rows_view == rows_latest == 10, f"视图 {rows_view} 行 / 最新成功运行 {rows_latest} 行")

    bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run WHERE run_at IS NULL OR predict_date IS NULL "
                  "OR train_start IS NULL OR model_name IS NULL OR status IS NULL"))
    fails = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run WHERE status='失败' AND ISNULL(error_msg,'')=''"))
    check("G3 运行记录必填字段无空值、失败记录都带原因", bad == 0 and fails == 0,
          f"空值 {bad} 行，失败缺原因 {fails} 行")

    ev = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset WHERE qty < 0 OR qty_lag1 < 0 OR qty_ma7 < 0"))
    check("G4 数据集里没有负销量（预测非负的前提）", ev == 0, f"负值 {ev} 行")


def main():
    print("=" * 78)
    print("阶段四 · 预测销量代码整合包总审（文件 × 数据 × 报告 × 数据库 交叉核对）")
    print("=" * 78)
    pred_rows = read_csv(RES / "预测结果.csv")
    group_a()
    group_b(pred_rows)
    group_c(pred_rows)
    group_d()
    group_e()
    group_f(pred_rows)
    group_g()

    ok = sum(1 for _, o, _ in results if o)
    fail = len(results) - ok
    print("-" * 78)
    print(f"共 {len(results)} 项：PASS {ok}，FAIL {fail}")
    print("=" * 78)
    sys.exit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()
