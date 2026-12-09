-- 第14周 · 第二轮生成 | Q01 | 简单 / 单表筛选
-- 问题：现在哪些商品的库存已经跌到安全库存线及以下？请列出商品编号、现有库存、安全库存阈值和还差多少件。
-- 模板：v2（sha256:38e4acdad26ae7fe） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:13:09+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
SELECT i.product_id,
       i.quantity,
       i.min_threshold,
       i.min_threshold - i.quantity AS shortage_qty
FROM inventory i
WHERE i.quantity <= i.min_threshold
ORDER BY shortage_qty DESC, i.product_id;
