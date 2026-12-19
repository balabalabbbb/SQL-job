-- ============================================================
-- 01_orders_cashier_nullable.sql
-- 订单收银员字段规则调整（会员自助下单支持）
-- ------------------------------------------------------------
-- 背景：会员登录后可自助下单，此时没有收银员经手；
--       原表 cashier_id INT NOT NULL，会员下单必然违反非空约束（接口返回 500）。
-- 规则（改后）：
--   1) cashier_id 允许 NULL —— 表示"线上自助支付，无门店收银员"；
--   2) 现金支付仍必须有收银员：CHECK (payment_method <> N'现金' OR cashier_id IS NOT NULL)；
--   3) 已支付/待支付等状态语义不变，未新增状态值，不影响既有报表口径。
-- 幂等：可重复执行。
-- ============================================================

USE retail_store;
GO

SET NOCOUNT ON;

-- 1) 允许 NULL（列类型不变，只改可空性；有外键也能改）
IF EXISTS (SELECT 1 FROM sys.columns
           WHERE object_id = OBJECT_ID('dbo.orders') AND name = 'cashier_id' AND is_nullable = 0)
BEGIN
    ALTER TABLE dbo.orders ALTER COLUMN cashier_id INT NULL;
    PRINT 'orders.cashier_id 已改为可空';
END
ELSE
    PRINT 'orders.cashier_id 已是可空，跳过';
GO

-- 2) 现金支付必须有收银员
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints
               WHERE name = 'chk_orders_cashier_by_payment' AND parent_object_id = OBJECT_ID('dbo.orders'))
BEGIN
    ALTER TABLE dbo.orders WITH CHECK
        ADD CONSTRAINT chk_orders_cashier_by_payment
        CHECK (payment_method <> N'现金' OR cashier_id IS NOT NULL);
    PRINT '已新增约束 chk_orders_cashier_by_payment';
END
ELSE
    PRINT '约束 chk_orders_cashier_by_payment 已存在，跳过';
GO

-- 3) 校验
SELECT c.name AS 列名, c.is_nullable AS 可空
FROM sys.columns c
WHERE c.object_id = OBJECT_ID('dbo.orders') AND c.name = 'cashier_id';

SELECT name AS 约束名, definition AS 定义
FROM sys.check_constraints
WHERE parent_object_id = OBJECT_ID('dbo.orders')
ORDER BY name;
