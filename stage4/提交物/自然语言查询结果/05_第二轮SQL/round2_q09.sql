-- 第14周 · 第二轮生成 | Q09 | 中等 / 反连接NOT EXISTS
-- 问题：有哪些会员从来没有买过饮料类商品？给出会员编号和姓名。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT m.member_id, m.member_name
FROM member m
WHERE NOT EXISTS (
    SELECT 1
    FROM orders     o
    JOIN order_item oi ON oi.order_id   = o.order_id
    JOIN product    p  ON p.product_id  = oi.product_id
    JOIN category   c  ON c.category_id = p.category_id
    WHERE o.member_id = m.member_id
      AND c.category_name = '饮料'
);
