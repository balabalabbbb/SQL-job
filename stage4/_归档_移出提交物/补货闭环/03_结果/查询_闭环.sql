/* ============================================================================
   查询_闭环.sql —— 补货闭环的代表性查询（运行后另存为 03_结果\闭环记录.txt）
   执行：sqlcmd -S localhost\SQLEXPRESS -E -i 03_结果\查询_闭环.sql -W -s "|" -f 65001
   ========================================================================== */

USE retail_store;
GO
SET NOCOUNT ON;

PRINT '=== 1. 有效预测怎么选出来的（同一天多次运行，只取最新且完整的）===';
SELECT run_id, predict_date AS 预测日, train_end AS 训练截止, result_rows AS 结果行数,
       CASE WHEN rn_latest = 1 THEN '← 本次使用（最新）' ELSE '历史运行，未被使用' END AS 说明
FROM dbo.vw_valid_prediction_run
ORDER BY predict_date, run_id;
PRINT '--- 失败运行不进候选：';
SELECT run_id, predict_date, status, ISNULL(LEFT(error_msg, 30), '') AS 失败原因
FROM retail_ml.dbo.prediction_run WHERE status <> '成功' ORDER BY run_id;

PRINT '';
PRINT '=== 2. 批次：每次补货执行一行 ===';
SELECT batch_id, prediction_run_id AS 预测运行, predict_date AS 补货日, batch_status AS 状态,
       CONVERT(varchar(19), started_at, 120) AS 开始时间,
       ISNULL(LEFT(error_msg, 30), '') AS 失败原因,
       ISNULL(note, '') AS 备注
FROM dbo.restock_batch ORDER BY batch_id;

PRINT '';
PRINT '=== 3. 补货反馈：预测 → 建议 → 实际 → 库存变化 → 状态 ===';
SELECT b.batch_id, f.product_id, f.pred_qty_int AS 预测, f.suggest_qty_pred AS 分析库建议,
       f.live_stock_before AS 补前库存, f.actual_qty AS 实际补货, f.stock_after AS 补后库存,
       f.line_status AS 状态, LEFT(ISNULL(f.reason, ''), 62) AS 原因
FROM dbo.restock_feedback f JOIN dbo.restock_batch b ON b.batch_id = f.batch_id
WHERE b.batch_status = '成功'
ORDER BY b.batch_id, f.product_id;

PRINT '';
PRINT '=== 4. 追溯链：补货单与预测运行、调整流水、商品逐项对应 ===';
SELECT t.batch_id, t.restock_id, t.product_id, t.product_name,
       t.prediction_run_id AS 预测运行, t.predict_date AS 补货日,
       t.pred_qty_int AS 预测, t.live_stock_before AS 补前, t.actual_qty AS 补货,
       t.stock_after AS 补后, t.stock_delta AS 库存增量,
       t.restock_quantity AS 单据数量, t.restock_status AS 单据状态,
       (SELECT COUNT(*) FROM dbo.inventory_adjustment a
        WHERE a.product_id = t.product_id AND a.quantity_after = t.stock_after
          AND a.reason = '补货入库(预测驱动)') AS 对应调整流水
FROM dbo.vw_restock_trace t
WHERE t.line_status = '成功'
ORDER BY t.product_id;

PRINT '';
PRINT '=== 5. 库存与流水核对：补货量合计 = 库存增量合计 = 调整流水合计 ===';
SELECT (SELECT SUM(actual_qty) FROM dbo.restock_feedback WHERE line_status = '成功') AS 反馈实际量合计,
       (SELECT SUM(adjust_quantity) FROM dbo.inventory_adjustment WHERE reason = '补货入库(预测驱动)') AS 调整流水合计,
       (SELECT SUM(restock_quantity) FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL) AS 补货单合计,
       (SELECT SUM(quantity) FROM dbo.inventory) - 385 AS 库存净增量;

PRINT '';
PRINT '=== 6. 失败批次：回滚后没有任何业务写入，但反馈仍在 ===';
SELECT b.batch_id, b.batch_status,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id = b.batch_id AND f.restock_id IS NOT NULL) AS 该批次补货单,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id = b.batch_id) AS 反馈行数,
       (SELECT COUNT(*) FROM dbo.restock_feedback f WHERE f.batch_id = b.batch_id AND f.line_status = '失败') AS 失败行数
FROM dbo.restock_batch b WHERE b.batch_status = '失败';

PRINT '';
PRINT '=== 7. 幂等：同一预测运行下每个商品最多一张补货单 ===';
SELECT prediction_run_id, COUNT(*) AS 补货单数, COUNT(DISTINCT product_id) AS 商品数,
       CASE WHEN COUNT(*) = COUNT(DISTINCT product_id) THEN '无重复' ELSE '有重复' END AS 结论
FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL
GROUP BY prediction_run_id;

PRINT '';
PRINT '=== 8. 补货后的商品状态与库存 ===';
SELECT i.product_id, p.product_name, p.status AS 商品状态, i.quantity AS 库存
FROM dbo.inventory i JOIN dbo.product p ON p.product_id = i.product_id
ORDER BY i.product_id;
GO