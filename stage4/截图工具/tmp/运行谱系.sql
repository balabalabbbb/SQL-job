/* 截图用：打印 prediction_run 的完整谱系（谁成功、谁失败、各自的数据版本） */
SET NOCOUNT ON;
SELECT run_id,
       CONVERT(varchar(19), run_at, 120)              AS [运行时间],
       predict_date                                   AS [预测日],
       CONVERT(varchar(10), train_start, 23) + ' ~ ' + CONVERT(varchar(10), train_end, 23) AS [训练区间],
       train_rows                                     AS [训练行],
       status                                         AS [状态],
       LEFT(data_version, 34)                         AS [数据版本]
FROM retail_ml.dbo.prediction_run
ORDER BY run_id;
GO