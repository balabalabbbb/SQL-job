-- 第14周 · 第一轮生成 | Q12 | 较难 / 数据一致性对账
-- 问题：收银对账：哪些订单的主表金额与明细小计之和对不上？给出订单号、主表金额、明细合计、差额。
-- 模板：v1（sha256:8d35e0ac7852b29e） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:12:04+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT o.order_id,
       o.total_amount,
       ISNULL(SUM(oi.subtotal), 0)                        AS item_total,
       o.total_amount - ISNULL(SUM(oi.subtotal), 0)       AS diff_amount
FROM orders o
LEFT JOIN order_item oi ON oi.order_id = o.order_id
GROUP BY o.order_id, o.total_amount
HAVING o.total_amount <> ISNULL(SUM(oi.subtotal), 0)
ORDER BY o.order_id;
