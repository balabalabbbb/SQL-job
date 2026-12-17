-- 第14周 · 第二轮生成 | Q04 | 中等 / 多表连接+NULL处理
-- 问题：给每一张订单补上会员姓名和收银员姓名，没有会员的订单在会员姓名处显示“散客”。给出订单号、会员姓名、收银员姓名、订单金额。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT o.order_id,
       ISNULL(m.member_name, '散客') AS member_name,
       e.employee_name              AS cashier_name,
       o.total_amount
FROM orders o
LEFT JOIN member   m ON m.member_id   = o.member_id
LEFT JOIN employee e ON e.employee_id = o.cashier_id
ORDER BY o.order_id;
