# 第 16 周：商品次日销量线性回归预测与补货建议写回

本目录是第四阶段第 16 周的完整交付。数据库沿用第 15 周的 `retail_ml`，新增 `prediction_run`、`prediction_result` 两张表和一个视图 `vw_latest_prediction`，**未改动** `feature_dataset`（900 行 / 10 商品 / 90 天 / 2026-09-11 ~ 2026-12-09）。

## 一句话结论

按商品各训一个 10 维线性回归，测试集（2026-11-26 ~ 12-09，共 14 天）平均 MAE **1.05 件**，优于"昨日销量"基线（1.77）与"7 日均值"基线（1.30），10 个商品中 **8 个同时优于两个基线**。预测 2026-12-10 后按"预测 + 安全库存 − 当前库存"计算补货量，10 个商品因库存（214~239 件）远高于需求阈值（最大 86 件）**建议量均为 0**，公式在缺货情境下的行为另用情景演练表与图 3 验证。

## 目录结构

```
week16/
├─ README.md                     本文件
├─ 01_建表/
│  └─ prediction_schema.sql      建表 + CHECK 约束 + 索引 + 视图（可重复执行）
├─ 02_脚本/
│  ├─ train_predict.py           主脚本：读库→特征→OLS→评估→预测→补货→写回
│  ├─ check_prediction.py        21 项库内检查（只读，输出检查结果.txt）
│  ├─ audit_delivery.py          21 项交付一致性总审（文件×CSV×报告×库交叉核对 + 独立复算；
│  │                             按库内 feature_dataset 行数自动选 v1（900）或 v2（980）结果口径）
│  └─ make_figs.py               生成 9 张图（复用主脚本的读库与建模逻辑）
├─ 03_结果/
│  ├─ 预测结果.csv               10 个商品的预测与补货建议（含预测所用的 lag1/ma7）
│  ├─ 测试集评估.txt             分商品 MAE / RMSE / R² 与两个基线
│  ├─ 补货建议_情景演练.csv       三种假设库存下的建议量（不写库）
│  ├─ 写回脚本.sql               实际执行的 INSERT 语句（可复算写回内容）
│  ├─ 写回脚本_失败演示.sql       失败路径的写回语句
│  ├─ 检查结果.txt               21 项 PASS / 0 FAIL
│  ├─ 运行记录.txt               从库里查出的运行谱系、预测明细、追溯链
│  ├─ 查询_运行记录.sql          生成下表的查询（含输入数据抽样）
│  ├─ 截图/
│  │  ├─ 图1_训练与次日预测.png、图2_预测结果检查_21项.png、图3_运行谱系查询.png
│  ├─ v2/                        第四阶段统一口径（980 行数据集）的同一套结果
│  │  ├─ 预测结果.csv、测试集评估.txt、补货建议_情景演练.csv、写回脚本.sql
├─ 04_文档/
│  ├─ 实验报告.md                设计取舍、结果分析、局限与复现步骤
│  ├─ ai_log.md                  AI 使用记录与人工核对
│  ├─ 分工.md                    个人完成说明
│  ├─ 展示清单.md                验收用一页：输入→测试集→写回→补货计算，各看哪看哪跑什么
│  └─ 自查记录.md                交付前逐项审查：改了什么、哪些留作后续
└─ 05_图/
   ├─ 图1_测试集实际vs预测.png     10 个商品 14 天实际 vs 预测（含 MAE）
   ├─ 图2_分商品MAE对比.png        模型 vs 两个基线
   ├─ 图3_补货建议与库存.png       库存/需求对比 + 补货公式拐点
   ├─ 图4_数据切分.png            训练段/测试段/预测日，lag1 与 ma7 只向前取数
   ├─ 图5_训练与测试MAE.png       训练段（in-sample）vs 测试段（out-of-sample）
   ├─ 图6_逐日残差.png            测试集 14 天逐日残差与按天平均
   ├─ 图7_残差分布.png            140 个测试点残差直方图与平均偏差
   ├─ 图8_日历系数.png            周末/节假日/促销三个哑变量的系数
   └─ 图9_预测实际散点.png         预测 vs 实际散点与 y = x 参考线
```

## 交付对照

| 任务要求 | 对应文件 |
|---|---|
| 读库训练、按时间划分、不随机切分 | `02_脚本\train_predict.py`、`03_结果\测试集评估.txt` 首行 |
| 次日预测 + 补货量 | `03_结果\预测结果.csv`、`补货建议_情景演练.csv` |
| 运行信息写回、结果可追溯 | `01_建表\prediction_schema.sql`、`03_结果\运行记录.txt` |
| 输入/实际值/预测值/写回/补货可检查 | `02_脚本\check_prediction.py`、`03_结果\检查结果.txt` |
| 展示运行结果 | `05_图\图1~图9`、`03_结果\运行记录.txt` |

## 运行环境

- SQL Server 2019 Express，实例 `localhost\SQLEXPRESS`，Windows 身份验证（`-E`），库 `retail_ml`
- Python 3.13（**无 numpy / scikit-learn / pyodbc**，回归为纯 Python 实现，数据库读写走 `sqlcmd`），绘图需要 `matplotlib`
- `sqlcmd` 路径：`C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE`

## 运行命令

```powershell
# 1. 建表（会 DROP 重建两张表，历史运行记录将被清空；仅在从零复现时执行）
sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -i "01_建表\prediction_schema.sql" -f 65001

# 2. 训练 + 预测 + 补货 + 写回（成功返回 0）
python "02_脚本\train_predict.py"

# 3. 库内 21 项检查（只读）
python "02_脚本\check_prediction.py"

# 4. 重新出图
python "02_脚本\make_figs.py"

# 5. 交付一致性总审（21 项；按库内 feature_dataset 行数自动选 v1 / v2 结果口径）
python "02_脚本\audit_delivery.py"

# 6. 查看运行记录与预测结果
sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -i "03_结果\查询_运行记录.sql" -W -s "|" -f 65001
```

只算不写库：`python "02_脚本\train_predict.py" --no-write`
失败路径演示：`python "02_脚本\train_predict.py" --simulate-failure`（写入一条 `status='失败'` 记录，不产生结果行）

## 当前库内状态

| run_id | 状态 | 结果行数 | 备注 |
|---|---|---|---|
| 1 | 成功 | 10 | 首次全链跑通 |
| 2 | 成功 | 10 | 重跑验证可重复，结果与 run 1 一致 |
| — | 不存在 | — | run 3 故意触发外键冲突被回滚，identity 已消耗故跳号 |
| 4 | 失败 | 0 | 失败留痕：`error_msg` 为"消息 547 … FK_pred_product 冲突" |

追溯字段：`data_version = feature_dataset rows=900 2026-09-11~2026-12-09 sha256=1b3b2f972fc24a0a`，`script_sha = e1ef04a340325d997ef715238fa92efdce7cbfd041e1121852129debb9b40625`（与当前仓库中的 `train_predict.py` 用 `Get-FileHash` 核验一致）。

> 上表与 `data_version` 是第 16 周当时的 v1 快照（900 行）。第四阶段统一口径后库内是 v2（980 行，`sha256=dfc9b1266b75d369`），同一套结果的 v2 版本在 `03_结果/v2/`。`audit_delivery.py` 会读库内行数自动选择结果目录：900 行用 `03_结果/`，980 行用 `03_结果/v2/`，两种口径下都应 21 项全 PASS。模型脚本对原始预测值统一按 **6 位小数（HALF_UP）** 量化后再做非负截断与向上取整，CSV 与库都保存 6 位小数，审计脚本用同一套 Decimal 规则复算，避免三位小数截断导致的取整边界误报。

## 注意

- `01_建表\prediction_schema.sql` 会 DROP 两张表。若需要保留"两次成功 + 一次失败"的运行证据，**不要**重跑建表脚本。
- 特征里的 `qty_ma7` 与 `qty_lag1` 必须是"截至前一日"的值。预测 12-10 时不能用数据集最后一行（12-09）里的 `qty_ma7`（那是 12-02~12-08），脚本对此有专门处理并有注释。
- 安全库存直接沿用第 15 周库存快照的 `min_threshold`（日均强度 × 6，下限 10 件），未另立口径，保证两周数据可对齐。