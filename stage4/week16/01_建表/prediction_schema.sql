/* ============================================================================
   第 16 周：预测运行记录表 + 预测结果表
   库：retail_ml（第 15 周建的库，这里只新增两张表，不动 feature_dataset）
   执行：sqlcmd -S localhost\SQLEXPRESS -E -i 01_建表\prediction_schema.sql -f 65001

   设计说明
   1. prediction_run 一行 = 一次预测任务运行。除了"跑成功没有"，还记下：
      预测目标日、训练数据范围、训练/测试行数、模型与特征清单、安全库存规则、
      数据指纹（data_version）、脚本指纹（script_sha）。任何一行预测都能顺藤摸到
      "用哪份数据、哪个脚本、哪套参数算出来的"。
   2. prediction_result 一行 = 某次运行对某个商品的预测。主键 (run_id, product_id)
      保证同一次运行里一个商品只有一条预测，重跑产生新的 run_id，不覆盖历史。
   3. 失败也要留痕：status='失败' + error_msg。表结构上允许"有运行记录但没有结果行"，
      这正是失败运行的样子，检查脚本会专门验证这一点。
   4. 建议补货量 = max(0, 向上取整的预测销量 + 安全库存 - 当前库存)，三项都落库，
      便于第 17 周直接拿来生成补货单，也便于事后复算。
   5. 预测次日用的是"前一日销量 lag1"和"近 7 日均值 ma7"两个输入特征，它们不在
      feature_dataset 的最后一行里（那一行存的是 12-02~12-08 的 ma7），必须现场另算。
      为了让"12-10 这个预测到底喂了什么数"可查、可复算，把这两个输入值一并落库为
      lag1_used / ma7_used —— 事后不用重跑脚本就能核对预测没有偷看未来数据。
   ========================================================================== */

USE retail_ml;
GO

/* 先删子表再删父表，保证脚本可重复执行 */
IF OBJECT_ID('dbo.vw_latest_prediction', 'V') IS NOT NULL DROP VIEW dbo.vw_latest_prediction;
IF OBJECT_ID('dbo.prediction_result', 'U')      IS NOT NULL DROP TABLE dbo.prediction_result;
IF OBJECT_ID('dbo.prediction_run', 'U')         IS NOT NULL DROP TABLE dbo.prediction_run;
GO

CREATE TABLE dbo.prediction_run (
    run_id        int           IDENTITY(1,1) NOT NULL,
    run_at        datetime2(0)  NOT NULL CONSTRAINT DF_run_at DEFAULT SYSDATETIME(),
    predict_date  date          NOT NULL,              -- 要预测哪一天的销量
    train_start   date          NOT NULL,              -- 训练数据起（含）
    train_end     date          NOT NULL,              -- 训练数据止（含），测试集从次日开始
    train_rows    int           NOT NULL CHECK (train_rows > 0),
    test_rows     int           NOT NULL CHECK (test_rows >= 0),
    model_name    varchar(60)   NOT NULL,              -- 例：per-product OLS（纯 Python 实现）
    feature_list  varchar(400)  NOT NULL,              -- 特征清单，逗号分隔
    safety_rule   varchar(200)  NOT NULL,              -- 安全库存规则（可复算）
    data_version  varchar(120)  NOT NULL,              -- 输入数据指纹：行数/日期范围/内容哈希
    script_sha    varchar(64)   NOT NULL,              -- 生成脚本的 SHA256（追溯"哪版代码"）
    status        varchar(10)   NOT NULL
        CONSTRAINT CK_run_status CHECK (status IN ('成功','失败')),
    error_msg     nvarchar(400) NULL,                  -- 失败原因；成功时为 NULL
    CONSTRAINT PK_prediction_run PRIMARY KEY (run_id)
);
GO

CREATE TABLE dbo.prediction_result (
    run_id        int           NOT NULL,
    product_id    varchar(10)   NOT NULL,
    predict_date  date          NOT NULL,
    lag1_used     decimal(8,2)  NOT NULL CHECK (lag1_used >= 0),   -- 预测时喂进去的前一日销量
    ma7_used      decimal(8,2)  NOT NULL CHECK (ma7_used >= 0),    -- 预测时喂进去的近 7 日均值
    pred_qty_raw  decimal(10,6) NOT NULL,              -- 模型原始输出（可能为负，仅作记录）；保留 6 位小数，取整必须基于该值
    pred_qty      decimal(8,2)  NOT NULL
        CONSTRAINT CK_pred_nonneg CHECK (pred_qty >= 0),   -- 截断到 0 之后的销量预测
    pred_qty_int  int           NOT NULL
        CONSTRAINT CK_pred_int_nonneg CHECK (pred_qty_int >= 0),  -- 向上取整，用于补货计算
    cur_stock     int           NOT NULL CHECK (cur_stock >= 0),
    safety_stock  int           NOT NULL CHECK (safety_stock >= 0),
    suggest_qty   int           NOT NULL
        CONSTRAINT CK_suggest_nonneg CHECK (suggest_qty >= 0),
    test_mae      decimal(8,3)  NULL,                  -- 该商品在测试集上的误差，便于追溯模型质量
    test_rmse     decimal(8,3)  NULL,
    test_r2       decimal(8,4)  NULL,
    CONSTRAINT PK_prediction_result PRIMARY KEY (run_id, product_id),
    CONSTRAINT FK_pred_run FOREIGN KEY (run_id)
        REFERENCES dbo.prediction_run(run_id),
    CONSTRAINT FK_pred_product FOREIGN KEY (product_id)
        REFERENCES dbo.dim_product(product_id),
    /* 建议量为 0 或严格等于"取整预测 + 安全库存 - 当前库存"，杜绝手改数字 */
    CONSTRAINT CK_suggest_formula CHECK (
        suggest_qty = CASE
            WHEN pred_qty_int + safety_stock - cur_stock > 0
            THEN pred_qty_int + safety_stock - cur_stock
            ELSE 0 END)
);
GO

CREATE INDEX IX_pred_result_product ON dbo.prediction_result(product_id, predict_date);
GO

/* 给第 17 周用的便捷视图：每个商品最近一次成功运行的预测 */
CREATE VIEW dbo.vw_latest_prediction AS
SELECT r.run_id, r.run_at, p.product_id, d.product_name, r.predict_date,
       p.lag1_used, p.ma7_used, p.pred_qty, p.pred_qty_int, p.cur_stock, p.safety_stock, p.suggest_qty,
       p.test_mae, r.status
FROM dbo.prediction_result p
JOIN dbo.prediction_run r ON r.run_id = p.run_id
JOIN dbo.dim_product     d ON d.product_id = p.product_id
WHERE r.status = '成功'
  AND r.run_id = (SELECT MAX(run_id) FROM dbo.prediction_run WHERE status = '成功');
GO

SELECT '建表完成' AS 结果,
       (SELECT COUNT(*) FROM sys.tables WHERE name IN ('prediction_run','prediction_result')) AS 表数,
       (SELECT COUNT(*) FROM sys.views WHERE name = 'vw_latest_prediction') AS 视图数;
GO