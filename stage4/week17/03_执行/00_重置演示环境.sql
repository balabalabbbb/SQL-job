-- 本脚本会写 restock_order；该表上有筛选唯一索引 UX_restock_pred_run_product，
-- 带筛选索引的表在做 INSERT/UPDATE/DELETE 时要求 QUOTED_IDENTIFIER / ANSI_NULLS 为 ON
-- （sqlcmd 默认 OFF，否则报 1934）。下面两行必须在 DML 之前的批中执行。
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
GO
/* ============================================================================
   00_重置演示环境.sql —— 把补货闭环的演示状态恢复到基线，便于反复复现
   执行：sqlcmd -S localhost\SQLEXPRESS -E -i 03_执行\00_重置演示环境.sql -f 65001

   做四件事：
     1. 清掉本周生成的补货单 / 批次 / 反馈 / 调整流水（只删本流程产生的行）
     2. 库存恢复为第三阶段的基线值
     3. 商品状态恢复（P0009 缺货、P0010 下架，其余在售）
     4. 打印基线，方便与执行后的状态对照
   不影响第 10—16 周的任何表。
   ========================================================================== */

USE retail_store;
GO

SET NOCOUNT ON;

/* 1. 只删"预测驱动"的痕迹 */
DELETE FROM dbo.restock_feedback;
DELETE FROM dbo.restock_batch;
DELETE FROM dbo.restock_order WHERE prediction_run_id IS NOT NULL;
DELETE FROM dbo.inventory_adjustment WHERE reason LIKE '补货入库(预测驱动)%';
/* 并发压测留下的预置/还原流水（reason 以“并发压测”开头）也属于本流程，一并清掉，否则库存对账会对不上 */
DELETE FROM dbo.inventory_adjustment WHERE reason LIKE N'并发压测%';
/* 第 10/12 周演示留下的“销售出库 / 人工补货入库”流水：它们的效果已被下面的
   “库存直接写回基线”覆盖，若继续留在这张表里会让 C6 的“合计 = 基线 + 补货 + 其他调整”
   差 3 件和 10 件。这两条流水的历史证据在第 10/12 周自己的执行结果里，这里清掉不影响它们。 */
DELETE FROM dbo.inventory_adjustment WHERE reason IN (N'销售出库', N'补货入库', N'盘点调整');
/* 第 10 周 P14“连续两次 +1”用例留下的“盘点调整”流水：库存已被本脚本写回基线，
   这些流水不再对应任何实际库存变化，留着会让 C6 的合计多算 2 件。 */

/* 2. 库存回到基线 */
UPDATE dbo.inventory SET quantity = v.q, last_updated = SYSDATETIME(), last_updated_by = 1
FROM dbo.inventory i
JOIN (VALUES
    ('P0001',  43), ('P0002',  35), ('P0003', 120), ('P0004',  60), ('P0005',  15),
    ('P0006',  25), ('P0007',  72), ('P0008',  15), ('P0009',   0), ('P0010',   0)
) AS v(pid, q) ON v.pid = i.product_id;

/* 3. 商品状态回到基线 */
UPDATE dbo.product SET status = '在售' WHERE product_id IN ('P0001','P0002','P0003','P0004','P0005','P0006','P0007','P0008');
UPDATE dbo.product SET status = '缺货' WHERE product_id = 'P0009';
UPDATE dbo.product SET status = '下架' WHERE product_id = 'P0010';

/* 4. 打印基线 */
PRINT '=== 基线（重置后）===';
SELECT i.product_id, p.product_name, p.status, i.quantity AS 库存, i.min_threshold AS 交易库安全线
FROM dbo.inventory i JOIN dbo.product p ON p.product_id = i.product_id
ORDER BY i.product_id;
GO

PRINT '重置完成：补货单/批次/反馈已清空，库存与商品状态回到第三阶段基线';
GO