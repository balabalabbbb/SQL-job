-- 第14周 · 第二轮生成 | Q11 | 较难 / 日期序列补0
-- 问题：按天统计 2026-09-10 到 2026-09-15 每天的成交订单数和销售额，没有成交的日子也要列出来并显示 0。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
WITH date_seq AS (
    SELECT CAST('2026-09-10' AS date) AS sale_date
    UNION ALL
    SELECT DATEADD(day, 1, sale_date) FROM date_seq WHERE sale_date < '2026-09-15'
),
daily AS (
    SELECT CAST(o.order_time AS date) AS sale_date,
           COUNT(*)            AS order_count,
           SUM(o.total_amount) AS total_sales
    FROM orders o
    WHERE o.order_status = '已支付'
    GROUP BY CAST(o.order_time AS date)
)
SELECT d.sale_date,
       ISNULL(t.order_count, 0) AS order_count,
       ISNULL(t.total_sales, 0) AS total_sales
FROM date_seq d
LEFT JOIN daily t ON t.sale_date = d.sale_date
ORDER BY d.sale_date
OPTION (MAXRECURSION 400);
