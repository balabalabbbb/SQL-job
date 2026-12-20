# -*- coding: utf-8 -*-
"""第 16 周 · 交付一致性总审（只读，21 项）

和 check_prediction.py 的分工：
  check_prediction.py  管"库里写得对不对"（结构、公式、追溯、失败留痕）；
  本脚本管"交出去的这一套文件彼此对不对"——CSV / 文本 / 报告 / 库 四方交叉核对，
  再独立复算一遍 OLS，确认报告里的数字不是手抄的。

检查分组：
  A  文件清单：README 与报告产物清单列出的文件都在，且没有临时/缓存文件
  B  结果文件内部自洽：CSV 的 raw→qty→int→suggest 链条、评估文件均值、情景表公式
  C  CSV / 评估文件 与 数据库 逐值一致
  D  报告里的关键数字与 v1 快照一致，且没有残留的旧错误表述
  E  报告中的图片链接真实存在
  F  独立复算：正规方程残差、全段模型对目标日的预测与 CSV 一致、次日特征列与实算值一致
  G  数据库结构：约束、外键、索引、视图、必填字段

口径自适应（2026-12 修订）：
  第 16 周当时的交付是 v1（数据集 900 行，结果在 03_结果 根下）。
  第四阶段汇总时补了 v2（980 行）结果到 03_结果/v2/，并追加了 05_图 的 9 张图与 03_结果/截图 的 3 张截图。
  本脚本按库内 feature_dataset 的行数判断当前口径：900 行→用 v1 结果，>900→用 v2 结果，
  B/C/F 组自动切到对应目录，D 组始终核对 v1 历史快照的自洽性。
  Python 运行本脚本会生成 __pycache__/*.pyc，属于运行缓存，不计入文件清单。

用法：python 02_脚本\\audit_delivery.py      退出码 0=全通过
"""

import csv
import math
import re
import sys
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEEK = HERE.parent
sys.path.insert(0, str(HERE))
import train_predict as tp                     # 复用读库、特征、OLS，保证与写回同源

RES = WEEK / "03_结果"
RES_V2 = RES / "v2"
DOC = WEEK / "04_文档"
FIGS = WEEK / "05_图"
REPORT = DOC / "实验报告.md"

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


# ---------------------------------------------------------------- A 文件清单
# 第 16 周 v1 快照（03_结果 根）+ v2 追加结果 + 9 张图 + 3 张截图，都是当前目录里的交付物
EXPECTED = [
    "README.md",
    "01_建表/prediction_schema.sql",
    "02_脚本/train_predict.py", "02_脚本/check_prediction.py",
    "02_脚本/make_figs.py", "02_脚本/audit_delivery.py",
    "03_结果/预测结果.csv", "03_结果/测试集评估.txt", "03_结果/补货建议_情景演练.csv",
    "03_结果/写回脚本.sql", "03_结果/写回脚本_失败演示.sql",
    "03_结果/检查结果.txt", "03_结果/运行记录.txt", "03_结果/查询_运行记录.sql",
    "03_结果/截图/图1_训练与次日预测.png", "03_结果/截图/图2_预测结果检查_21项.png",
    "03_结果/截图/图3_运行谱系查询.png",
    "03_结果/v2/预测结果.csv", "03_结果/v2/测试集评估.txt",
    "03_结果/v2/补货建议_情景演练.csv", "03_结果/v2/写回脚本.sql",
    "04_文档/实验报告.md", "04_文档/ai_log.md", "04_文档/分工.md",
    "04_文档/自查记录.md", "04_文档/展示清单.md",
    "05_图/图1_测试集实际vs预测.png", "05_图/图2_分商品MAE对比.png", "05_图/图3_补货建议与库存.png",
    "05_图/图4_数据切分.png", "05_图/图5_训练与测试MAE.png", "05_图/图6_逐日残差.png",
    "05_图/图7_残差分布.png", "05_图/图8_日历系数.png", "05_图/图9_预测实际散点.png",
]

CACHE = ("__pycache__/", ".pyc")


def group_a():
    disk = set()
    for p in WEEK.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(WEEK).as_posix()
        if any(tag in rel for tag in CACHE):
            continue                      # 运行缓存，不算交付文件
        disk.add(rel)
    missing = [f for f in EXPECTED if f not in disk]
    extra = sorted(disk - set(EXPECTED))
    check("A1 交付目录文件清单与预期完全一致（无缺件、无多余临时/缓存文件）",
          not missing and not extra,
          f"{len(disk)} 个文件" + (f"；缺 {missing}" if missing else "") + (f"；多 {extra}" if extra else ""))

    readme = (WEEK / "README.md").read_text(encoding="utf-8")
    bad = [f for f in EXPECTED if Path(f).name not in readme]
    check("A2 README 的文件树覆盖全部交付文件", not bad, "" if not bad else f"未提及：{bad}")

    rep = REPORT.read_text(encoding="utf-8")
    listed = re.findall(r"`([^`]+)`", rep.split("## 十、产物清单")[-1])
    miss = []
    for item in listed:
        for part in re.split(r"\s*/\s*", item):
            for frag in part.split("~"):
                frag = frag.strip().replace("\\", "/")
                if not frag or "." not in Path(frag).name:
                    continue
                cands = [WEEK / frag] if "*" not in frag and "~" not in frag else list(WEEK.glob(frag.replace("图1", "图*")))
                if not any(c.exists() for c in cands):
                    miss.append(frag)
    check("A3 报告产物清单里提到的路径都真实存在", not miss, "" if not miss else f"找不到：{miss}")


# ---------------------------------------------------------------- B 文件自洽
def group_b(res_dir, pred_rows):
    check("B1 预测结果.csv 恰好 10 行、商品不重复",
          len(pred_rows) == 10 and len({r["product_id"] for r in pred_rows}) == 10,
          f"{len(pred_rows)} 行（{res_dir.name}）")

    bad = []
    for r in pred_rows:
        raw = max(Decimal(0), Decimal(r["pred_qty_raw"]))
        raw = raw.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)   # 与 train_predict 同一口径
        qty_expect = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        int_expect = int(raw.to_integral_value(rounding=ROUND_CEILING))
        if abs(float(r["pred_qty"]) - float(qty_expect)) > 0.001:
            bad.append(f'{r["product_id"]} qty')
        if int(r["pred_qty_int"]) != int_expect:
            bad.append(f'{r["product_id"]} int')
        exp = max(0, int_expect + int(r["safety_stock"]) - int(r["cur_stock"]))
        if int(r["suggest_qty"]) != exp:
            bad.append(f'{r["product_id"]} suggest')
    check("B2 每行 raw→非负→取整→建议链条符合公式（逐行复算）", not bad, "" if not bad else f"不符：{bad}")

    mae = [float(r["test_mae"]) for r in pred_rows]
    rmse = [float(r["test_rmse"]) for r in pred_rows]
    txt = (res_dir / "测试集评估.txt").read_text(encoding="utf-8")
    m = re.search(r"平均：MAE ([\d.]+) / RMSE ([\d.]+) / 基线lag1 ([\d.]+) / 基线ma7 ([\d.]+)", txt)
    got = tuple(float(x) for x in m.groups()) if m else None
    calc = (round(sum(mae) / 10, 2), round(sum(rmse) / 10, 2))
    check("B3 评估文件的“平均”行等于逐商品指标均值",
          got is not None and abs(got[0] - calc[0]) < 0.006 and abs(got[1] - calc[1]) < 0.006,
          f"文件 {got[:2] if got else None} / 复算 {calc}")

    rows_ev = [l.split() for l in txt.splitlines() if l[:1] == "P" and l.split()[0][1:].isdigit()]
    same = all(abs(float(r[1]) - float(next(p["test_mae"] for p in pred_rows if p["product_id"] == r[0]))) < 0.006
               for r in rows_ev)
    check("B4 评估文件与预测结果.csv 的逐商品 MAE 一致", len(rows_ev) == 10 and same, f"{len(rows_ev)} 个商品")

    scen = read_csv(res_dir / "补货建议_情景演练.csv")
    bad = [s["product_id"] for s in scen
           if int(s["情景A_库存0_建议量"]) != int(s["pred_qty_int"]) + int(s["safety_stock"])
           or int(s["情景B_库存等于安全库存_建议量"]) != int(s["pred_qty_int"])
           or int(s["情景C_库存安全库存+预测_建议量"]) != 0]
    check("B5 情景演练表三列数值符合公式（库存 0 / 等于安全库存 / 等于阈值）", not bad, "" if not bad else f"不符：{bad}")


# ---------------------------------------------------------------- C CSV vs 库
def group_c(res_dir, pred_rows):
    db = {r.split("|")[0].strip(): r.split("|") for r in tp.query(
        "SET NOCOUNT ON; SELECT p.product_id, p.pred_qty_raw, p.pred_qty, p.pred_qty_int,"
        " p.cur_stock, p.safety_stock, p.suggest_qty, p.test_mae, p.lag1_used, p.ma7_used"
        " FROM dbo.prediction_result p"
        " WHERE p.run_id = (SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功')")}
    bad = []
    for r in pred_rows:
        d = db.get(r["product_id"])
        if not d:
            bad.append(f'{r["product_id"]} 库中缺行')
            continue
        if (abs(float(d[1]) - float(r["pred_qty_raw"])) > 1e-6 or abs(float(d[2]) - float(r["pred_qty"])) > 0.005
                or int(d[3]) != int(r["pred_qty_int"]) or int(d[4]) != int(r["cur_stock"])
                or int(d[5]) != int(r["safety_stock"]) or int(d[6]) != int(r["suggest_qty"])
                or abs(float(d[7]) - float(r["test_mae"])) > 0.006
                or abs(float(d[8]) - float(r["lag1_used"])) > 0.005
                or abs(float(d[9]) - float(r["ma7_used"])) > 0.005):
            bad.append(f'{r["product_id"]} 列值不一致')
    check(f"C1 {res_dir.name}/预测结果.csv 与库内最新成功运行的 10 条逐列一致（含次日特征 lag1/ma7）",
          not bad, "" if not bad else str(bad))

    dv = one("SET NOCOUNT ON; SELECT TOP 1 data_version FROM dbo.prediction_run WHERE status='成功' ORDER BY run_id DESC")
    check("C2 库内 data_version 与现场重算的指纹一致",
          dv == tp.data_fingerprint(tp.load_rows()), dv)


# ---------------------------------------------------------------- D 报告数字
def group_d():
    rep = REPORT.read_text(encoding="utf-8")
    must = ["1.05", "1.77", "1.30", "8/10", "5,005", "900", "69", "14 行", "36 件",
            "1b3b2f972fc24a0a", "e1ef04a340325d99", "2026-12-10", "2026-11-25"]
    lack = [s for s in must if s not in rep]
    check("D1 报告含全部关键数字与标识（MAE/基线/口径件数/版本/指纹/日期）", not lack,
          "" if not lack else f"缺：{lack}")

    banned = ["最大 20 件", "大半是 0 或 1", "B6 和 C1 是两道"]
    left = [s for s in banned if s in rep]
    check("D2 报告没有残留已纠正的错误表述", not left, "" if not left else f"仍存在：{left}")

    # 报告是第 16 周的 v1 快照（900 行 / 5,005 件），用 v1 数据集快照自身复算，
    # 不随当前库切到 v2 而漂移；若单独拷出本周目录而没有快照文件，退化为只核对报告内的数字
    v1_ds = WEEK.parent / "提交物" / "预测销量代码" / "数据集" / "feature_dataset.csv"
    if v1_ds.exists():
        rows_ds = read_csv(v1_ds)
        total = sum(int(r["qty"]) for r in rows_ds)
        check("D3 报告口径与 v1 数据集快照一致：900 行 / 5,005 件",
              len(rows_ds) == 900 and total == 5005 and "900 行" in rep and "5,005" in rep,
              f"快照 {len(rows_ds)} 行 / {total} 件")
    else:
        check("D3 报告口径数字已在 D1 核对（本周目录未附带 v1 数据集快照，跳过复算）",
              "900 行" in rep and "5,005" in rep, "无快照文件")


# ---------------------------------------------------------------- E 图片链接
def group_e():
    rep = REPORT.read_text(encoding="utf-8")
    links = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", rep)
    miss = [l for l in links if not (REPORT.parent / l).resolve().exists()]
    check("E1 报告里的图片链接都指向真实文件", links and not miss,
          f"{len(links)} 个链接" + (f"；缺 {miss}" if miss else ""))


# ---------------------------------------------------------------- F 独立复算
def group_f(res_dir, pred_rows):
    rows = tp.load_rows()
    usable = [r for r in rows if r["lag1"] is not None and r["ma7"] is not None]
    products = sorted({r["product_id"] for r in rows})
    train_end = max(r["cal_date"] for r in rows if r["split"] == "train")

    worst_res, worst_pred = 0.0, 0.0
    for pid in products:
        pr = [r for r in usable if r["product_id"] == pid]
        tr = [r for r in pr if r["cal_date"] <= train_end]
        X = [tp.feature_vector(r["dow"], r["is_weekend"], r["is_holiday"], r["is_promo"], r["lag1"], r["ma7"]) for r in tr]
        y = [float(r["qty"]) for r in tr]
        beta = tp.solve_normal_equations(X, y, tp.DEFAULT_RIDGE)
        # 正规方程残差：||X'Xβ − X'y||∞ / max(|X'y|)
        p = len(beta)
        xtx = [[sum(X[i][a] * X[i][b] for i in range(len(X))) for b in range(p)] for a in range(p)]
        xty = [sum(X[i][a] * y[i] for i in range(len(X))) for a in range(p)]
        res = max(abs(sum(xtx[a][b] * beta[b] for b in range(p)) - xty[a]) for a in range(p))
        worst_res = max(worst_res, res / max(1.0, max(abs(v) for v in xty)))

    check("F1 逐商品正规方程解满足 XᵀXβ = Xᵀy（相对残差 < 1e-6）", worst_res < 1e-6, f"最大相对残差 {worst_res:.2e}")

    # 用全段模型重算目标日（数据末日 + 1）的预测，与 CSV 比对
    dates = sorted({r["cal_date"] for r in rows})
    target = (dates[-1] + timedelta(days=1)).isoformat()
    cal = tp.query(tp.CAL_SQL.format(d=target))[0].split("|")
    ndow, nwe, nhol, npromo = int(cal[1]), int(cal[2]), int(cal[3]), int(cal[4])
    csv_pred = {r["product_id"]: float(r["pred_qty_raw"]) for r in pred_rows}
    csv_feat = {r["product_id"]: (float(r["lag1_used"]), float(r["ma7_used"])) for r in pred_rows}
    diffs = []
    feat_diffs = []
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
    worst_pred = max(diffs)
    check(f"F2 全段重拟合对 {target} 的预测与 CSV 的 pred_qty_raw 一致（差 < 0.001）",
          worst_pred < 0.001, f"最大偏差 {worst_pred:.6f}")
    check("F3 CSV 里的 lag1_used/ma7_used 等于数据集最后 1 天/最后 7 天的实算值",
          not feat_diffs, "" if not feat_diffs else f"不符：{feat_diffs}")


# ---------------------------------------------------------------- G 库结构
def group_g():
    ck = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.check_constraints WHERE name='CK_suggest_formula'"))
    fk = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.foreign_keys WHERE parent_object_id=OBJECT_ID('dbo.prediction_result')"))
    ix = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.indexes WHERE name='IX_pred_result_product'"))
    check("G1 补货公式 CHECK 约束、2 个外键、商品索引都在", ck == 1 and fk == 2 and ix == 1,
          f"CHECK {ck} / FK {fk} / 索引 {ix}")

    # sqlcmd 单列默认截断到 256 字符，这里把判断下推到 SQL 端做，避免读到半截定义
    ok = int(one("SET NOCOUNT ON; SELECT CASE WHEN OBJECT_DEFINITION(OBJECT_ID('dbo.vw_latest_prediction')) "
                 "LIKE N'%MAX(run_id)%' AND OBJECT_DEFINITION(OBJECT_ID('dbo.vw_latest_prediction')) LIKE N'%成功%' "
                 "THEN 1 ELSE 0 END"))
    rows_view = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.vw_latest_prediction"))
    rows_latest = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result "
                          "WHERE run_id=(SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功')"))
    check("G2 视图定义取“最近一次成功运行”，且返回行数与该运行一致",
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
    print("第16周 · 交付一致性总审（文件 × 文本 × 报告 × 数据库 交叉核对）")
    print("=" * 78)
    db_rows = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset"))
    use_v2 = db_rows > 900 and (RES_V2 / "预测结果.csv").exists()
    res_dir = RES_V2 if use_v2 else RES
    print(f"口径：库内 feature_dataset {db_rows} 行 → 用 {'v2（980 行）' if use_v2 else 'v1（900 行）'} 结果目录 {res_dir.relative_to(WEEK).as_posix()}")
    pred_rows = read_csv(res_dir / "预测结果.csv")
    group_a()
    group_b(res_dir, pred_rows)
    group_c(res_dir, pred_rows)
    group_d()
    group_e()
    group_f(res_dir, pred_rows)
    group_g()

    ok = sum(1 for _, o, _ in results if o)
    fail = len(results) - ok
    print("-" * 78)
    print(f"共 {len(results)} 项：PASS {ok}，FAIL {fail}")
    print("=" * 78)
    sys.exit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()
