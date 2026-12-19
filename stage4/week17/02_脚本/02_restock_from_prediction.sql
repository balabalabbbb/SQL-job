-- ============================================================
-- 02_restock_from_prediction.sql
-- 第17周 预测驱动的补货入库事务（替换第三阶段的人工模拟值）
-- ============================================================
-- 与第12周 usp_restock_inbound_transaction 的区别
--   旧：补货数量来自人工插入的 restock_order（restock_quantity 手填），事务只负责入库。
--   新：数量由"最新有效预测"算出来——从 retail_ml 读 pred_qty_int / safety_stock，
--       减去交易库当前实时库存，得到本次应补数量；补货单、库存、调整流水、反馈
--       一次提交，并把 prediction_run_id 写进补货单，事后可反查依据。
--
-- 有效预测的判断（与 vw_valid_prediction_run 一致）
--   1) prediction_run.status = '成功'（失败的运行一律不用）
--   2) 该次运行结果齐全（10 个商品各 1 条，缺一条就不用，避免"数据不完整"）
--   3) train_end < predict_date（训练数据不能包含预测日之后的信息）
--   4) predict_date = 本次补货覆盖的销售日 @predict_date（过期预测不用）
--   5) 同一 predict_date 有多次运行，取 run_id 最大（最新）的那次
--
-- 数量口径
--   需求阈值 = pred_qty_int + safety_stock
--   应补数量 = max(0, 需求阈值 − 交易库实时库存)
--   分析库里的 suggest_qty 是基于分析库库存快照（量级 200 件左右）算的，与交易库
--   实时库存（量级几十件）不同，因此只作为参考值存进反馈，实际量按实时库存重算——差异写进 reason。
--
-- 原子性
--   补货单 / 库存 / 调整流水 / 成功反馈 在同一事务里，任一步失败整体回滚。
--   批次行在事务之前插入、失败后由 CATCH 单独更新为"失败"，失败反馈也由 CATCH
--   在回滚之后重新写入（不在事务里），这样"失败"本身也能持久留痕。
--
-- 参数
--   @predict_date  DATE      本次补货覆盖的销售日，如 '2026-12-10'
--   @operator_id   INT = 1   操作人
--   @simulate_fail BIT = 0   1 = 连补两个商品后主动抛错，验证回滚
-- 返回：批次号（SELECT），失败时抛错（调用方用 -b 可拿到非零退出码）
-- ============================================================

USE retail_store;
GO

/* restock_order 上有筛选唯一索引（UX_restock_pred_run_product），
   带筛选索引的表在 DML 时要求 QUOTED_IDENTIFIER / ANSI_NULLS 为 ON。
   过程创建时的 SET 选项会被固化进模块，所以这里必须显式打开，
   否则运行时会报 1934（INSERT 失败，因为 SET 选项不正确）。 */
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
GO

CREATE OR ALTER PROCEDURE dbo.usp_restock_from_prediction
    @predict_date  DATE,
    @operator_id   INT = 1,
    @simulate_fail BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    /* 唯一索引冲突（2601/2627）只终止本条语句，必须保持 XACT_ABORT OFF，
       才能把"另一个会话已补过"转成一条"跳过"反馈继续跑完批次。 */
    SET XACT_ABORT OFF;

    /* ---------- 0. 选"最新有效预测" ---------- */
    DECLARE @run_id INT, @train_end DATE;
    SELECT TOP 1 @run_id = run_id, @train_end = train_end
    FROM dbo.vw_valid_prediction_run
    WHERE predict_date = @predict_date AND rn_latest = 1;

    IF @run_id IS NULL
        THROW 53101, '没有可用于该补货日的有效预测运行（要求：成功 + 10 条齐全 + 训练截止日早于预测日）', 1;

    /* 过期保护：库里已有更新的有效预测日时，拒绝拿旧日期的结果补货。
       否则调用方写死一个历史日期（如把 12-10 留到数据已推到 12-18 之后）也能悄悄跑通。 */
    DECLARE @latest_date DATE =
        (SELECT MAX(predict_date) FROM dbo.vw_valid_prediction_run WHERE rn_latest = 1);
    IF @latest_date IS NOT NULL AND @predict_date < @latest_date
        THROW 53102, N'预测日期已过期：本次传入的补货日早于库内最新有效预测日，请用最新有效预测', 1;

    /* ---------- 1. 批次头（事务外插入，失败时仍能留痕） ---------- */
    DECLARE @batch_id INT, @note NVARCHAR(200);
    SET @note = N'依据预测运行 run_id=' + CAST(@run_id AS VARCHAR(10))
              + N'，训练截止 ' + CONVERT(VARCHAR(10), @train_end, 23);
    INSERT INTO dbo.restock_batch (prediction_run_id, predict_date, operator_id, batch_status, note)
    VALUES (@run_id, @predict_date, @operator_id, '运行中', @note);
    SET @batch_id = CAST(SCOPE_IDENTITY() AS INT);

    /* ---------- 2. 变量 ---------- */
    DECLARE @pid      VARCHAR(10),
            @pred     INT,
            @sugg     INT,
            @safety   INT,
            @before   INT,
            @need     INT,
            @after    INT,
            @pstatus  VARCHAR(10),
            @rid      VARCHAR(20),
            @reason   NVARCHAR(200),
            @dup      INT = 0,
            @done     INT = 0;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE cur CURSOR LOCAL FAST_FORWARD FOR
            SELECT product_id, pred_qty_int, suggest_qty, safety_stock
            FROM retail_ml.dbo.prediction_result
            WHERE run_id = @run_id
            ORDER BY product_id;

        OPEN cur;
        FETCH NEXT FROM cur INTO @pid, @pred, @sugg, @safety;

        WHILE @@FETCH_STATUS = 0
        BEGIN
            SET @rid = NULL; SET @after = NULL; SET @before = NULL; SET @need = NULL;

            IF NOT EXISTS (SELECT 1 FROM dbo.product WHERE product_id = @pid)
            BEGIN
                /* 商品在交易库不存在：记失败，继续处理其它商品 */
                INSERT INTO dbo.restock_feedback
                    (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                     pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                     actual_qty, stock_after, line_status, reason)
                VALUES (@batch_id, NULL, @pid, @run_id, @predict_date,
                        @pred, @sugg, NULL, @safety, 0, NULL, '失败',
                        N'商品在交易库不存在，无法补货');
            END
            ELSE
            BEGIN
                SELECT @pstatus = status FROM dbo.product WHERE product_id = @pid;

                IF @pstatus = '下架'
                BEGIN
                    INSERT INTO dbo.restock_feedback
                        (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                         pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                         actual_qty, stock_after, line_status, reason)
                    VALUES (@batch_id, NULL, @pid, @run_id, @predict_date,
                            @pred, @sugg, NULL, @safety, 0, NULL, '跳过',
                            N'商品已下架，按业务规则不补货');
                END
                ELSE IF EXISTS (SELECT 1 FROM dbo.restock_order
                                WHERE prediction_run_id = @run_id
                                  AND product_id = @pid
                                  AND restock_status = '已入库')
                BEGIN
                    /* 幂等：同一预测运行 + 同一商品只补一次 */
                    INSERT INTO dbo.restock_feedback
                        (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                         pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                         actual_qty, stock_after, line_status, reason)
                    VALUES (@batch_id, NULL, @pid, @run_id, @predict_date,
                            @pred, @sugg, NULL, @safety, 0, NULL, '跳过',
                            N'该预测运行下的该商品已补过货（幂等保护）');
                END
                ELSE
                BEGIN
                    /* 带更新锁读实时库存，防止并发补货重复加库存 */
                    SELECT @before = quantity
                    FROM dbo.inventory WITH (UPDLOCK, HOLDLOCK)
                    WHERE product_id = @pid;

                    IF @before IS NULL
                    BEGIN
                        INSERT INTO dbo.restock_feedback
                            (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                             pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                             actual_qty, stock_after, line_status, reason)
                        VALUES (@batch_id, NULL, @pid, @run_id, @predict_date,
                                @pred, @sugg, NULL, @safety, 0, NULL, '失败',
                                N'库存记录缺失，事务回滚');
                        THROW 53102, '库存记录缺失，事务回滚', 1;
                    END

                    SET @need = @pred + @safety - @before;

                    IF @need <= 0
                    BEGIN
                        SET @reason = N'库存充足：实时库存 ' + CAST(@before AS VARCHAR(10))
                                    + N' ≥ 需求阈值 ' + CAST(@pred AS VARCHAR(10)) + N'+' + CAST(@safety AS VARCHAR(10))
                                    + N'=' + CAST(@pred + @safety AS VARCHAR(10));
                        INSERT INTO dbo.restock_feedback
                            (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                             pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                             actual_qty, stock_after, line_status, reason)
                        VALUES (@batch_id, NULL, @pid, @run_id, @predict_date,
                                @pred, @sugg, @before, @safety, 0, @before, '跳过', @reason);
                    END
                    ELSE
                    BEGIN
                        SET @after = @before + @need;
                        SET @rid = 'R' + RIGHT('0000' + CAST(@batch_id AS VARCHAR(10)), 4) + '-' + @pid;
                        SET @dup = 0;

                        /* a) 补货单（带上依据的预测运行号）
                              唯一索引 UX_restock_pred_run_product 是幂等的最终防线：
                              两个会话可能同时通过上面的 IF EXISTS，后插入者会收到 2601/2627，
                              这里把它转成"跳过"，不打断整个批次（XACT_ABORT 必须为 OFF）。 */
                        BEGIN TRY
                            INSERT INTO dbo.restock_order
                                (restock_id, product_id, restock_quantity, restock_status,
                                 operator_id, create_time, inbound_time, prediction_run_id)
                            VALUES (@rid, @pid, @need, '已入库',
                                    @operator_id, SYSDATETIME(), SYSDATETIME(), @run_id);
                        END TRY
                        BEGIN CATCH
                            IF ERROR_NUMBER() IN (2601, 2627)
                                SET @dup = 1;
                            ELSE
                                THROW;
                        END CATCH

                        IF @dup = 1
                        BEGIN
                            /* 并发冲突：另一会话已入库，本次不重复加库存，只记跳过 */
                            INSERT INTO dbo.restock_feedback
                                (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                                 pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                                 actual_qty, stock_after, line_status, reason)
                            VALUES (@batch_id, NULL, @pid, @run_id, @predict_date,
                                    @pred, @sugg, @before, @safety, 0, @before, '跳过',
                                    N'并发冲突：该预测运行下此商品已由其他会话补货（唯一索引拦截），本次未重复入库');
                        END
                        ELSE
                        BEGIN
                            /* b) 库存 */
                            UPDATE dbo.inventory
                            SET quantity = @after,
                                last_updated = SYSDATETIME(),
                                last_updated_by = @operator_id
                            WHERE product_id = @pid;

                            /* c) 调整流水（与第10周 usp_adjust_inventory 口径一致） */
                            INSERT INTO dbo.inventory_adjustment
                                (product_id, adjust_quantity, quantity_before, quantity_after, reason, operator_id)
                            VALUES (@pid, @need, @before, @after, '补货入库(预测驱动)', @operator_id);

                            /* d) 缺货商品补货后恢复在售 */
                            IF @pstatus = '缺货'
                                UPDATE dbo.product SET status = '在售' WHERE product_id = @pid;

                            /* e) 反馈：写清与分析库建议量的差异 */
                            SET @reason = N'补 ' + CAST(@need AS VARCHAR(10))
                                        + N' = 预测 ' + CAST(@pred AS VARCHAR(10))
                                        + N' + 安全 ' + CAST(@safety AS VARCHAR(10))
                                        + N' − 实时库存 ' + CAST(@before AS VARCHAR(10))
                                        + N'；分析库建议量 ' + CAST(@sugg AS VARCHAR(10))
                                        + N'（基于分析库库存快照，非实时）'
                                        + CASE WHEN @pstatus = '缺货' THEN N'；补货后状态 缺货→在售' ELSE N'' END;
                            INSERT INTO dbo.restock_feedback
                                (batch_id, restock_id, product_id, prediction_run_id, predict_date,
                                 pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
                                 actual_qty, stock_after, line_status, reason)
                            VALUES (@batch_id, @rid, @pid, @run_id, @predict_date,
                                    @pred, @sugg, @before, @safety, @need, @after, '成功', @reason);

                            SET @done = @done + 1;

                            /* f) 测试用：已补 2 个商品后抛错，验证整体回滚 */
                            IF @simulate_fail = 1 AND @done >= 2
                                THROW 53199, '模拟补货中途失败（事务回滚测试）', 1;
                        END
                    END
                END
            END

            FETCH NEXT FROM cur INTO @pid, @pred, @sugg, @safety;
        END

        CLOSE cur;
        DEALLOCATE cur;

        UPDATE dbo.restock_batch
        SET batch_status = '成功', finished_at = SYSDATETIME(),
            note = ISNULL(note, N'') + N'；实际入库 ' + CAST(@done AS VARCHAR(10)) + N' 个商品'
        WHERE batch_id = @batch_id;

        COMMIT TRANSACTION;

        PRINT '批次 ' + CAST(@batch_id AS VARCHAR(10)) + ' 提交成功：依据 run_id=' + CAST(@run_id AS VARCHAR(10))
            + '，实际入库 ' + CAST(@done AS VARCHAR(10)) + ' 个商品';
        SELECT @batch_id AS batch_id, @run_id AS prediction_run_id, @done AS restocked_products, '成功' AS batch_status;
    END TRY
    BEGIN CATCH
        IF CURSOR_STATUS('local', 'cur') >= 0
        BEGIN
            CLOSE cur;
            DEALLOCATE cur;
        END

        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;

        DECLARE @msg NVARCHAR(400) = ERROR_MESSAGE();

        /* 回滚之后、事务之外的独立操作：批次置失败 + 逐商品写失败反馈。
           这两步不在事务里，所以不会被刚才的回滚撤销。 */
        UPDATE dbo.restock_batch
        SET batch_status = '失败', error_msg = LEFT(@msg, 390), finished_at = SYSDATETIME()
        WHERE batch_id = @batch_id;

        INSERT INTO dbo.restock_feedback
            (batch_id, restock_id, product_id, prediction_run_id, predict_date,
             pred_qty_int, suggest_qty_pred, live_stock_before, safety_stock,
             actual_qty, stock_after, line_status, reason)
        SELECT @batch_id, NULL, p.product_id, @run_id, @predict_date,
               p.pred_qty_int, p.suggest_qty, i.quantity, p.safety_stock,
               0, NULL, '失败', N'事务回滚：' + LEFT(@msg, 150)
        FROM retail_ml.dbo.prediction_result p
        LEFT JOIN dbo.inventory i ON i.product_id = p.product_id
        WHERE p.run_id = @run_id;

        PRINT '批次 ' + CAST(@batch_id AS VARCHAR(10)) + ' 已回滚：' + LEFT(@msg, 120);
        PRINT '失败反馈已在回滚之后独立写入（不在事务内）';

        THROW;
    END CATCH
END;
GO

PRINT '02_restock_from_prediction.sql 执行完成：usp_restock_from_prediction 已就绪';
GO