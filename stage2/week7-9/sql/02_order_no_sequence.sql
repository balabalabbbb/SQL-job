-- ============================================================
-- 02_order_no_sequence.sql
-- 订单号生成：改用数据库序列（并发安全）
-- ------------------------------------------------------------
-- 背景：原实现用 "SELECT MAX(...)+1" 生成订单号：
--       · 两个会话同时下单会取到同一个号 → 主键冲突；
--       · 按 LENGTH=7 找"新格式"时对不上实际 17 位单号，MAX 恒为 NULL，
--         结果每次都是 ORD0001，第二单必然主键冲突。
-- 方案：dbo.seq_order_no 序列 + 日期前缀，订单号 = ORD + yyyyMMdd + 6 位序列（共 17 位）。
--       序列由数据库保证唯一；回滚会留下空洞，但单号只要求唯一、不要求连续。
-- 幂等：可重复执行。
-- ============================================================

USE retail_store;
GO

SET NOCOUNT ON;

IF NOT EXISTS (SELECT 1 FROM sys.sequences WHERE name = 'seq_order_no' AND schema_id = SCHEMA_ID('dbo'))
BEGIN
    CREATE SEQUENCE dbo.seq_order_no
        AS BIGINT
        START WITH 1
        INCREMENT BY 1
        MINVALUE 1
        NO MAXVALUE
        CACHE 50;
    PRINT '已创建序列 dbo.seq_order_no';
END
ELSE
    PRINT '序列 dbo.seq_order_no 已存在，跳过';
GO

-- 应用账号需要有取号权限（NEXT VALUE FOR 需要对序列有 UPDATE 权限）
IF EXISTS (SELECT 1 FROM sys.database_principals WHERE name = 'retail_app')
BEGIN
    GRANT UPDATE ON OBJECT::dbo.seq_order_no TO retail_app;
    PRINT '已授予 retail_app 对 dbo.seq_order_no 的 UPDATE 权限';
END
GO

-- 校验：连续取两个号，确认格式与唯一性
DECLARE @id1 VARCHAR(20), @id2 VARCHAR(20);
SELECT @id1 = 'ORD' + CONVERT(char(8), CAST(SYSDATETIME() AS date), 112)
             + RIGHT('000000' + CAST(NEXT VALUE FOR dbo.seq_order_no AS varchar(10)), 6);
SELECT @id2 = 'ORD' + CONVERT(char(8), CAST(SYSDATETIME() AS date), 112)
             + RIGHT('000000' + CAST(NEXT VALUE FOR dbo.seq_order_no AS varchar(10)), 6);
SELECT @id1 AS 第一号, LEN(@id1) AS 长度, @id2 AS 第二号, LEN(@id2) AS 长度2,
       CASE WHEN @id1 <> @id2 AND LEN(@id1) <= 20 THEN 'PASS' ELSE 'FAIL' END AS 校验;
