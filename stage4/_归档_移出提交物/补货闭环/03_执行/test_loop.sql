/* ============================================================================
   test_loop.sql —— 补货闭环的四个场景，一次跑完
   执行：sqlcmd -S localhost\SQLEXPRESS -E -i 03_执行\test_loop.sql -f 65001 -W -s "|"
   前置：01_loop_schema.sql、02_restock_from_prediction.sql、00_重置演示环境.sql 已执行

   场景 0  过期日期：故意传一个早于最新有效预测日的日期，应被过程拒绝（THROW 53102）。
   场景 1  失败回滚：连补两个商品后主动抛错，验证补货单/库存/流水/成功反馈一起撤回，
           且批次与失败反馈在回滚之后仍被独立写入。
   场景 2  正常提交：按最新有效预测日重跑，库存按 max(0, 预测+安全−实时库存) 补足。
   场景 3  重复执行：再跑一次，验证同一预测运行下的商品不会被重复入库（幂等）。

   注意：补货日不写死，取 vw_valid_prediction_run 里的最新有效预测日，
   所以数据窗口往后延（第 15 周 v1 → v2）后本脚本无需修改。
   ========================================================================== */

USE retail_store;
GO

SET NOCOUNT ON;

/* ---------- 取本次补货依据：最新有效预测 ---------- */
DECLARE @pd  DATE;
DECLARE @run INT;
SELECT @pd  = MAX(predict_date) FROM dbo.vw_valid_prediction_run WHERE rn_latest = 1;
SELECT @run = MAX(run_id)       FROM dbo.vw_valid_prediction_run WHERE rn_latest = 1 AND predict_date = @pd;

PRINT '============================================================';
PRINT '本次补货依据：最新有效预测日 ' + CONVERT(VARCHAR(10), @pd, 23)
    + '，对应 run_id=' + CAST(@run AS VARCHAR(10));
PRINT '============================================================';

PRINT '';
PRINT '============================================================';
PRINT '场景 0：过期日期应被拒绝（传早于最新有效预测日的日期）';
PRINT '============================================================';
BEGIN TRY
    DECLARE @stale DATE = DATEADD(DAY, -8, @pd);
    PRINT '传入补货日 ' + CONVERT(VARCHAR(10), @stale, 23) + '（早于最新有效预测日）';
    EXEC dbo.usp_restock_from_prediction @predict_date = @stale, @operator_id = 1;
    PRINT '!! 未被拒绝，属异常';
END TRY
BEGIN CATCH
    PRINT '已拒绝：' + ERROR_MESSAGE();
END CATCH
SELECT (SELECT COUNT(*) FROM dbo.restock_batch) AS 批次行数_应为0,
       (SELECT COUNT(*) FROM dbo.restock_order)  AS 补货单数_应为0;

PRINT '';
PRINT '============================================================';
PRINT '场景 1：失败回滚（@simulate_fail = 1）';
PRINT '============================================================';
BEGIN TRY
    EXEC dbo.usp_restock_from_prediction @predict_date = @pd, @operator_id = 1, @simulate_fail = 1;
END TRY
BEGIN CATCH
    PRINT '捕获异常：' + ERROR_MESSAGE();
END CATCH

PRINT '';
PRINT '--- 场景 1 之后的证据：批次状态 / 补货单 / 库存是否被改 / 失败反馈 ---';
SELECT batch_id, prediction_run_id, batch_status, LEFT(ISNULL(error_msg,''), 40) AS 失败原因前40字,
       started_at, finished_at
FROM dbo.restock_batch ORDER BY batch_id;

SELECT (SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL) AS 补货单数,
       (SELECT COUNT(*) FROM dbo.inventory_adjustment WHERE reason LIKE '补货入库(预测驱动)%') AS 调整流水数,
       (SELECT COUNT(*) FROM dbo.restock_feedback WHERE line_status = '失败') AS 失败反馈行,
       (SELECT COUNT(*) FROM dbo.restock_feedback WHERE line_status = '成功') AS 成功反馈行;

SELECT product_id, live_stock_before AS 库存, actual_qty AS 实际入库, line_status, LEFT(reason, 40) AS 原因
FROM dbo.restock_feedback
WHERE batch_id = (SELECT MAX(batch_id) FROM dbo.restock_batch)
ORDER BY product_id;

PRINT '============================================================';
PRINT '场景 2：正常提交（同一预测日，重新执行）';
PRINT '============================================================';
EXEC dbo.usp_restock_from_prediction @predict_date = @pd, @operator_id = 1;

PRINT '';
PRINT '--- 场景 2 之后的补货明细 ---';
SELECT product_id, pred_qty_int AS 预测取整, safety_stock AS 安全库存, live_stock_before AS 补前库存,
       actual_qty AS 实际补货, stock_after AS 补后库存, line_status AS 状态
FROM dbo.restock_feedback
WHERE batch_id = (SELECT MAX(batch_id) FROM dbo.restock_batch)
ORDER BY product_id;

PRINT '=== 场景 3：重复执行（幂等检查）==='
EXEC dbo.usp_restock_from_prediction @predict_date = @pd, @operator_id = 1;

PRINT '';
PRINT '--- 场景 3 之后的证据：没有新增补货单，全部为跳过 ---';
SELECT batch_id, prediction_run_id, batch_status FROM dbo.restock_batch ORDER BY batch_id;

SELECT line_status AS 状态, COUNT(*) AS 行数, SUM(actual_qty) AS 本批实际入库
FROM dbo.restock_feedback
WHERE batch_id = (SELECT MAX(batch_id) FROM dbo.restock_batch)
GROUP BY line_status;

SELECT (SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL) AS 补货单总数,
       (SELECT COUNT(*) FROM dbo.restock_order r WHERE r.prediction_run_id IS NOT NULL
          AND (SELECT COUNT(*) FROM dbo.restock_order r2
               WHERE r2.prediction_run_id = r.prediction_run_id AND r2.product_id = r.product_id) > 1) AS 重复补货的商品数;
GO