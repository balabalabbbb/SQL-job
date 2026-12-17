-- 第14周 · 第一轮生成 | Q13 | 较难 / 相对日期口径
-- 问题：以数据中最近一张订单的日期为基准，最近 7 天内下过单的会员有几位、合计消费多少（不含散客）？
-- 模板：v1（sha256:8d35e0ac7852b29e） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:12:04+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT COUNT(DISTINCT o.member_id) AS member_count,
       SUM(o.total_amount)         AS total_amount
FROM orders o
WHERE o.member_id IS NOT NULL
  AND o.order_time >= DATEADD(day, -6, GETDATE());
