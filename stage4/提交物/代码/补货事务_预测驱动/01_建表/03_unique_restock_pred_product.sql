-- ============================================================
-- 03_unique_restock_pred_product.sql
-- 补货幂等的数据库级约束（在既有库上增量执行，不重建表）
-- ------------------------------------------------------------
-- 为什么要它：
--   usp_restock_from_prediction 里用 "IF EXISTS(该 run 该商品已有补货单) THEN 跳过"
--   做幂等，但"检查"和"插入"之间存在时间窗：两个会话可能同时读到"还没有"，
--   然后都去插入 → 同一 (prediction_run_id, product_id) 出现两张补货单、库存被加两次。
--   唯一索引把最终判断交给数据库，第二个插入者必然失败（2601/2627），
--   过程内已捕获该错误并记为"跳过（并发冲突）"。
-- 注意：筛选索引 WHERE prediction_run_id IS NOT NULL，不影响第11周的历史补货单。
-- 幂等：可重复执行。
-- ============================================================

USE retail_store;
GO

SET NOCOUNT ON;
-- 筛选索引/计算列索引要求这些 SET 选项为 ON（sqlcmd 默认是 OFF，会报 1934）
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;

-- 先核查历史数据：有重复就不能建唯一索引，必须先人工处理
IF EXISTS (SELECT 1 FROM dbo.restock_order
           WHERE prediction_run_id IS NOT NULL
           GROUP BY prediction_run_id, product_id
           HAVING COUNT(*) > 1)
BEGIN
    PRINT '存在 (prediction_run_id, product_id) 重复数据，未创建唯一索引，请先核查：';
    SELECT prediction_run_id, product_id, COUNT(*) AS 重复数
    FROM dbo.restock_order
    WHERE prediction_run_id IS NOT NULL
    GROUP BY prediction_run_id, product_id
    HAVING COUNT(*) > 1;
END
ELSE
BEGIN
    IF NOT EXISTS (SELECT 1 FROM sys.indexes
                   WHERE name = 'UX_restock_pred_run_product'
                     AND object_id = OBJECT_ID('dbo.restock_order'))
    BEGIN
        CREATE UNIQUE INDEX UX_restock_pred_run_product
            ON dbo.restock_order(prediction_run_id, product_id)
            WHERE prediction_run_id IS NOT NULL;
        PRINT '已创建唯一索引 UX_restock_pred_run_product';
    END
    ELSE
        PRINT '唯一索引 UX_restock_pred_run_product 已存在，跳过';
END
GO

-- 校验
SELECT i.name AS 索引名, i.is_unique AS 是否唯一, i.has_filter AS 是否筛选索引,
       i.filter_definition AS 筛选条件
FROM sys.indexes i
WHERE i.object_id = OBJECT_ID('dbo.restock_order') AND i.name LIKE 'UX_restock%';
