/* ==========================================================================
   第 15 周 · 销量数据集构造 —— 建库建表（retail_ml）
   --------------------------------------------------------------------------
   为什么不写进 retail_store：
     第 10—14 周的实验都是基于 retail_store 的固定基线（orders 10 行等），
     往里面塞 3000 多行合成订单会让前面几周的结果无法复现。因此另开一个库
     retail_ml 专放"合成业务数据 + 特征数据集"，retail_store 一行不动。
   执行：
     sqlcmd -S localhost\SQLEXPRESS -E -i 01_schema_retail_ml.sql -f 65001
   ========================================================================== */

IF DB_ID('retail_ml') IS NULL
    CREATE DATABASE retail_ml COLLATE Chinese_PRC_CI_AS;   -- 非中文默认排序规则的实例上，中文商品名会变成 ?
GO
USE retail_ml;
GO

/* 重建前先按"先子表后父表"的顺序清掉旧表：
   明细/库存引用商品维表，订单明细引用订单主表，顺序反了会报
   "Could not drop object ... because it is referenced by a FOREIGN KEY constraint"。
   这一步让脚本可以反复执行（重跑不报错、不残留半套表）。 */
IF OBJECT_ID('dbo.feature_dataset', 'U')          IS NOT NULL DROP TABLE dbo.feature_dataset;
IF OBJECT_ID('dbo.fact_order_item', 'U')          IS NOT NULL DROP TABLE dbo.fact_order_item;
IF OBJECT_ID('dbo.fact_inventory_snapshot', 'U')  IS NOT NULL DROP TABLE dbo.fact_inventory_snapshot;
IF OBJECT_ID('dbo.fact_order', 'U')               IS NOT NULL DROP TABLE dbo.fact_order;
IF OBJECT_ID('dbo.dim_product', 'U')              IS NOT NULL DROP TABLE dbo.dim_product;
IF OBJECT_ID('dbo.dim_calendar', 'U')             IS NOT NULL DROP TABLE dbo.dim_calendar;
GO

/* 商品维表：字段与 retail_store.product 对齐（商品编号/名称/类别/售价/单位） */
CREATE TABLE dbo.dim_product (
    product_id    varchar(10)   NOT NULL PRIMARY KEY,
    product_name  nvarchar(50)  NOT NULL,
    category_name nvarchar(20)  NOT NULL,
    sale_price    decimal(10,2) NOT NULL CHECK (sale_price > 0),
    unit          nvarchar(4)   NOT NULL,
    daily_lambda  decimal(6,2)  NOT NULL   -- 合成数据用的日均销量强度（业务参数，不是观测值）
);

/* 日历维表：覆盖 2026 全年 + 2027 年 1 月，节假日/周末/促销标记集中在这里维护 */
CREATE TABLE dbo.dim_calendar (
    cal_date     date        NOT NULL PRIMARY KEY,
    day_of_week  tinyint     NOT NULL,          -- 1=周一 … 7=周日（脚本自行换算，不依赖 DATEFIRST 设置）
    dow_name     nvarchar(6) NOT NULL,
    is_weekend   bit         NOT NULL,
    is_holiday   bit         NOT NULL,
    holiday_name nvarchar(20) NULL,
    is_promo     bit         NOT NULL,
    promo_name   nvarchar(20) NULL
);

/* 订单主表 / 明细表：结构与 retail_store.orders / order_item 同义，加了 order_date 便于按天聚合 */
CREATE TABLE dbo.fact_order (
    order_id       varchar(20)   NOT NULL PRIMARY KEY,
    order_date     date          NOT NULL,
    order_time     datetime2(0)  NOT NULL,
    order_status   varchar(10)   NOT NULL
        CHECK (order_status IN ('待支付','已支付','已完成','已退款','已取消')),
    payment_method nvarchar(10)  NOT NULL
        CHECK (payment_method IN ('现金','微信','支付宝','其他')),
    member_id      varchar(10)   NULL,          -- NULL = 散客
    total_amount   decimal(10,2) NOT NULL CHECK (total_amount >= 0)
);
CREATE INDEX IX_fact_order_date ON dbo.fact_order(order_date) INCLUDE (order_status);

CREATE TABLE dbo.fact_order_item (
    item_id    int           NOT NULL PRIMARY KEY,
    order_id   varchar(20)   NOT NULL REFERENCES dbo.fact_order(order_id),
    product_id varchar(10)   NOT NULL REFERENCES dbo.dim_product(product_id),
    quantity   int           NOT NULL CHECK (quantity > 0),
    unit_price decimal(10,2) NOT NULL CHECK (unit_price > 0),
    subtotal   decimal(10,2) NOT NULL CHECK (subtotal >= 0)
);
CREATE INDEX IX_fact_item_order ON dbo.fact_order_item(order_id) INCLUDE (product_id, quantity, subtotal);
CREATE INDEX IX_fact_item_product ON dbo.fact_order_item(product_id);

/* 每日库存快照：用来和销量对上账（期初 - 当日销量 + 当日补货 = 期末） */
CREATE TABLE dbo.fact_inventory_snapshot (
    snap_date     date        NOT NULL,
    product_id    varchar(10) NOT NULL REFERENCES dbo.dim_product(product_id),
    begin_qty     int         NOT NULL,
    sold_qty      int         NOT NULL,
    restock_qty   int         NOT NULL,
    end_qty       int         NOT NULL,
    min_threshold int         NOT NULL,
    CONSTRAINT PK_inv_snap PRIMARY KEY (snap_date, product_id),
    CONSTRAINT CK_inv_balance CHECK (begin_qty - sold_qty + restock_qty = end_qty)
);
GO