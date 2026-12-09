-- 第14周 · 第一轮生成 | Q06 | 中等 / 聚合+HAVING
-- 问题：哪些商品的累计销售额超过 30 元？给出商品名称和销售额，按销售额降序。
-- 模板：v1（sha256:8d35e0ac7852b29e） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:12:04+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT p.product_name,
       SUM(oi.subtotal) AS total_sales
FROM orders o
JOIN order_item oi ON oi.order_id  = o.order_id
JOIN product    p  ON p.product_id = oi.product_id
GROUP BY p.product_name
HAVING SUM(oi.subtotal) > 30
ORDER BY total_sales DESC;
