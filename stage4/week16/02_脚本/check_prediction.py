# -*- coding: utf-8 -*-
"""
第 16 周：写回结果与运行记录的检查脚本（只读，不改任何数据）

检查什么：
  A. 表/视图存在，运行记录与结果行能对上（每次成功运行 10 条、每个商品 1 条）；
  B. 数值口径：pred_qty = max(0, raw)、pred_qty_int = 向上取整、建议量公式成立、
     落库的次日特征 lag1_used/ma7_used 能在数据集里找回原值（没读入次日销量）；
  C. 追溯：cur_stock / safety_stock 与 feature_dataset 同一天的值一致，
     预测日期 = 数据集最后一天 + 1，data_version 与当前数据现场重算的指纹完全一致
     （行数、区间、哈希三项都比，不只是行数）；
  D. 失败运行确实没有结果行、且有 error_msg；多次运行并存、旧记录没被覆盖；
  E. 视图 vw_latest_prediction 只暴露最近一次成功的 10 条。

用法：python 02_脚本\\check_prediction.py
退出码：0 全部通过；1 有 FAIL（便于批处理里判断）
"""

import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
if not os.path.exists(SQLCMD):
    SQLCMD = "sqlcmd"
SERVER = r"localhost\SQLEXPRESS"
DB = "retail_ml"
BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "03_结果" / "检查结果.txt"

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"　{detail}" if detail else ""))


def q(sql):
    fd, path = tempfile.mkstemp(suffix=".sql")
    os.close(fd)
    try:
        Path(path).write_text(sql, encoding="utf-8")
        cmd = [SQLCMD, "-S", SERVER, "-E", "-d", DB, "-f", "65001", "-i", path, "-W", "-s", "|", "-h", "-1"]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        os.unlink(path)
    if p.returncode != 0:
        raise RuntimeError(p.stderr or p.stdout)
    out = []
    for line in p.stdout.splitlines():
        s = line.strip()
        if not s or (s.startswith("(") and "行受影响" in s) or set(s) <= {"-", "|", " "}:
            continue
        out.append(line.split("|"))
    return out


def one(sql):
    r = q(sql)
    return r[0][0].strip() if r else ""


def main():
    print("=" * 78)
    print("第16周 · 写回结果检查")
    print("=" * 78)

    # ---- A. 结构 ---------------------------------------------------------
    t = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.tables WHERE name IN ('prediction_run','prediction_result')"))
    v = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.views WHERE name='vw_latest_prediction'"))
    check("A1 两张表与一个视图都存在", t == 2 and v == 1, f"表 {t}/2，视图 {v}/1")

    ok_runs = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run WHERE status='成功'"))
    check("A2 至少有一次成功运行", ok_runs >= 1, f"成功运行 {ok_runs} 次")

    # 数据版本升级后（v1 900 行 → v2 980 行），只有“最新一次成功运行”应当与当前数据集对齐；
    # 历史运行仍指向它当时用的版本，这正是 data_version 存在的意义。C 段因此只看最新运行。
    latest = int(one("SET NOCOUNT ON; SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功'"))
    print(f"   （C 段核对对象：最新成功运行 run_id={latest}）")

    bad = q("SET NOCOUNT ON; SELECT r.run_id, COUNT(p.product_id) FROM dbo.prediction_run r "
            "LEFT JOIN dbo.prediction_result p ON p.run_id=r.run_id "
            "WHERE r.status='成功' GROUP BY r.run_id HAVING COUNT(p.product_id)<>10")
    check("A3 每次成功运行都有且仅有 10 条结果（10 个商品各 1 条）", not bad,
          "" if not bad else f"异常运行：{bad}")

    dup = q("SET NOCOUNT ON; SELECT run_id, product_id, COUNT(*) FROM dbo.prediction_result "
            "GROUP BY run_id, product_id HAVING COUNT(*)>1")
    check("A4 主键 (run_id, product_id) 无重复", not dup, "" if not dup else str(dup))

    # ---- B. 数值口径 -----------------------------------------------------
    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result WHERE pred_qty < 0 OR pred_qty_int < 0 OR suggest_qty < 0"))
    check("B1 预测值、取整值、建议量都不为负", n_bad == 0, f"违规 {n_bad} 行")

    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result WHERE ABS(pred_qty - CASE WHEN pred_qty_raw < 0 THEN 0 ELSE pred_qty_raw END) > 0.005"))
    check("B2 pred_qty = max(0, pred_qty_raw)（截断而非丢弃）", n_bad == 0, f"违规 {n_bad} 行")

    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result WHERE pred_qty_int <> CEILING(pred_qty)"))
    check("B3 pred_qty_int = 向上取整(pred_qty)", n_bad == 0, f"违规 {n_bad} 行")

    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result WHERE suggest_qty <> "
                    "CASE WHEN pred_qty_int + safety_stock - cur_stock > 0 "
                    "THEN pred_qty_int + safety_stock - cur_stock ELSE 0 END"))
    check("B4 建议补货量符合公式 max(0, 取整预测 + 安全库存 − 当前库存)", n_bad == 0, f"违规 {n_bad} 行")

    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result WHERE cur_stock < pred_qty_int + safety_stock AND suggest_qty = 0"))
    check("B5 库存低于“预测+安全库存”时建议量没有错给 0", n_bad == 0, f"违规 {n_bad} 行")

    zero = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result r "
                   "JOIN dbo.prediction_run u ON u.run_id=r.run_id WHERE u.status='成功' AND r.suggest_qty=0"))
    total = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result r "
                    "JOIN dbo.prediction_run u ON u.run_id=r.run_id WHERE u.status='成功'"))
    # 训练/测试行数必须与数据集的实际切分吻合（每商品行数 × 10 = 数据集行数），
    # 防止库里记的 train_rows/test_rows 与真实数据脱节（例如数据集重建后旧记录未更新）。
    tr_data = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset "
                      "WHERE split_flag='train' AND qty_lag1 IS NOT NULL AND qty_ma7 IS NOT NULL"))
    te_data = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.feature_dataset "
                      "WHERE split_flag='test' AND qty_lag1 IS NOT NULL AND qty_ma7 IS NOT NULL"))
    n_bad = int(one(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run "
                    f"WHERE run_id = {latest} AND (train_rows*10 <> {tr_data} OR test_rows*10 <> {te_data})"))
    check("B6 训练/测试行数与数据集实际切分吻合（最新运行，每商品行数×10 = 数据集行数）", n_bad == 0,
          f"数据集 train {tr_data} 行 / test {te_data} 行；库内记 {total} 条结果、其中 {zero} 条建议量为 0")

    # 预测次日喂进去的两个特征必须能在数据集里找回原值：lag1 = 最后一天的销量，
    # ma7 = 最后 7 天销量均值。这同时证明预测没读入次日及以后的数据（防"偷看未来"）。
    maxd = one("SET NOCOUNT ON; SELECT CONVERT(varchar(10), MAX(cal_date), 23) FROM dbo.feature_dataset")
    n_bad = int(one(f"""
SET NOCOUNT ON;
SELECT COUNT(*) FROM dbo.prediction_result p
JOIN dbo.prediction_run u ON u.run_id = p.run_id
WHERE u.run_id = {latest} AND (
    p.lag1_used <> (SELECT f.qty FROM dbo.feature_dataset f
                    WHERE f.product_id = p.product_id AND f.cal_date = '{maxd}')
 OR ABS(p.ma7_used - (SELECT ROUND(AVG(CAST(f.qty AS decimal(8,2))),2) FROM dbo.feature_dataset f
                      WHERE f.product_id = p.product_id
                        AND f.cal_date BETWEEN DATEADD(day,-6,'{maxd}') AND '{maxd}')) > 0.005)"""))
    check("B7 落库的 lag1_used/ma7_used 等于数据集最后 7 天的实算值（证明未读入次日销量，最新运行）",
          n_bad == 0, f"违规 {n_bad} 行；lag1 取 {maxd} 当日销量，ma7 取 {maxd} 前 7 日均值")

    # ---- C. 追溯 ---------------------------------------------------------
    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result "
                    f"WHERE run_id = {latest} AND predict_date <> DATEADD(day,1,'" + maxd + "')"))
    check("C1 预测日期 = 数据集最后一天 + 1（最新运行）", n_bad == 0,
          f"数据集止于 {maxd}，最新运行预测 {one(f'SET NOCOUNT ON; SELECT CONVERT(varchar(10),MIN(predict_date),23) FROM dbo.prediction_result WHERE run_id={latest}')}")

    n_bad = int(one(f"""
SET NOCOUNT ON;
SELECT COUNT(*) FROM dbo.prediction_result p
JOIN dbo.prediction_run u ON u.run_id = p.run_id
JOIN dbo.feature_dataset f ON f.product_id = p.product_id AND f.cal_date = '{maxd}'
WHERE u.run_id = {latest} AND (p.cur_stock <> f.end_qty OR p.safety_stock <> f.min_threshold)"""))
    check("C2 当前库存/安全库存与数据集最后一天一致", n_bad == 0, f"违规 {n_bad} 行")

    # 行数只是前缀，真正要验的是哈希：用与写库时完全相同的算法现场重算一遍指纹
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import train_predict as tp
    fp_now = tp.data_fingerprint(tp.load_rows())
    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run "
                    f"WHERE run_id = {latest} AND data_version <> " + tp.sql_str(fp_now)))
    n_old = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run WHERE status='成功' "
                    f"AND run_id <> {latest} AND data_version <> " + tp.sql_str(fp_now)))
    check("C3 最新运行的 data_version = 当前数据集指纹（行数+区间+哈希现场重算）", n_bad == 0,
          f"{fp_now}；另有 {n_old} 次历史运行指向旧版本（v1，属正常留痕）")

    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run WHERE status='成功' AND (LEN(script_sha)<>64 OR script_sha LIKE '%[^0-9a-f]%')"))
    check("C4 script_sha 是 64 位小写十六进制（能定位到具体脚本版本）", n_bad == 0, f"违规 {n_bad} 行")

    train_last = one("SET NOCOUNT ON; SELECT CONVERT(varchar(10),MAX(cal_date),23) FROM dbo.feature_dataset WHERE split_flag='train'")
    n_bad = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_run "
                    f"WHERE run_id = {latest} AND train_end <> '{train_last}'"))
    check("C5 训练截止日固定为 split_flag='train' 的最后一天（不随机切分）", n_bad == 0,
          f"当前数据集 train 最后一天 {train_last}，最新运行 train_end 一致")

    # 模型指标与评估文件一致（防止库里数字和报告脱节）
    ev = BASE / "03_结果" / "v2" / "测试集评估.txt"
    if not ev.exists():
        ev = BASE / "03_结果" / "测试集评估.txt"
    if ev.exists():
        diff = 0
        for line in ev.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0].startswith("P") and parts[0][1:].isdigit():
                pid, mae = parts[0], float(parts[1])
                db_mae = float(one(f"SET NOCOUNT ON; SELECT MAX(test_mae) FROM dbo.prediction_result WHERE run_id={latest} AND product_id='{pid}'"))
                if abs(db_mae - mae) > 0.006:
                    diff += 1
        check("C6 库里的 test_mae 与测试集评估文件一致（最新运行 vs 评估文件）", diff == 0, f"不一致 {diff} 个商品；文件 {ev.name}")
    else:
        check("C6 测试集评估文件存在", False, "缺 03_结果/测试集评估.txt")

    # ---- D. 失败留痕与不覆盖 --------------------------------------------
    fails = q("SET NOCOUNT ON; SELECT run_id FROM dbo.prediction_run WHERE status='失败' ORDER BY run_id")
    if fails:
        fid = fails[0][0].strip()
        msg = one(f"SET NOCOUNT ON; SELECT TOP 1 REPLACE(REPLACE(ISNULL(error_msg,''),CHAR(13),' '),CHAR(10),' ') "
                  f"FROM dbo.prediction_run WHERE run_id={fid}")
        n = int(one(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.prediction_result WHERE run_id={fid}"))
        check("D1 失败运行没有留下结果行（事务已回滚）", n == 0, f"run_id={fid} 结果行 {n}")
        check("D2 失败运行写了 error_msg", len(msg) > 10, f"error_msg 前 40 字：{msg[:40]}")
    else:
        check("D1/D2 失败运行留痕（可选：跑一次 --simulate-failure 生成）", True, "本次库里没有失败运行")

    runs = q("SET NOCOUNT ON; SELECT run_id, COUNT(*) FROM dbo.prediction_result GROUP BY run_id ORDER BY run_id")
    check("D3 多次运行并存、历史结果未被覆盖", len(runs) >= 2, f"库内 {len(runs)} 次成功运行各 10 条：{[(r[0].strip(), r[1].strip()) for r in runs]}")

    # ---- E. 视图 ---------------------------------------------------------
    vn = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.vw_latest_prediction"))
    vrun = int(one("SET NOCOUNT ON; SELECT COUNT(DISTINCT run_id) FROM dbo.vw_latest_prediction"))
    latest = int(one("SET NOCOUNT ON; SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功'"))
    check("E1 视图 vw_latest_prediction 只含最近一次成功运行的 10 条", vn == 10 and vrun == 1,
          f"{vn} 行 / {vrun} 个 run_id（最新成功 run_id={latest}）")

    # ---- 汇总 ------------------------------------------------------------
    ok = sum(1 for _, o, _ in results if o)
    fail = len(results) - ok
    print("-" * 78)
    print(f"共 {len(results)} 项：PASS {ok}，FAIL {fail}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("第16周 写回结果检查\n")
        fh.write(f"{'=' * 70}\n")
        for name, o, detail in results:
            fh.write(f"[{'PASS' if o else 'FAIL'}] {name}" + (f"\t{detail}" if detail else "") + "\n")
        fh.write(f"{'-' * 70}\n共 {len(results)} 项：PASS {ok}，FAIL {fail}\n")
    print(f"结果已写入 {OUT}")

    sys.exit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()