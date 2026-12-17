-- 第14周 · 第一轮生成 | Q11 | 较难 / 日期序列补0
-- 问题：按天统计 2026-09-10 到 2026-09-15 每天的成交订单数和销售额，没有成交的日子也要列出来并显示 0。
-- 模板：v1（sha256:8d35e0ac7852b29e） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:12:04+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT CAST(order_time AS date) AS sale_date,
       COUNT(*)                 AS order_count,
       SUM(total_amount)        AS total_sales
FROM orders
WHERE order_time >= '2026-09-10'
  AND order_time <  '2026-09-16'
GROUP BY CAST(order_time AS date)
ORDER BY sale_date;
