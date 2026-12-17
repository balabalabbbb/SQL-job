# -*- coding: utf-8 -*-
"""
第 17 周：预测驱动补货闭环的检查脚本（只读，不改任何数据）

检查什么
  A 结构：新表/视图/过程/补货单新列都在
  B 有效预测：用的运行确实"成功 + 10 条齐全 + 训练截止早于预测日"，且没有引用失败运行
  C 公式与一致性：实际量 = 预测 + 安全 − 实时库存；库存、补货单、调整流水三方对得上
  D 事务与失败留痕：失败批次没有任何业务写入，但批次与失败反馈都留下来了
  E 幂等：同一预测运行下同一商品不会补两次；重复执行不再加库存
  F 追溯：每张补货单都能反查到成功的预测运行；商品状态变化符合规则

用法：python 02_脚本\\check_restock_loop.py
退出码：0 全 PASS；1 有 FAIL
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
if not os.path.exists(SQLCMD):
    SQLCMD = "sqlcmd"
SERVER = r"localhost\SQLEXPRESS"
DB = "retail_store"
BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "03_结果" / "检查结果.txt"
BASELINE_TOTAL = 385          # 重置脚本里的库存基线合计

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
    rows = []
    for line in p.stdout.splitlines():
        s = line.strip()
        if not s or (s.startswith("(") and "行受影响" in s) or set(s) <= {"-", "|", " "}:
            continue
        rows.append(line.split("|"))
    return rows


def one(sql):
    r = q(sql)
    return r[0][0].strip() if r else ""


def main():
    print("=" * 78)
    print("第17周 · 预测驱动补货闭环检查")
    print("=" * 78)

    # ---------------- A 结构 ----------------
    t = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.tables WHERE name IN ('restock_batch','restock_feedback')"))
    v = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.views WHERE name IN ('vw_valid_prediction_run','vw_restock_trace')"))
    col = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.columns WHERE object_id=OBJECT_ID('dbo.restock_order') AND name='prediction_run_id'"))
    check("A1 批次表/反馈表/两个视图/补货单预测运行号都在", t == 2 and v == 2 and col == 1,
          f"表 {t}/2，视图 {v}/2，新列 {col}/1")

    p = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.procedures WHERE name='usp_restock_from_prediction'"))
    npar = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM sys.parameters WHERE object_id=OBJECT_ID('dbo.usp_restock_from_prediction')"))
    check("A2 新补货过程存在且参数齐全（预测日 / 操作人 / 模拟失败）", p == 1 and npar == 3, f"过程 {p} 个，参数 {npar} 个")

    # ---------------- B 有效预测 ----------------
    runs_used = q("SET NOCOUNT ON; SELECT DISTINCT prediction_run_id FROM dbo.restock_batch ORDER BY 1")
    used = [r[0].strip() for r in runs_used]
    detail = one(f"""SET NOCOUNT ON;
        SELECT CONCAT(r.run_id, '~', r.status, '~', r.predict_date, '~', r.train_end, '~',
               (SELECT COUNT(*) FROM retail_ml.dbo.prediction_result p WHERE p.run_id=r.run_id))
        FROM retail_ml.dbo.prediction_run r WHERE r.run_id = {int(used[0])}""") if used else ""
    parts = detail.split("~") if detail else []
    ok_b1 = (len(parts) == 5 and parts[1] == "成功" and int(parts[4]) == 10 and parts[3] < parts[2])
    check("B1 被使用的预测运行满足：成功 + 10 条齐全 + 训练截止早于预测日", ok_b1,
          f"run_id={parts[0] if parts else '?'}，状态={parts[1] if parts else '?'}，"
          f"预测日={parts[2] if parts else '?'}，训练截止={parts[3] if parts else '?'}，结果行数={parts[4] if parts else '?'}")

    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_batch b
        JOIN retail_ml.dbo.prediction_run r ON r.run_id = b.prediction_run_id
        WHERE r.status <> '成功'"""))
    check("B2 没有任何批次引用失败的预测运行", bad == 0, f"违规 {bad} 个批次")

    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_batch b
        JOIN retail_ml.dbo.prediction_run r ON r.run_id = b.prediction_run_id
        WHERE b.predict_date <> r.predict_date"""))
    check("B3 批次的补货日与预测运行的目标日一致（没有拿过期预测补货）", bad == 0, f"违规 {bad} 个批次")

    # ---------------- C 公式与一致性 ----------------
    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_feedback
        WHERE line_status='成功' AND actual_qty <> pred_qty_int + safety_stock - live_stock_before"""))
    check("C1 成功行的实际补货量 = 预测 + 安全库存 − 实时库存", bad == 0, f"违规 {bad} 行")

    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_feedback
        WHERE line_status='跳过' AND reason LIKE '库存充足%'
          AND (live_stock_before IS NULL OR pred_qty_int + safety_stock - live_stock_before > 0)"""))
    check("C2 判为“库存充足”的行，确实满足 实时库存 ≥ 需求阈值", bad == 0, f"违规 {bad} 行")

    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_feedback
        WHERE line_status='成功' AND stock_after <> live_stock_before + actual_qty"""))
    check("C3 成功行的补后库存 = 补前库存 + 实际补货量", bad == 0, f"违规 {bad} 行")

    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_feedback f
        LEFT JOIN dbo.restock_order o ON o.restock_id = f.restock_id
        WHERE f.line_status='成功' AND (o.restock_id IS NULL OR o.restock_quantity <> f.actual_qty
              OR o.restock_status <> '已入库' OR o.prediction_run_id <> f.prediction_run_id)"""))
    check("C4 每个成功行都有对应补货单：数量一致、状态已入库、预测运行号一致", bad == 0, f"违规 {bad} 行")

    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_feedback f
        WHERE f.line_status='成功' AND NOT EXISTS (
            SELECT 1 FROM dbo.inventory_adjustment a
            WHERE a.product_id=f.product_id AND a.adjust_quantity=f.actual_qty
              AND a.quantity_before=f.live_stock_before AND a.quantity_after=f.stock_after
              AND a.reason='补货入库(预测驱动)')"""))
    check("C5 每个成功行都有匹配的库存调整流水（数量与前后库存逐项相同）", bad == 0, f"违规 {bad} 行")

    total_now = int(one("SET NOCOUNT ON; SELECT SUM(quantity) FROM dbo.inventory"))
    restocked = int(one("SET NOCOUNT ON; SELECT ISNULL(SUM(actual_qty),0) FROM dbo.restock_feedback WHERE line_status='成功'"))
    # 并发压测会临时压低再还原库存（reason 以“并发压测”开头，净和为 0），
    # 这类“非补货入库”的调整必须计入对账，否则合计对不上。
    other_adj = int(one("""SET NOCOUNT ON;
        SELECT ISNULL(SUM(adjust_quantity),0) FROM dbo.inventory_adjustment
        WHERE reason NOT LIKE N'补货入库%'"""))
    expect_total = BASELINE_TOTAL + restocked + other_adj
    check("C6 当前库存合计 = 基线 + 成功补货量 + 其他调整", total_now == expect_total,
          f"基线 {BASELINE_TOTAL} + 补货 {restocked} + 其他调整 {other_adj} = {expect_total}，实际 {total_now}")

    s1 = int(one("SET NOCOUNT ON; SELECT ISNULL(SUM(actual_qty),0) FROM dbo.restock_feedback WHERE line_status='成功'"))
    s2 = int(one("SET NOCOUNT ON; SELECT ISNULL(SUM(restock_quantity),0) FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL"))
    s3 = int(one("SET NOCOUNT ON; SELECT ISNULL(SUM(adjust_quantity),0) FROM dbo.inventory_adjustment WHERE reason='补货入库(预测驱动)'"))
    check("C7 反馈量、补货单量、调整流水量三者相等（三方对账）", s1 == s2 == s3, f"{s1} / {s2} / {s3}")

    # ---------------- D 事务与失败留痕 ----------------
    fid = one("SET NOCOUNT ON; SELECT TOP 1 batch_id FROM dbo.restock_batch WHERE batch_status='失败' ORDER BY batch_id")
    if fid:
        n_order = int(one(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE batch_id={fid} AND restock_id IS NOT NULL"))
        check("D1 失败批次没有留下补货单（事务整体回滚）", n_order == 0, f"batch_id={fid}，补货单 {n_order} 张")

        msg = one(f"SET NOCOUNT ON; SELECT ISNULL(error_msg,'') FROM dbo.restock_batch WHERE batch_id={fid}")
        n_fail = int(one(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE batch_id={fid} AND line_status='失败'"))
        n_all = int(one(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE batch_id={fid}"))
        check("D2 失败批次有原因，且 10 个商品都写了失败反馈", len(msg) > 5 and n_fail == 10 and n_all == 10,
              f"原因“{msg[:28]}…”，失败行 {n_fail}/10")

        bad = int(one(f"SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback WHERE batch_id={fid} AND actual_qty <> 0"))
        check("D3 失败反馈的实际补货量都是 0（回滚后没有被写成补过货）", bad == 0, f"违规 {bad} 行")
    else:
        check("D1/D2/D3 失败批次留痕（先跑 test_loop.sql 场景 1）", False, "库里没有失败批次")

    # ---------------- E 幂等 ----------------
    dup = q("""SET NOCOUNT ON;
        SELECT prediction_run_id, product_id, COUNT(*) FROM dbo.restock_order
        WHERE prediction_run_id IS NOT NULL GROUP BY prediction_run_id, product_id HAVING COUNT(*) > 1""")
    check("E1 同一预测运行下每个商品最多一张补货单", not dup, "" if not dup else str(dup))

    # E2：找“同一预测运行被补第二次”的那些批次（前一次已成功入库），它们必须实入 0。
    # 不取“最后一批”——每日调度会不断追加新的正常批次，最后一批本该有量。
    rep_batch = one("""SET NOCOUNT ON;
        SELECT MAX(b.batch_id) FROM dbo.restock_batch b
        WHERE b.batch_status='成功' AND EXISTS (
            SELECT 1 FROM dbo.restock_batch p
            WHERE p.prediction_run_id = b.prediction_run_id
              AND p.batch_status='成功' AND p.batch_id < b.batch_id
              AND EXISTS (SELECT 1 FROM dbo.restock_feedback f
                          WHERE f.batch_id=p.batch_id AND f.line_status='成功'))""")
    if rep_batch:
        rep_actual = int(one(f"SET NOCOUNT ON; SELECT ISNULL(SUM(actual_qty),0) FROM dbo.restock_feedback WHERE batch_id={rep_batch}"))
        n_ok_batches = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_batch WHERE batch_status='成功'"))
        check("E2 重复执行的那一批实际入库为 0（没有重复加库存）", rep_actual == 0,
              f"成功批次 {n_ok_batches} 个；重复批次 batch_id={rep_batch}，实入 {rep_actual} 件")
    else:
        check("E2 重复执行的那一批实际入库为 0（没有重复加库存）", False,
              "库里找不到“同 run 补第二次”的批次（先跑 test_loop.sql 场景 3 或 并发压测.ps1 实验 B）")

    # ---------------- F 追溯 ----------------
    bad = int(one("""SET NOCOUNT ON;
        SELECT COUNT(*) FROM dbo.restock_order o
        LEFT JOIN retail_ml.dbo.prediction_run r ON r.run_id = o.prediction_run_id
        WHERE o.prediction_run_id IS NOT NULL AND (r.run_id IS NULL OR r.status <> '成功')"""))
    check("F1 每张补货单都能反查到成功的预测运行（跨库可追溯）", bad == 0, f"违规 {bad} 张")

    n_v = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.vw_restock_trace"))
    n_f = int(one("SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.restock_feedback"))
    check("F2 追溯视图行数 = 反馈行数（不多不少）", n_v == n_f, f"视图 {n_v} 行 / 反馈 {n_f} 行")

    st = one("SET NOCOUNT ON; SELECT status FROM dbo.product WHERE product_id='P0009'")
    st10 = one("SET NOCOUNT ON; SELECT status FROM dbo.product WHERE product_id='P0010'")
    check("F3 缺货商品补货后恢复在售，下架商品保持下架", st == "在售" and st10 == "下架", f"P0009={st}，P0010={st10}")

    # ---------------- 汇总 ----------------
    ok = sum(1 for _, o, _ in results if o)
    fail = len(results) - ok
    print("-" * 78)
    print(f"共 {len(results)} 项：PASS {ok}，FAIL {fail}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("第17周 预测驱动补货闭环检查\n")
        fh.write("=" * 70 + "\n")
        for name, o, detail in results:
            fh.write(f"[{'PASS' if o else 'FAIL'}] {name}" + (f"\t{detail}" if detail else "") + "\n")
        fh.write("-" * 70 + f"\n共 {len(results)} 项：PASS {ok}，FAIL {fail}\n")
    print(f"结果已写入 {OUT}")
    sys.exit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()