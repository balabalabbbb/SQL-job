/* ==========================================================================
   第 15 周 · 数据质量检查（quality_check.sql）
   --------------------------------------------------------------------------
   逐项给出"期望值 / 实际值 / 结论"，任何一项 FAIL 都说明数据集不能直接拿去训练。
   执行：
     sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -i quality_check.sql -W -s "|" -f 65001
   ========================================================================== */
USE retail_ml;
GO
SET NOCOUNT ON;

-- v2 口径（当前交付）：窗口延到 2026-12-17，训练截止 2026-12-03
DECLARE @start date = '2026-09-11', @end date = '2026-12-17', @train_end date = '2026-12-03';

SELECT 检查项, 期望值, 实际值,
       CASE WHEN 实际值 = 期望值 THEN 'PASS' ELSE 'FAIL' END AS 结论
FROM (
    /* 1. 行数 = 商品数 × 天数（一商品一天一行） */
    SELECT 1 AS seq, '行数 = 商品数×天数' AS 检查项,
           CAST((SELECT COUNT(*) FROM dbo.dim_product) *
                (SELECT COUNT(*) FROM dbo.dim_calendar WHERE cal_date BETWEEN @start AND @end) AS varchar(30)) AS 期望值,
           CAST((SELECT COUNT(*) FROM dbo.feature_dataset) AS varchar(30)) AS 实际值
    UNION ALL
    /* 2. 商品×日期组合唯一，无重复行 */
    SELECT 2, '商品×日期无重复',
           CAST((SELECT COUNT(*) FROM dbo.feature_dataset) AS varchar(30)),
           CAST((SELECT COUNT(*) FROM (SELECT DISTINCT product_id, cal_date FROM dbo.feature_dataset) t) AS varchar(30))
    UNION ALL
    /* 3. 日期连续：数据集覆盖的天数 = 日历窗口天数（没有整天缺失） */
    SELECT 3, '日期连续（不缺天）',
           CAST((SELECT COUNT(*) FROM dbo.dim_calendar WHERE cal_date BETWEEN @start AND @end) AS varchar(30)),
           CAST((SELECT COUNT(DISTINCT cal_date) FROM dbo.feature_dataset) AS varchar(30))
    UNION ALL
    /* 4. 每个商品都是 90 行（商品维度完整） */
    SELECT 4, '每商品行数一致',
           CAST((SELECT COUNT(*) FROM dbo.feature_dataset) / (SELECT COUNT(*) FROM dbo.dim_product) AS varchar(30)),
           CAST((SELECT MIN(c) FROM (SELECT COUNT(*) c FROM dbo.feature_dataset GROUP BY product_id) t) AS varchar(30))
    UNION ALL
    /* 5. 目标变量无空值、无负数 */
    SELECT 5, 'qty 非空且≥0',
           '0', CAST(COUNT(*) AS varchar(30))
    FROM dbo.feature_dataset WHERE qty IS NULL OR qty < 0
    UNION ALL
    /* 6. 销量与明细直接汇总一致（口径对账） */
    SELECT 6, 'SUM(qty) = 明细销量',
           CAST((SELECT SUM(i.quantity) FROM dbo.fact_order o
                 JOIN dbo.fact_order_item i ON i.order_id = o.order_id
                 WHERE o.order_status = '已支付' AND o.order_date BETWEEN @start AND @end) AS varchar(30)),
           CAST((SELECT SUM(qty) FROM dbo.feature_dataset) AS varchar(30))
    UNION ALL
    /* 7. 金额与明细直接汇总一致 */
    SELECT 7, 'SUM(amount) = 明细金额',
           CAST((SELECT CAST(SUM(i.subtotal) AS decimal(12,2)) FROM dbo.fact_order o
                 JOIN dbo.fact_order_item i ON i.order_id = o.order_id
                 WHERE o.order_status = '已支付' AND o.order_date BETWEEN @start AND @end) AS varchar(30)),
           CAST((SELECT CAST(SUM(amount) AS decimal(12,2)) FROM dbo.feature_dataset) AS varchar(30))
    UNION ALL
    /* 8. 训练集所有日期都早于测试集（按时间切分，不交叉） */
    SELECT 8, '训练集日期全部早于测试集',
           '0', CAST((SELECT COUNT(*) FROM dbo.feature_dataset tr
                      JOIN (SELECT MIN(cal_date) AS test_min FROM dbo.feature_dataset WHERE split_flag = 'test') te
                        ON 1 = 1
                      WHERE tr.split_flag = 'train' AND tr.cal_date >= te.test_min) AS varchar(30))
    UNION ALL
    /* 9. 训练 + 测试 = 全量（没有漏行） */
    SELECT 9, 'train+test 行数 = 总行数',
           CAST((SELECT COUNT(*) FROM dbo.feature_dataset) AS varchar(30)),
           CAST((SELECT COUNT(*) FROM dbo.feature_dataset WHERE split_flag IN ('train','test')) AS varchar(30))
    UNION ALL
    /* 10. 库存快照自身的平衡关系：期初 - 销量 + 补货 = 期末 */
    SELECT 10, '库存快照 期初-销量+补货=期末',
           '0', CAST((SELECT COUNT(*) FROM dbo.fact_inventory_snapshot
                      WHERE begin_qty - sold_qty + restock_qty <> end_qty) AS varchar(30))
    UNION ALL
    /* 11. 库存表里的日销量与数据集一致（两套口径必须同源） */
    SELECT 11, '库存 sold_qty 与数据集 qty 一致',
           '0', CAST((SELECT COUNT(*) FROM dbo.fact_inventory_snapshot s
                      JOIN dbo.feature_dataset f ON f.product_id = s.product_id AND f.cal_date = s.snap_date
                      WHERE s.sold_qty <> f.qty) AS varchar(30))
    UNION ALL
    /* 12. 日历标记：窗口内应有节假日（中秋 3 天 + 国庆 7 天），且有 1 个促销日（双十一） */
    SELECT 12, '窗口内节假日天数',
           '10', CAST((SELECT COUNT(DISTINCT cal_date) FROM dbo.feature_dataset WHERE is_holiday = 1) AS varchar(30))
    UNION ALL
    /* 13. 周末标记与星期几一致（1-5 工作日 / 6-7 周末） */
    SELECT 13, '周末标记与星期几一致',
           '0', CAST((SELECT COUNT(*) FROM dbo.feature_dataset
                      WHERE (day_of_week >= 6 AND is_weekend = 0) OR (day_of_week <= 5 AND is_weekend = 1)) AS varchar(30))
    UNION ALL
    /* 14. 滚动均值可复算：qty_ma7 必须等于前 7 天（不含当天）销量均值，保留 2 位小数，
           不足 7 天历史的行必须为 NULL（防 AVG(int) 截断，也防前 6 天混进"部分窗口均值"） */
    SELECT 14, 'qty_ma7 可复算（严格 7 天窗口）',
           '0', CAST((SELECT COUNT(*) FROM dbo.feature_dataset f
                      CROSS APPLY (SELECT COUNT(*) AS prior_days,
                                          AVG(CAST(q2.qty AS decimal(10,2))) AS prior_avg
                                   FROM dbo.feature_dataset q2
                                   WHERE q2.product_id = f.product_id
                                     AND q2.cal_date BETWEEN DATEADD(day, -7, f.cal_date)
                                                         AND DATEADD(day, -1, f.cal_date)) x
                      WHERE (x.prior_days = 7 AND (f.qty_ma7 IS NULL
                             OR ABS(f.qty_ma7 - CAST(x.prior_avg AS decimal(6,2))) > 0.005))
                         OR (x.prior_days < 7 AND f.qty_ma7 IS NOT NULL)) AS varchar(30))
    UNION ALL
    /* 15. 金额与销量×售价一致（价格在窗口内恒定，等价于 amount 由明细单价推出） */
    SELECT 15, 'amount = qty × 售价',
           '0', CAST((SELECT COUNT(*) FROM dbo.feature_dataset
                      WHERE ABS(amount - qty * sale_price) > 0.005) AS varchar(30))
    UNION ALL
    /* 16. 订单数与销量同步：有销量必须有订单、无销量不能有订单、订单数不超过件数 */
    SELECT 16, 'order_cnt 与 qty 同步',
           '0', CAST((SELECT COUNT(*) FROM dbo.feature_dataset
                      WHERE (qty > 0 AND order_cnt = 0) OR (qty = 0 AND order_cnt > 0) OR order_cnt > qty) AS varchar(30))
) t
ORDER BY seq;

/* 补充分布：给报告用的描述性统计（不是 PASS/FAIL 检查） */
PRINT '== 分商品统计（训练期 / 测试期） ==';
SELECT f.product_id, f.product_name,
       CAST(SUM(CASE WHEN f.split_flag = 'train' THEN f.qty ELSE 0 END) AS decimal(10,0)) AS train_qty,
       FORMAT(AVG(CASE WHEN f.split_flag = 'train' THEN CAST(f.qty AS decimal(10,2)) END), '0.00') AS train_avg,
       CAST(SUM(CASE WHEN f.split_flag = 'test' THEN f.qty ELSE 0 END) AS decimal(10,0)) AS test_qty,
       FORMAT(AVG(CASE WHEN f.split_flag = 'test' THEN CAST(f.qty AS decimal(10,2)) END), '0.00') AS test_avg,
       SUM(CASE WHEN f.qty = 0 THEN 1 ELSE 0 END) AS zero_days
FROM dbo.feature_dataset f
GROUP BY f.product_id, f.product_name
ORDER BY f.product_id;

PRINT '== 按星期均值 / 节假日效应 ==';
SELECT CASE WHEN is_holiday = 1 THEN '节假日'
            WHEN is_promo = 1 THEN '促销日'
            WHEN is_weekend = 1 THEN '周末'
            ELSE '工作日' END AS day_type,
       COUNT(*) AS rows_cnt,
       FORMAT(AVG(CAST(qty AS decimal(8,2))), '0.00') AS avg_qty
FROM dbo.feature_dataset
GROUP BY CASE WHEN is_holiday = 1 THEN '节假日'
              WHEN is_promo = 1 THEN '促销日'
              WHEN is_weekend = 1 THEN '周末'
              ELSE '工作日' END
ORDER BY AVG(CAST(qty AS decimal(8,2))) DESC;
GO