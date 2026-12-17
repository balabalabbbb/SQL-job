
SET NOCOUNT ON;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRAN;
    INSERT INTO dbo.prediction_run
        (predict_date, train_start, train_end, train_rows, test_rows, model_name,
         feature_list, safety_rule, data_version, script_sha, status)
    VALUES ('2026-12-10', '2026-09-18',
            '2026-11-25', 69, 14,
            N'per-product OLS (pure python, normal equations + tiny ridge)', N'intercept,d_Tue,d_Wed,d_Thu,d_Fri,is_weekend,is_holiday,is_promo,qty_lag1,qty_ma7', N'安全库存 = 库存快照的 min_threshold（日均强度×6，下限 10）',
            N'feature_dataset rows=900 2026-09-11~2026-12-09 sha256=1b3b2f972fc24a0a', 'e1ef04a340325d997ef715238fa92efdce7cbfd041e1121852129debb9b40625', '成功');
    DECLARE @rid int = CAST(SCOPE_IDENTITY() AS int);
    INSERT INTO dbo.prediction_result
        (run_id, product_id, predict_date, lag1_used, ma7_used, pred_qty_raw, pred_qty, pred_qty_int,
         cur_stock, safety_stock, suggest_qty, test_mae, test_rmse, test_r2)
    VALUES
    (@rid, N'P0001', '2026-12-10', 9.00, 9.86, 8.508, 8.51, 9, 221, 48, 0, 1.548, 2.171, 0.4578),
    (@rid, N'P0002', '2026-12-10', 6.00, 6.71, 4.872, 4.87, 5, 227, 30, 0, 1.404, 1.778, -0.1737),
    (@rid, N'P0003', '2026-12-10', 2.00, 2.14, 1.768, 1.77, 2, 238, 10, 0, 0.722, 0.859, 0.0035),
    (@rid, N'P0004', '2026-12-10', 14.00, 14.00, 13.036, 13.04, 14, 214, 72, 0, 1.987, 2.405, 0.3544),
    (@rid, N'P0005', '2026-12-10', 3.00, 3.57, 2.933, 2.93, 3, 234, 18, 0, 0.615, 0.905, 0.5508),
    (@rid, N'P0006', '2026-12-10', 1.00, 1.29, 1.345, 1.34, 2, 237, 10, 0, 0.553, 0.638, 0.2330),
    (@rid, N'P0007', '2026-12-10', 8.00, 9.43, 6.950, 6.95, 7, 223, 42, 0, 1.654, 2.117, 0.3902),
    (@rid, N'P0008', '2026-12-10', 2.00, 2.57, 2.136, 2.14, 3, 236, 12, 0, 0.419, 0.566, 0.1384),
    (@rid, N'P0009', '2026-12-10', 0.00, 0.43, 0.256, 0.26, 1, 239, 10, 0, 0.476, 0.498, -0.0784),
    (@rid, N'P0010', '2026-12-10', 4.00, 4.71, 3.964, 3.96, 4, 231, 24, 0, 1.100, 1.239, 0.1043);
    COMMIT;
    SELECT @rid AS run_id;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK;
    THROW;
END CATCH
