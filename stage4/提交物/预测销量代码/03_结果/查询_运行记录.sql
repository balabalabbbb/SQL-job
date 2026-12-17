/* 第 16 周：运行记录与预测结果的代表性查询
   执行：sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -i 03_结果\查询_运行记录.sql -W -s "|" -f 65001
   输出另存为 03_结果\运行记录.txt（本目录已附） */

SET NOCOUNT ON;

PRINT '=== 0. 输入数据概况与抽样（P0001 最后 5 天，用于展示"输入来自数据库"）===';
SELECT COUNT(*) AS 总行数, COUNT(DISTINCT product_id) AS 商品数,
       MIN(cal_date) AS 起始日, MAX(cal_date) AS 结束日,
       SUM(CASE WHEN qty_ma7 IS NULL THEN 1 ELSE 0 END) AS ma7为空行
FROM dbo.feature_dataset;

SELECT p.cal_date, p.dow_name, p.is_weekend, p.is_holiday, ISNULL(p.holiday_name, '') AS 节假日,
       p.qty, p.qty_lag1, p.qty_ma7, p.end_qty, p.min_threshold, p.split_flag
FROM (SELECT TOP 5 * FROM dbo.feature_dataset
      WHERE product_id = 'P0001' ORDER BY cal_date DESC) p
ORDER BY p.cal_date;

PRINT '';
PRINT '=== 1. 每次运行的概况（成功与失败都列出来）===';
SELECT run_id,
       CONVERT(varchar(19), run_at, 120)      AS 运行时间,
       predict_date                            AS 预测日,
       CONVERT(varchar(10), train_start, 23) + ' ~ ' + CONVERT(varchar(10), train_end, 23) AS 训练区间,
       train_rows                              AS 训练行,
       status                                  AS 状态,
       ISNULL(LEFT(error_msg, 30), '')         AS 失败原因
FROM dbo.prediction_run
ORDER BY run_id;

PRINT '';
PRINT '=== 2. 每次运行写入了多少条预测（失败的运行应为 0 条）===';
SELECT r.run_id, r.status, COUNT(p.product_id) AS 结果行数
FROM dbo.prediction_run r
LEFT JOIN dbo.prediction_result p ON p.run_id = r.run_id
GROUP BY r.run_id, r.status
ORDER BY r.run_id;

PRINT '';
PRINT '=== 3. 最近一次成功运行的预测与补货建议（含预测时喂入的 lag1 / ma7）===';
SELECT v.run_id, v.product_id, v.product_name, v.predict_date,
       FORMAT(v.lag1_used, '0.00') AS lag1_used, FORMAT(v.ma7_used, '0.00') AS ma7_used,
       FORMAT(v.pred_qty, '0.00') AS pred_qty,
       v.pred_qty_int, v.cur_stock, v.safety_stock, v.suggest_qty
FROM dbo.vw_latest_prediction v
ORDER BY v.product_id;

PRINT '';
PRINT '=== 4. 追溯链：每次运行的数据版本与脚本指纹 ===';
SELECT run_id,
       model_name,
       data_version,
       LEFT(script_sha, 16) + '…' AS 脚本指纹前16位,
       feature_list
FROM dbo.prediction_run
ORDER BY run_id;

PRINT '';
PRINT '=== 5. 建议量为 0 的合理性核对（库存是否真的高于 预测+安全库存）===';
SELECT p.run_id, p.product_id,
       p.pred_qty_int + p.safety_stock AS 需求阈值,
       p.cur_stock                     AS 当前库存,
       p.cur_stock - (p.pred_qty_int + p.safety_stock) AS 富余,
       p.suggest_qty                   AS 建议补货
FROM dbo.prediction_result p
WHERE p.run_id = (SELECT MAX(run_id) FROM dbo.prediction_run WHERE status = '成功')
ORDER BY 富余 ASC;