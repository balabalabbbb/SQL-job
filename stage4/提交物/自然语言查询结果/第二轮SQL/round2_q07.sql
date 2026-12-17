-- 第14周 · 第二轮生成 | Q07 | 中等 / 连接+分组
-- 问题：每位收银员各处理了多少张成交订单、合计金额多少？按合计金额降序。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT e.employee_name,
       COUNT(*)            AS order_count,
       SUM(o.total_amount) AS total_amount
FROM orders   o
JOIN employee e ON e.employee_id = o.cashier_id
WHERE o.order_status = '已支付'
GROUP BY e.employee_name
ORDER BY total_amount DESC;
