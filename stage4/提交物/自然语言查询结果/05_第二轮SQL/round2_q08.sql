-- 第14周 · 第二轮生成 | Q08 | 中等 / 子查询EXISTS
-- 问题：买过“伊利纯牛奶250ml”的会员有哪些？只要会员编号和姓名，同一个人不要重复出现。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT DISTINCT m.member_id, m.member_name
FROM member     m
JOIN orders     o  ON o.member_id  = m.member_id
JOIN order_item oi ON oi.order_id  = o.order_id
JOIN product    p  ON p.product_id = oi.product_id
WHERE p.product_name = '伊利纯牛奶250ml';
