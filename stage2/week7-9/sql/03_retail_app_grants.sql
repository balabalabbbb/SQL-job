-- ============================================================
-- 03_retail_app_grants.sql
-- 应用账号 retail_app 的最小必要权限（只授 DML + 必要 EXECUTE，不授任何 DDL）
-- ------------------------------------------------------------
-- 问题：库里 retail_app 原来只有 orders 的 SELECT/UPDATE、
--       inventory_adjustment 的 INSERT/SELECT 和几个函数/过程的 EXECUTE，
--       product / inventory / order_item / member / employee 一行权限都没有。
--       用这个账号启动应用，商品列表、库存、下单全都会报"拒绝了对对象 ... 的 SELECT 权限"，
--       表现成接口 500，很容易被误判成代码 bug。
-- 方案：按应用实际读写的表逐项授权，仍保持最小权限：
--   · 只授予 SELECT / INSERT / UPDATE / DELETE 与两处 EXECUTE；
--   · 不授予 ALTER / CONTROL / DDL，表结构调整仍只能用 dbo 或部署脚本完成。
-- 幂等：可重复执行。
-- ============================================================

USE retail_store;
GO

SET NOCOUNT ON;

-- 读取（列表/详情/登录校验/下单前校验）
GRANT SELECT ON dbo.product            TO retail_app;
GRANT SELECT ON dbo.category           TO retail_app;
GRANT SELECT ON dbo.inventory          TO retail_app;
GRANT SELECT ON dbo.member             TO retail_app;
GRANT SELECT ON dbo.employee           TO retail_app;
GRANT SELECT ON dbo.order_item         TO retail_app;
GRANT SELECT ON dbo.orders             TO retail_app;
IF OBJECT_ID('dbo.inventory_adjustment') IS NOT NULL
    GRANT SELECT ON dbo.inventory_adjustment TO retail_app;

-- 写入（商品 CRUD、库存扣减/返还、订单与明细、会员积分）
GRANT INSERT, UPDATE, DELETE ON dbo.product  TO retail_app;
GRANT INSERT, UPDATE, DELETE ON dbo.inventory TO retail_app;
GRANT INSERT, UPDATE, DELETE ON dbo.order_item TO retail_app;
GRANT INSERT, UPDATE, DELETE ON dbo.orders   TO retail_app;
GRANT UPDATE ON dbo.member                   TO retail_app;

-- 编号与数据库程序对象
GRANT UPDATE ON OBJECT::dbo.seq_order_no TO retail_app;
IF OBJECT_ID('dbo.usp_sales_statistics') IS NOT NULL
    GRANT EXECUTE ON dbo.usp_sales_statistics TO retail_app;
IF OBJECT_ID('dbo.usp_adjust_inventory') IS NOT NULL
    GRANT EXECUTE ON dbo.usp_adjust_inventory TO retail_app;
IF OBJECT_ID('dbo.fn_sales_summary') IS NOT NULL
    GRANT SELECT ON dbo.fn_sales_summary TO retail_app;
IF OBJECT_ID('dbo.fn_discount_rate') IS NOT NULL
    GRANT EXECUTE ON dbo.fn_discount_rate TO retail_app;
IF OBJECT_ID('dbo.fn_discount_amount') IS NOT NULL
    GRANT EXECUTE ON dbo.fn_discount_amount TO retail_app;
GO

-- 校验：列出零售应用账号当前持有的对象权限
SELECT OBJECT_NAME(p.major_id) AS 对象, p.permission_name AS 权限, p.state_desc AS 状态
FROM sys.database_permissions p
WHERE p.grantee_principal_id = USER_ID('retail_app') AND p.class_desc = 'OBJECT_OR_COLUMN'
ORDER BY 对象, 权限;
