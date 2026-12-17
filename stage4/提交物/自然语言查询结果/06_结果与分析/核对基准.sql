SET NOCOUNT ON;
PRINT '== q1 库存不足 ==';
SELECT p.product_id, i.quantity, i.min_threshold, i.min_threshold - i.quantity AS shortage
FROM inventory i JOIN product p ON p.product_id = i.product_id
WHERE i.quantity <= i.min_threshold ORDER BY p.product_id;

PRINT '== q2 top3 库存 ==';
SELECT TOP 3 product_id, quantity FROM inventory ORDER BY quantity DESC;

PRINT '== q3 9-15 订单 ==';
SELECT order_id, order_time, total_amount, payment_method, order_status
FROM orders WHERE CAST(order_time AS date) = '2026-09-15' ORDER BY order_time;

PRINT '== q4 散客数 ==';
SELECT COUNT(*) AS null_member_cnt FROM orders WHERE member_id IS NULL;

PRINT '== q5 类别销售额（已支付） ==';
SELECT c.category_name, COUNT(DISTINCT o.order_id) AS ord_cnt, SUM(oi.quantity) AS qty, SUM(oi.subtotal) AS amt
FROM orders o JOIN order_item oi ON oi.order_id = o.order_id
JOIN product p ON p.product_id = oi.product_id
JOIN category c ON c.category_id = p.category_id
WHERE o.order_status = '已支付'
GROUP BY c.category_name ORDER BY amt DESC;

PRINT '== 总计 已支付 金额/件数 ==';
SELECT SUM(oi.subtotal) amt, SUM(oi.quantity) qty, COUNT(DISTINCT o.order_id) ord
FROM orders o JOIN order_item oi ON oi.order_id=o.order_id WHERE o.order_status='已支付';

PRINT '== orders.total_amount 已支付合计 ==';
SELECT SUM(total_amount) FROM orders WHERE order_status='已支付';

PRINT '== q6 商品销售额 >30 ==';
SELECT p.product_name, SUM(oi.subtotal) amt
FROM orders o JOIN order_item oi ON oi.order_id=o.order_id JOIN product p ON p.product_id=oi.product_id
WHERE o.order_status='已支付' GROUP BY p.product_name HAVING SUM(oi.subtotal) > 30 ORDER BY amt DESC;

PRINT '== q7 收银员 ==';
SELECT e.employee_name, COUNT(*) ord_cnt, SUM(o.total_amount) amt
FROM orders o JOIN employee e ON e.employee_id=o.cashier_id
WHERE o.order_status='已支付' GROUP BY e.employee_name ORDER BY amt DESC;

PRINT '== q8 买过牛奶的会员 ==';
SELECT DISTINCT m.member_id, m.member_name
FROM orders o JOIN order_item oi ON oi.order_id=o.order_id
JOIN product p ON p.product_id=oi.product_id JOIN member m ON m.member_id=o.member_id
WHERE p.product_name LIKE '%伊利纯牛奶%';

PRINT '== q9 没买过饮料的会员 ==';
SELECT m.member_id, m.member_name FROM member m
WHERE NOT EXISTS (
  SELECT 1 FROM orders o JOIN order_item oi ON oi.order_id=o.order_id
  JOIN product p ON p.product_id=oi.product_id JOIN category c ON c.category_id=p.category_id
  WHERE o.member_id=m.member_id AND c.category_name='饮料');

PRINT '== q10 每类第一 ==';
WITH s AS (
 SELECT c.category_name, p.product_name, SUM(oi.subtotal) amt,
        RANK() OVER (PARTITION BY c.category_name ORDER BY SUM(oi.subtotal) DESC) rk
 FROM orders o JOIN order_item oi ON oi.order_id=o.order_id
 JOIN product p ON p.product_id=oi.product_id JOIN category c ON c.category_id=p.category_id
 WHERE o.order_status='已支付' GROUP BY c.category_name, p.product_name)
SELECT category_name, product_name, amt FROM s WHERE rk=1 ORDER BY category_name;

PRINT '== q11 每日 ==';
SELECT CAST(o.order_time AS date) d, COUNT(*) c, SUM(o.total_amount) amt
FROM orders o WHERE o.order_status='已支付' GROUP BY CAST(o.order_time AS date) ORDER BY d;

PRINT '== 最大订单日期 ==';
SELECT MAX(CAST(order_time AS date)) FROM orders WHERE order_status='已支付';

PRINT '== q12 毛利 top5 ==';
SELECT TOP 5 p.product_name,
       SUM((oi.unit_price - p.purchase_price) * oi.quantity) profit,
       SUM(oi.subtotal) amt,
       CAST(SUM((oi.unit_price - p.purchase_price) * oi.quantity) / SUM(oi.subtotal) AS decimal(6,4)) rate
FROM orders o JOIN order_item oi ON oi.order_id=o.order_id JOIN product p ON p.product_id=oi.product_id
WHERE o.order_status='已支付' GROUP BY p.product_name ORDER BY profit DESC;

PRINT '== q13 近7天会员 ==';
SELECT COUNT(DISTINCT member_id) mem_cnt, SUM(total_amount) amt, COUNT(*) ord
FROM orders WHERE order_status='已支付' AND member_id IS NOT NULL
AND CAST(order_time AS date) BETWEEN DATEADD(day,-6,'2026-09-15') AND '2026-09-15';

PRINT '== q14 补货清单 ==';
SELECT p.product_id, p.product_name, i.quantity, i.min_threshold,
       i.min_threshold - i.quantity AS shortage,
       ISNULL(s.qty,0) AS qty30,
       (i.min_threshold - i.quantity) + ISNULL(s.qty,0) AS suggest
FROM inventory i JOIN product p ON p.product_id=i.product_id
LEFT JOIN (SELECT oi.product_id, SUM(oi.quantity) qty FROM orders o JOIN order_item oi ON oi.order_id=o.order_id
           WHERE o.order_status='已支付' AND CAST(o.order_time AS date) BETWEEN DATEADD(day,-29,'2026-09-15') AND '2026-09-15'
           GROUP BY oi.product_id) s ON s.product_id=i.product_id
WHERE i.quantity <= i.min_threshold ORDER BY qty30 DESC;

PRINT '== views def ==';
SELECT OBJECT_NAME(object_id) nm, definition FROM sys.sql_modules WHERE OBJECT_NAME(object_id) IN ('v_category_sales','v_daily_sales','v_member_sales');