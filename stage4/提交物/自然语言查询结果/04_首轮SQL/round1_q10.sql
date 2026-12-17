-- 第14周 · 第一轮生成 | Q10 | 较难 / 窗口函数
-- 问题：每个商品类别里销售额最高的商品是哪一个？给出类别、商品名和该商品销售额。
-- 模板：v1（sha256:8d35e0ac7852b29e） 模型：local-chat-model(人工回填通道) 生成时间：2026-12-09T13:12:04+08:00
-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。
WITH product_sales AS (
    SELECT c.category_name,
           p.product_name,
           SUM(oi.subtotal) AS total_sales,
           ROW_NUMBER() OVER (PARTITION BY c.category_name
                              ORDER BY SUM(oi.subtotal) DESC) AS rn
    FROM orders     o
    JOIN order_item oi ON oi.order_id   = o.order_id
    JOIN product    p  ON p.product_id  = oi.product_id
    JOIN category   c  ON c.category_id = p.category_id
    GROUP BY c.category_name, p.product_name
)
SELECT category_name, product_name, total_sales
FROM product_sales
WHERE rn = 1
ORDER BY category_name;
