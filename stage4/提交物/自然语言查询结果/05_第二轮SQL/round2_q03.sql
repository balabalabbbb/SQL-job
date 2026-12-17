-- 第14周 · 第二轮生成 | Q03 | 简单 / 日期范围
-- 问题：2026 年 9 月 15 日这一天发生了哪些订单？列出订单号、下单时间、订单金额、支付方式和订单状态，按下单时间升序。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT order_id, order_time, total_amount, payment_method, order_status
FROM orders
WHERE CAST(order_time AS date) = '2026-09-15'
ORDER BY order_time;
