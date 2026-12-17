/* ==========================================================================
   第 15 周 · 特征数据集构造（feature_dataset.sql）
   --------------------------------------------------------------------------
   输出 dbo.feature_dataset：**一商品一天一行**，商品 × 日期全网格，没有成交的
   日子补 0，并带上日历特征、滞后特征和训练/测试划分标记。

   统计口径（与数据说明、第 14 周保持一致）：
     · 只统计 order_status = '已支付' 的订单；
     · 销量 = SUM(order_item.quantity)，单位"件"，不是订单数；
     · 商品范围 = dim_product 里的 10 个在售商品；
     · 金额 = SUM(order_item.subtotal)（明细口径，第 14 周已知它与主表金额存在差异）。

   关键写法：
     1) 用日历维表做驱动表 CROSS JOIN 商品维表，得到完整网格，再 LEFT JOIN 日聚合，
        这样"没卖出去的那天"才会出现，且销量是 0 而不是缺行；
     2) 滞后特征 LAG/滑动均值都在补 0 之后的网格上算，否则窗口会被跳过无销量的日期；
     3) 训练/测试按日期切分（@train_end），绝不随机打乱。
   执行：
     sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -i feature_dataset.sql -W -s "|" -f 65001
   ========================================================================== */

USE retail_ml;
GO
SET NOCOUNT ON;

DECLARE @start     date = '2026-09-11';   -- 数据集起点
DECLARE @end       date = '2026-12-17';   -- 数据集终点（v2：延到 2026-12-17，98 天）
DECLARE @train_end date = '2026-12-03';   -- 训练集最后一天，之后归测试集（测试集固定最后 14 天）

IF OBJECT_ID('dbo.feature_dataset', 'U') IS NOT NULL DROP TABLE dbo.feature_dataset;
CREATE TABLE dbo.feature_dataset (
    product_id    varchar(10)   NOT NULL,
    product_name  nvarchar(50)  NOT NULL,
    category_name nvarchar(20)  NOT NULL,
    sale_price    decimal(10,2) NOT NULL,
    cal_date      date          NOT NULL,
    day_index     int           NOT NULL,      -- 窗口内第几天，1 起
    day_of_week   tinyint       NOT NULL,      -- 1=周一 … 7=周日
    dow_name      nvarchar(6)   NOT NULL,
    is_weekend    bit           NOT NULL,
    is_holiday    bit           NOT NULL,
    holiday_name  nvarchar(20)  NULL,
    is_promo      bit           NOT NULL,
    promo_name    nvarchar(20)  NULL,
    qty           int           NOT NULL,      -- 目标变量：当日销量（件）
    amount        decimal(10,2) NOT NULL,
    order_cnt     int           NOT NULL,      -- 当日有多少张已支付订单含该商品
    end_qty       int           NOT NULL,      -- 当日结存库存
    min_threshold int           NOT NULL,
    qty_lag1      int           NULL,          -- 前 1 天销量（每个商品第一天为 NULL）
    qty_lag7      int           NULL,          -- 前 7 天同星期几销量
    qty_ma7       decimal(6,2)  NULL,          -- 前 7 天（不含当天）日均销量
    split_flag    varchar(5)    NOT NULL,      -- train / test
    CONSTRAINT PK_feature_dataset PRIMARY KEY (product_id, cal_date),
    CONSTRAINT CK_feature_qty CHECK (qty >= 0),
    CONSTRAINT CK_feature_split CHECK (split_flag IN ('train','test'))
);

;WITH cal AS (
    SELECT cal_date, day_of_week, dow_name, is_weekend, is_holiday, holiday_name, is_promo, promo_name,
           DATEDIFF(day, @start, cal_date) + 1 AS day_index
    FROM dbo.dim_calendar
    WHERE cal_date BETWEEN @start AND @end
),
daily AS (
    SELECT o.order_date,
           i.product_id,
           SUM(i.quantity)          AS qty,
           SUM(i.subtotal)          AS amount,
           COUNT(DISTINCT o.order_id) AS order_cnt
    FROM dbo.fact_order o
    JOIN dbo.fact_order_item i ON i.order_id = o.order_id
    WHERE o.order_status = '已支付'
      AND o.order_date BETWEEN @start AND @end
    GROUP BY o.order_date, i.product_id
),
grid AS (
    SELECT p.product_id, p.product_name, p.category_name, p.sale_price,
           c.cal_date, c.day_index, c.day_of_week, c.dow_name,
           c.is_weekend, c.is_holiday, c.holiday_name, c.is_promo, c.promo_name,
           ISNULL(d.qty, 0)       AS qty,
           ISNULL(d.amount, 0.00) AS amount,
           ISNULL(d.order_cnt, 0) AS order_cnt,
           ISNULL(s.end_qty, 0)   AS end_qty,
           ISNULL(s.min_threshold, 0) AS min_threshold
    FROM dbo.dim_product p
    CROSS JOIN cal c
    LEFT JOIN daily d ON d.product_id = p.product_id AND d.order_date = c.cal_date
    LEFT JOIN dbo.fact_inventory_snapshot s
           ON s.product_id = p.product_id AND s.snap_date = c.cal_date
)
INSERT INTO dbo.feature_dataset
SELECT g.product_id, g.product_name, g.category_name, g.sale_price,
       g.cal_date, g.day_index, g.day_of_week, g.dow_name,
       g.is_weekend, g.is_holiday, g.holiday_name, g.is_promo, g.promo_name,
       g.qty, g.amount, g.order_cnt, g.end_qty, g.min_threshold,
       LAG(g.qty, 1) OVER (PARTITION BY g.product_id ORDER BY g.cal_date) AS qty_lag1,
       LAG(g.qty, 7) OVER (PARTITION BY g.product_id ORDER BY g.cal_date) AS qty_lag7,
       -- g.qty 是 int，AVG(int) 会按整数截断（9.43 → 9），必须先把每行转 decimal 再求平均
       -- 不足 7 天历史的行一律置 NULL（否则前 6 天得到的是 1~6 天的"部分窗口均值"，与后文不可比）
       CASE WHEN ROW_NUMBER() OVER (PARTITION BY g.product_id ORDER BY g.cal_date) >= 8
            THEN CAST(AVG(CAST(g.qty AS decimal(10,2))) OVER (PARTITION BY g.product_id ORDER BY g.cal_date
                             ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING) AS decimal(6,2))
       END AS qty_ma7,
       CASE WHEN g.cal_date <= @train_end THEN 'train' ELSE 'test' END AS split_flag
FROM grid g;

/* 建完立即自检：行数、划分、补 0 情况、口径对账 */
PRINT '== 数据集概况 ==';
SELECT COUNT(*) AS rows_total,
       COUNT(DISTINCT product_id) AS products,
       COUNT(DISTINCT cal_date) AS days,
       MIN(cal_date) AS d_from, MAX(cal_date) AS d_to,
       SUM(qty) AS qty_total, SUM(amount) AS amount_total
FROM dbo.feature_dataset;

SELECT split_flag, COUNT(*) AS rows_cnt, COUNT(DISTINCT cal_date) AS days,
       MIN(cal_date) AS d_from, MAX(cal_date) AS d_to, SUM(qty) AS qty_sum
FROM dbo.feature_dataset
GROUP BY split_flag ORDER BY split_flag DESC;

SELECT SUM(CASE WHEN qty = 0 THEN 1 ELSE 0 END) AS zero_rows,
       SUM(CASE WHEN qty > 0 THEN 1 ELSE 0 END) AS nonzero_rows
FROM dbo.feature_dataset;

/* 口径对账：数据集汇总 vs 直接按明细汇总（应完全相等） */
SELECT (SELECT SUM(qty) FROM dbo.feature_dataset) AS ds_qty,
       (SELECT SUM(i.quantity) FROM dbo.fact_order o
        JOIN dbo.fact_order_item i ON i.order_id = o.order_id
        WHERE o.order_status = '已支付'
          AND o.order_date BETWEEN @start AND @end) AS fact_qty,
       (SELECT SUM(amount) FROM dbo.feature_dataset) AS ds_amount,
       (SELECT SUM(i.subtotal) FROM dbo.fact_order o
        JOIN dbo.fact_order_item i ON i.order_id = o.order_id
        WHERE o.order_status = '已支付'
          AND o.order_date BETWEEN @start AND @end) AS fact_amount;
GO