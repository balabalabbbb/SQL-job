-- 第14周 · 第二轮生成 | Q14 | 综合 / 多表左连接+计算列
-- 问题：生成补货优先级清单：对库存不足的商品，按近 30 天成交销量从高到低排，给出商品编号、商品名、现有库存、缺口、近 30 天销量和建议补货量（缺口 + 近 30 天销量）。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
WITH base AS (
    SELECT CAST(MAX(order_time) AS date) AS base_date FROM orders
),
sale_30d AS (
    SELECT oi.product_id, SUM(oi.quantity) AS qty
    FROM orders     o
    JOIN order_item oi ON oi.order_id = o.order_id
    CROSS JOIN base b
    WHERE o.order_status = '已支付'
      AND CAST(o.order_time AS date) BETWEEN DATEADD(day, -29, b.base_date) AND b.base_date
    GROUP BY oi.product_id
)
SELECT i.product_id,
       p.product_name,
       i.quantity,
       i.min_threshold - i.quantity                      AS shortage_qty,
       ISNULL(s.qty, 0)                                  AS qty_30d,
       (i.min_threshold - i.quantity) + ISNULL(s.qty, 0) AS suggest_qty
FROM inventory    i
JOIN product      p ON p.product_id = i.product_id
LEFT JOIN sale_30d s ON s.product_id = i.product_id
WHERE i.quantity <= i.min_threshold
ORDER BY qty_30d DESC, i.product_id;
