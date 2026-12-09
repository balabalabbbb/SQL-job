-- 第14周 · 第二轮生成 | Q05 | 中等 / 分组统计
-- 问题：按商品类别统计销售情况：类别名、订单数、销售件数、销售额，按销售额从高到低。只统计真正成交的订单。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT c.category_name,
       COUNT(DISTINCT o.order_id) AS order_count,
       SUM(oi.quantity)           AS total_quantity,
       SUM(oi.subtotal)           AS total_sales
FROM orders     o
JOIN order_item oi ON oi.order_id   = o.order_id
JOIN product    p  ON p.product_id  = oi.product_id
JOIN category   c  ON c.category_id = p.category_id
WHERE o.order_status = '已支付'
GROUP BY c.category_name
ORDER BY total_sales DESC;
