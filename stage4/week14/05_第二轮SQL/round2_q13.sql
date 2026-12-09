-- 第14周 · 第二轮生成 | Q13 | 较难 / 相对日期口径
-- 问题：以数据中最近一张订单的日期为基准，最近 7 天内下过单的会员有几位、合计消费多少（不含散客）？
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
WITH base AS (
    SELECT CAST(MAX(order_time) AS date) AS base_date FROM orders
)
SELECT COUNT(DISTINCT o.member_id) AS member_count,
       SUM(o.total_amount)         AS total_amount
FROM orders o
CROSS JOIN base b
WHERE o.order_status = '已支付'
  AND o.member_id IS NOT NULL
  AND CAST(o.order_time AS date) BETWEEN DATEADD(day, -6, b.base_date) AND b.base_date;
