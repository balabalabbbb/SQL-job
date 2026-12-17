
SET NOCOUNT ON;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRAN;
    INSERT INTO dbo.prediction_run
        (predict_date, train_start, train_end, train_rows, test_rows, model_name,
         feature_list, safety_rule, data_version, script_sha, status)
    VALUES ('2026-12-18', '2026-09-18',
            '2026-12-03', 77, 14,
            N'per-product OLS (pure python, normal equations + tiny ridge)', N'intercept,d_Tue,d_Wed,d_Thu,d_Fri,is_weekend,is_holiday,is_promo,qty_lag1,qty_ma7', N'安全库存 = 库存快照的 min_threshold（日均强度×6，下限 10）',
            N'feature_dataset rows=980 2026-09-11~2026-12-17 sha256=dfc9b1266b75d369', 'dc4a7deaf30adb7dd9430497758f2b70b90f5a0bee6008ab11e8622391cbe6df', '成功');
    DECLARE @rid int = CAST(SCOPE_IDENTITY() AS int);
    INSERT INTO dbo.prediction_result
        (run_id, product_id, predict_date, lag1_used, ma7_used, pred_qty_raw, pred_qty, pred_qty_int,
         cur_stock, safety_stock, suggest_qty, test_mae, test_rmse, test_r2)
    VALUES
    (@rid, N'P0001', '2026-12-18', 9.00, 11.86, 7.171, 7.17, 8, 212, 48, 0, 2.685, 3.447, 0.6706),
    (@rid, N'P0002', '2026-12-18', 5.00, 7.57, 4.798, 4.80, 5, 224, 30, 0, 1.626, 1.961, 0.6911),
    (@rid, N'P0003', '2026-12-18', 2.00, 2.29, 1.691, 1.69, 2, 235, 10, 0, 0.712, 0.938, 0.5208),
    (@rid, N'P0004', '2026-12-18', 13.00, 16.29, 11.903, 11.90, 12, 208, 72, 0, 1.581, 1.920, 0.9316),
    (@rid, N'P0005', '2026-12-18', 3.00, 3.86, 3.016, 3.02, 4, 232, 18, 0, 0.558, 0.754, 0.8765),
    (@rid, N'P0006', '2026-12-18', 2.00, 2.14, 0.781, 0.78, 1, 235, 10, 0, 0.547, 0.679, 0.6171),
    (@rid, N'P0007', '2026-12-18', 8.00, 9.71, 6.755, 6.76, 7, 219, 42, 0, 1.864, 2.429, 0.8184),
    (@rid, N'P0008', '2026-12-18', 2.00, 2.86, 1.928, 1.93, 2, 234, 12, 0, 0.434, 0.714, 0.7131),
    (@rid, N'P0009', '2026-12-18', 0.00, 0.57, 0.193, 0.19, 1, 239, 10, 0, 0.432, 0.464, 0.1381),
    (@rid, N'P0010', '2026-12-18', 4.00, 5.86, 3.614, 3.61, 4, 227, 24, 0, 1.310, 1.718, 0.6539);
    COMMIT;
    SELECT @rid AS run_id;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK;
    THROW;
END CATCH
