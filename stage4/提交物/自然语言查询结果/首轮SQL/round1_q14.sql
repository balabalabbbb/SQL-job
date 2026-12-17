-- 第14周 · 第一轮生成 | Q14 | 综合 / 多表左连接+计算列
-- 问题：生成补货优先级清单：对库存不足的商品，按近 30 天成交销量从高到低排，给出商品编号、商品名、现有库存、缺口、近 30 天销量和建议补货量（缺口 + 近 30 天销量）。
-- 模板：v1（sha256:8d35e0ac7852b29e） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:12:04+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT i.product_id,
       p.product_name,
       i.quantity,
       i.min_threshold - i.quantity                          AS shortage_qty,
       SUM(oi.quantity)                                      AS qty_30d,
       (i.min_threshold - i.quantity) + SUM(oi.quantity)     AS suggest_qty
FROM inventory    i
JOIN product      p  ON p.product_id = i.product_id
JOIN order_item   oi ON oi.product_id = i.product_id
JOIN orders       o  ON o.order_id = oi.order_id
WHERE i.quantity <= i.min_threshold
  AND o.order_time >= DATEADD(day, -30, (SELECT MAX(order_time) FROM orders))
GROUP BY i.product_id, p.product_name, i.quantity, i.min_threshold
ORDER BY qty_30d DESC;
