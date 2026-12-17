/* 截图用：拿过期的预测日去调补货过程，验证 53102 过期保护 */
USE retail_store;
GO
SET NOCOUNT ON;
PRINT '--- 用过期预测日 2026-12-10 调用补货过程（库内最新有效预测日是 2026-12-18）---';
GO
EXEC dbo.usp_restock_from_prediction @predict_date = '2026-12-10', @operator_id = 1;
GO
PRINT '';
PRINT '--- 被拒之后的核对：批次行数 / 补货单数（不应增加）---';
SELECT COUNT(*) AS [批次行数] FROM dbo.restock_batch;
SELECT COUNT(*) AS [补货单数] FROM dbo.restock_order;
GO