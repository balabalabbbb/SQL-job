/* ============================================================================
   第 17 周：预测驱动的补货闭环 —— 表结构与视图
   库：retail_store（第三阶段的交易库），跨库读取 retail_ml（第 15/16 周的分析库）
   执行：sqlcmd -S localhost\SQLEXPRESS -E -i 01_建表\01_loop_schema.sql -f 65001

   为什么要跨两个库
   ---------------------------------------------------------------------------
   第三阶段的 retail_store 是"跑业务"的库：product / inventory / restock_order /
   inventory_adjustment 是真实的交易表，补货事务在这里提交。
   第 15/16 周的 retail_ml 是"做分析"的库：feature_dataset 与 prediction_result
   由订单历史合成、建模得到。
   第 17 周要做的就是把两者接上：交易库的补货事务去分析库读预测，不再读人工填的数。

   设计说明
   1. restock_order 加 prediction_run_id 一列：每一张补货单都能指出"依据哪一次
      预测运行"。跨库外键在 SQL Server 里不支持，这里用普通 int + 检查脚本核对。
   2. restock_batch 一行 = 一次补货执行（可能包含多个商品）。批次在事务之前插入，
      失败时会被单独更新为"失败"——因为回滚会把事务内的写入全部撤掉。
   3. restock_feedback 一行 = 某批次对某个商品的判断结果：成功 / 跳过 / 失败，
      并写明原因。它把"预测运行 → 建议量 → 实际量 → 库存变化 → 执行状态"串起来。
   4. 视图 vw_valid_prediction_run：定义"什么算有效预测"，可被复查。
   5. 视图 vw_restock_trace：一条 SQL 就能看完整个追溯链。
   ========================================================================== */

USE retail_store;
GO

/* 本脚本要建筛选唯一索引（UX_restock_pred_run_product），
   筛选索引要求会话级 QUOTED_IDENTIFIER / ANSI_NULLS 为 ON，否则报
   “CREATE INDEX failed because the following SET options have incorrect settings” */
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
GO

/* ---------------------------------------------------------------- 1. 补货单加预测运行号 */
IF COL_LENGTH('dbo.restock_order', 'prediction_run_id') IS NULL
    ALTER TABLE dbo.restock_order ADD prediction_run_id int NULL;
GO

/* 幂等的数据库级防线：同一个预测运行、同一个商品最多只能有一张补货单。
   过程里的 IF EXISTS 只是快速路径，两个会话可能同时读到"还没有"，
   唯一索引才是最终保证（第二个会话插入时收到 2601/2627，由过程转为"跳过"）。
   用筛选索引（WHERE prediction_run_id IS NOT NULL）避免影响第11周的历史补货单（该列为 NULL）。 */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'UX_restock_pred_run_product' AND object_id = OBJECT_ID('dbo.restock_order'))
   AND NOT EXISTS (SELECT 1 FROM dbo.restock_order
                   WHERE prediction_run_id IS NOT NULL
                   GROUP BY prediction_run_id, product_id
                   HAVING COUNT(*) > 1)
BEGIN
    CREATE UNIQUE INDEX UX_restock_pred_run_product
        ON dbo.restock_order(prediction_run_id, product_id)
        WHERE prediction_run_id IS NOT NULL;
    PRINT '已创建唯一索引 UX_restock_pred_run_product';
END
ELSE
    PRINT '唯一索引 UX_restock_pred_run_product 已存在或历史数据有重复，跳过';
GO

/* ---------------------------------------------------------------- 2. 补货批次（一次执行一行） */
IF OBJECT_ID('dbo.restock_feedback', 'U') IS NOT NULL DROP TABLE dbo.restock_feedback;
IF OBJECT_ID('dbo.restock_batch', 'U')    IS NOT NULL DROP TABLE dbo.restock_batch;
GO

CREATE TABLE dbo.restock_batch (
    batch_id          int           IDENTITY(1,1) NOT NULL,
    prediction_run_id int           NOT NULL,          -- 依据的预测运行（retail_ml.dbo.prediction_run.run_id）
    predict_date      date          NOT NULL,          -- 这次补货覆盖的销售日
    operator_id       int           NOT NULL CONSTRAINT DF_batch_operator DEFAULT (1),
    batch_status      varchar(10)   NOT NULL
        CONSTRAINT CK_batch_status CHECK (batch_status IN ('运行中','成功','失败')),
    error_msg         nvarchar(400) NULL,              -- 失败原因（失败批次必有）
    started_at        datetime2(0)  NOT NULL CONSTRAINT DF_batch_start DEFAULT SYSDATETIME(),
    finished_at       datetime2(0)  NULL,
    note              nvarchar(200) NULL,
    CONSTRAINT PK_restock_batch PRIMARY KEY (batch_id)
);
GO

/* ---------------------------------------------------------------- 3. 补货反馈（批次 × 商品） */
CREATE TABLE dbo.restock_feedback (
    feedback_id       bigint        IDENTITY(1,1) NOT NULL,
    batch_id          int           NOT NULL,
    restock_id        varchar(20)   NULL,              -- 成功时对应的补货单号；跳过/失败为 NULL
    product_id        varchar(10)   NOT NULL,
    prediction_run_id int           NOT NULL,
    predict_date      date          NOT NULL,
    pred_qty_int      int           NULL,              -- 预测销量（向上取整，来自分析库）
    suggest_qty_pred  int           NULL,              -- 分析库算的建议量（基于 12-09 快照库存）
    live_stock_before int           NULL,              -- 交易库执行时的实时库存
    safety_stock      int           NULL,
    actual_qty        int           NOT NULL CONSTRAINT DF_fb_actual DEFAULT (0),  -- 实际入库量
    stock_after       int           NULL,
    line_status       varchar(10)   NOT NULL
        CONSTRAINT CK_fb_status CHECK (line_status IN ('成功','跳过','失败')),
    reason            nvarchar(200) NULL,              -- 为什么是这个结果（差异原因）
    feedback_time     datetime2(0)  NOT NULL CONSTRAINT DF_fb_time DEFAULT SYSDATETIME(),
    CONSTRAINT PK_restock_feedback PRIMARY KEY (feedback_id),
    CONSTRAINT FK_fb_batch FOREIGN KEY (batch_id) REFERENCES dbo.restock_batch(batch_id),
    CONSTRAINT FK_fb_product FOREIGN KEY (product_id) REFERENCES dbo.product(product_id),
    /* 只有"成功"行才允许有实际入库量，避免跳过/失败被写成补了货 */
    CONSTRAINT CK_fb_qty CHECK (
        (line_status = '成功' AND actual_qty > 0 AND stock_after IS NOT NULL)
     OR (line_status <> '成功' AND actual_qty = 0))
);
GO

CREATE INDEX IX_fb_batch ON dbo.restock_feedback(batch_id, line_status);
GO

/* ---------------------------------------------------------------- 4. 有效预测的定义 */
/* 有效 = 运行成功 + 10 个商品齐全 + 预测日在训练截止日之后（没拿未来数据训练）。
   同一预测日可能有多次运行，取 run_id 最大的那次。 */
CREATE OR ALTER VIEW dbo.vw_valid_prediction_run AS
SELECT x.run_id, x.run_at, x.predict_date, x.train_end, x.train_rows, x.test_rows,
       x.data_version, x.script_sha, x.result_rows,
       ROW_NUMBER() OVER (PARTITION BY x.predict_date ORDER BY x.run_id DESC) AS rn_latest
FROM (
    SELECT r.run_id, r.run_at, r.predict_date, r.train_end, r.train_rows, r.test_rows,
           r.data_version, r.script_sha,
           (SELECT COUNT(*) FROM retail_ml.dbo.prediction_result p WHERE p.run_id = r.run_id) AS result_rows
    FROM retail_ml.dbo.prediction_run r
    WHERE r.status = '成功'
      AND r.train_end < r.predict_date
) x
WHERE x.result_rows = 10;
GO

/* ---------------------------------------------------------------- 5. 追溯链视图 */
CREATE OR ALTER VIEW dbo.vw_restock_trace AS
SELECT b.batch_id, b.batch_status, b.started_at, b.finished_at,
       f.product_id, p.product_name,
       f.prediction_run_id, f.predict_date,
       f.pred_qty_int, f.suggest_qty_pred, f.live_stock_before, f.safety_stock,
       f.actual_qty, f.stock_after, f.stock_after - f.live_stock_before AS stock_delta,
       f.line_status, f.reason, f.restock_id, f.feedback_time,
       o.restock_quantity, o.restock_status, o.inbound_time
FROM dbo.restock_batch b
JOIN dbo.restock_feedback f ON f.batch_id = b.batch_id
JOIN dbo.product p          ON p.product_id = f.product_id
LEFT JOIN dbo.restock_order o ON o.restock_id = f.restock_id;
GO

/* ---------------------------------------------------------------- 6. 自检 */
SELECT '结构就绪' AS 结果,
       (SELECT COUNT(*) FROM sys.tables WHERE name IN ('restock_batch','restock_feedback')) AS 新表数,
       (SELECT COUNT(*) FROM sys.views  WHERE name IN ('vw_valid_prediction_run','vw_restock_trace')) AS 新视图数,
       (SELECT COUNT(*) FROM sys.columns WHERE object_id = OBJECT_ID('dbo.restock_order') AND name = 'prediction_run_id') AS 补货单新列,
       (SELECT COUNT(*) FROM dbo.vw_valid_prediction_run WHERE rn_latest = 1) AS 可用有效预测运行;
GO