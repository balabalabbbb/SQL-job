-- 第14周 · 第二轮生成 | Q02 | 简单 / 排序取前N
-- 问题：库存数量最多的前 3 个商品是哪几个？给出商品编号和库存数量。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT TOP (3) product_id, quantity
FROM inventory
ORDER BY quantity DESC, product_id;
