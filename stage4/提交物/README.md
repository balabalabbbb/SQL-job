# 数据库系统实验 · 完整项目（v3.0）

**小组**：2024 级计算机（数据库小组）　**组长**：胡海博（学号 24325098，中山大学东校区 C304 班）
**周期**：第 10—17 周　**数据库**：`retail_store`（业务交易）、`retail_ml`（分析建模）
**版本说明**：v3.0 = 在 v2.0（第 10—13 周业务库与数据库对象）基础上并入第四阶段（第 14—17 周：自然语言转 SQL、销量数据集、线性回归预测、预测驱动补货闭环）后的完整项目。

---

## 一、这个项目做了什么

一句话：**从"一个能跑的小卖部数据库"走到"用数据库里的数据预测明天卖多少、并自动补货、还能查清每一笔账"。**

| 阶段 | 周次 | 主线 | 关键产物 |
| --- | --- | --- | --- |
| 第二阶段 | 10—11 | 数据库对象 | 存储过程、函数、触发器、窗口函数、审计表 |
| 第三阶段 | 12—13 | 事务与并发 | 订单完成事务、补货入库事务、递归 CTE、5 个并发实验 |
| 第四阶段 | 14 | 自然语言转 SQL | 14 个业务问题、两版提示模板、两轮 SQL 与逐题核对 |
| 第四阶段 | 15 | 销量数据集 | 合成近 90 天业务数据、900 行每日销量特征集、按时间切分 |
| 第四阶段 | 16 | 线性回归预测 | 按商品建 10 维特征模型、次日预测、写回库、21 项检查 |
| 第四阶段 | 17 | 预测驱动补货 | 有效预测选择、新补货事务、补货反馈、20 项检查、学期整合 |

三条可验证的硬结论：

1. **自然语言转 SQL 的瓶颈不是语法而是业务口径**：首轮 14 题全部可执行但只有 6 题结果正确（42.9%），把业务规则写进提示后第二轮 14/14 正确。
2. **按时间切分才有意义**：销量数据集 900 行 = 10 商品 × 90 天，训练 760 行、测试 140 行，测试集全部晚于训练集；线性回归测试集平均 MAE 1.05 件/商品/天，优于"昨日销量"（1.77）与"7 日均值"（1.30）两个基线。
3. **补货闭环可以三方对账**：一次运行实际入库 57 件，反馈量、补货单数量、库存调整流水量三者都是 57；失败运行 0 张补货单，但失败原因与 10 条失败反馈仍留痕。

## 二、环境与依赖

| 项 | 要求 |
| --- | --- |
| DBMS | Microsoft SQL Server 2022 Express（16.0.1000.6）或更高 |
| 实例 | `localhost\SQLEXPRESS`，Windows 集成认证 |
| 命令行 | `sqlcmd`（17.x，路径 `C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE`） |
| Python | 3.11+（本项目在 3.13 上验证）；**只用标准库** + `matplotlib`（仅出图用） |
| 不需要 | 不需要 `pyodbc` / `numpy` / `scikit-learn`——所有数据库读写走 `sqlcmd` 子进程，回归用纯 Python 正规方程 |
| 字符集 | Windows 终端需 `chcp 65001` 或 `[Console]::OutputEncoding=[Text.Encoding]::UTF8`；`sqlcmd` 统一带 `-f 65001` |
| 依赖库 | `retail_store`（业务库）、`retail_ml`（分析库），同一实例内可跨库查询 |

两个库为什么分开：`retail_store` 是第 10—14 周实验的固定基线（orders 10 行、order_item 20 行），塞进近 2000 单会让前面几周的实验全部无法复现；合成业务数据与模型表放 `retail_ml`，互不干扰。第 17 周的补货过程跨库读预测结果。

## 三、目录结构

```
SQL-job/
├── README.md                     仓库入口（含各周索引）
├── stage3/
│   ├── week10/  存储过程与函数（procedure.sql / function.sql + 测试 + 结果记录）
│   ├── week11/  触发器与窗口函数（trigger.sql / window_query.sql）
│   ├── week12/  递归 CTE 与业务事务（recursive_query.sql / order_transaction.sql / restock_transaction.sql）
│   ├── week13/  并发与锁实验（exp1—exp5 + conc_lib.ps1 + sql/）
│   └── 提交物/  第三阶段归档（v2.0 时点）
└── stage4/
    ├── week14/  自然语言转 SQL（模式上下文 / 问题与提示 / 首轮与二轮 SQL / 结果与分析）
    ├── week15/  销量数据集（建库与生成 / 特征数据集 / 数据文件 / 数据说明 / 质量检查）
    ├── week16/  线性回归预测（建表 / 脚本 / 结果 / 文档 / 图）
    ├── week17/  预测驱动补货闭环（建表 / 脚本 / 执行 / 结果 / 文档 / 图）
    └── 提交物/  ★ 本文件所在目录：学期完整项目（代码汇总 + 两条流程 + 报告 + 分工 + ai_log + 课程总结）
```

`提交物/` 内部：

```
提交物/
├── README.md                  ← 本文件（v3.0）
├── 阶段报告.md                 设计思路 / 实验过程 / 实验总结（含 NL2SQL 与回归两条重点线）
├── 组内分工.md
├── ai_log.md                  AI 使用记录（按诉求逐条，含人工修正）
├── 个人课程总结_胡海博.md       心得与改进建议
├── 代码/                      第 10—13 周全部数据库对象脚本（汇总版）
│   └── 并发实验SQL/
├── 自然语言查询结果/            第 14 周：模式上下文 / 问题与提示 / 首轮 SQL / 二轮 SQL / 结果与分析 / 截图
├── 预测销量代码/                第 15—16 周：数据集脚本与 CSV / 模型脚本与结果 / 图
├── 补货闭环/                   第 17 周：建表 / 脚本 / 执行 / 结果 / 文档 / 图
└── 展示材料/                   学期展示索引（六段主线 + 图片清单 + 可现场跑的三条验证 + 预判问题）
    ├── 学期展示材料索引.md
    ├── 第16周_展示清单.md
    └── 第17周_展示清单.md
```

## 四、输入与输出

| 流程 | 输入 | 输出 |
| --- | --- | --- |
| 数据库对象（10—13） | `retail_store` 基础表（商品/订单/明细/库存/员工/会员） | 存储过程、函数、触发器、视图、审计表；事务与并发实验的验证输出 |
| 自然语言转 SQL（14） | 数据库模式上下文 + 14 个自然语言问题 + 提示模板 | 每题的 SQL、执行结果、人工核对记录、两轮对比分析 |
| 销量数据集（15） | 合成订单/明细/商品/库存（`retail_ml` 5 张表） | `feature_dataset.csv`（900 行 22 列）、`train.csv`（760 行）、`test.csv`（140 行） |
| 线性回归（16） | `feature_dataset`（数据库内） | `prediction_run` / `prediction_result` 表、`prediction_result.csv`、`测试集评估.txt` |
| 补货闭环（17） | `retail_ml.prediction_result` + `retail_store.inventory` | `restock_batch` / `restock_feedback` 表、补货单、库存调整流水、`补货反馈.csv` |

## 五、脚本执行顺序（从零到闭环）

> 所有命令在仓库根目录执行；`$sqlcmd` 指上表的 `SQLCMD.EXE` 路径。

**A. 业务库与数据库对象（第 10—13 周）**

```powershell
# A1 建对象（按周次顺序，脚本内部幂等或带 DROP）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week10\00_schema_change.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week10\procedure.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week10\function.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week11\trigger.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week11\window_query.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week12\00_setup.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week12\recursive_query.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week12\order_transaction.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week12\restock_transaction.sql"

# A2 验证（各周 test_*.sql 自带断言与预期输出）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week10\test_procedure.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week10\test_function.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week11\test_trigger_window.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week12\test_week12.sql"

# A3 并发实验（需 PowerShell，内部会开两个 sqlcmd 会话）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week13\00_init.sql"
powershell -File "stage3\week13\exp1_lock_wait.ps1"
powershell -File "stage3\week13\exp4_deadlock.ps1"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage3\week13\99_cleanup.sql"
```

**B. 分析线（第 14—17 周）**

```powershell
# B1 第 14 周：模式上下文 → 问题与提示 → 两轮 SQL
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage4\week14\01_模式上下文\schema_dump.sql" -o "stage4\week14\01_模式上下文\schema_dump.txt"
python "stage4\week14\03_调用脚本\nl2sql.py" --round 1     # 渲染 prompt、解析回答、落盘 SQL
python "stage4\week14\06_结果与分析\run_sql_round.py" --round 1   # 真跑首轮 SQL
# 二轮同法：--round 2

# B2 第 15 周：建分析库、生成合成业务数据、构造特征数据集
& $sqlcmd -S localhost\SQLEXPRESS -E -d master -f 65001 -i "stage4\week15\01_建库与数据生成\01_schema_retail_ml.sql"
python "stage4\week15\01_建库与数据生成\02_gen_synthetic_orders.py"     # 生成 02_load_data.sql
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "stage4\week15\01_建库与数据生成\02_load_data.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "stage4\week15\02_特征数据集\feature_dataset.sql"
python "stage4\week15\02_特征数据集\export_dataset.py"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "stage4\week15\05_质量检查\quality_check.sql"

# B3 第 16 周：建预测表、训练与预测、写回、检查
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "stage4\week16\01_建表\prediction_schema.sql"
python "stage4\week16\02_脚本\train_predict.py"
python "stage4\week16\02_脚本\check_prediction.py"

# B4 第 17 周：补货闭环（详见 stage4\week17\04_文档\README.md）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage4\week17\01_建表\01_loop_schema.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage4\week17\02_脚本\02_restock_from_prediction.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage4\week17\03_执行\00_重置演示环境.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "stage4\week17\03_执行\test_loop.sql"
python "stage4\week17\02_脚本\check_restock_loop.py"
```

## 六、两类流程的复现要点

### 流程一：一条自然语言问题 → 一条可信 SQL（第 14 周）

1. **先给模式上下文，再提问**：`模式上下文/schema_context.md` 由 `sys.tables`/`sys.columns`/`sys.check_constraints` 查出，含 28 条 CHECK 的枚举取值与样例值；登录账号与密码字段**不进提示词**。
2. **写初版提示，只给字段名与类型**：14 个问题覆盖统计、排行、分组、时间窗、对账等类型。
3. **真跑并逐题核对**：不信"看起来对"，每题都用独立的基准 SQL 复核（`结果与分析/核对基准.sql`）。
4. **归纳错误类型再改模板**：首轮的 8 个错题归为四类（状态口径、日期边界、空值/补 0、连接丢行），逐条写成约束，形成 v2。
5. **第二轮重生成、再核对**：14/14 正确，且没有"首轮对、改完反而错"的回归。

复现时最容易漏的是第 3 步——只看 SQL 通不通，不看数对不对，就会得出"14 题全对"的错误结论。

### 流程二：一次预测 → 一次可追溯的补货（第 15—17 周）

1. **定口径**：销量只算"已支付"订单的明细 `quantity` 求和（件），不含退款与取消；一商品一天一行，无销量补 0。
2. **按时间切分**：训练 76 天 / 测试 14 天，测试集严格晚于训练集，绝不随机打乱。
3. **按商品建模型**：10 维特征（星期哑变量 4 个、周末 1 个、节假日、lag1、lag2、ma7 等），训练时不用预测日之后的数据。
4. **选有效预测**：`vw_valid_prediction_run` 要求"成功 + 10 条齐全 + 训练截止早于预测日 + 同日取最新"。
5. **补货事务**：锁读实时库存 → `max(0, 预测 + 安全 − 库存)` → 写单 + 改库存 + 记流水，同事务；失败整体回滚但留批次与失败反馈。
6. **对账**：反馈量 = 补货单量 = 流水量；库存合计 = 基线 + 补货量。

## 七、各周文档索引

| 周次 | 主文档 |
| --- | --- |
| 10 | `stage3/week10/README.md`、`阶段报告.md`、`结果记录.md` |
| 11 | `stage3/week11/README.md`、`结果记录.md` |
| 12 | `stage3/week12/README.md`、`验证记录.md` |
| 13 | `stage3/week13/README.md`、`阶段报告.md`、`结果记录.md` |
| 14 | `stage4/week14/README.md`、`06_结果与分析/分析报告.md` |
| 15 | `stage4/week15/README.md`、`06_结果与分析/分析报告.md`、`04_数据说明/数据说明.md` |
| 16 | `stage4/week16/README.md`、`04_文档/实验报告.md`、`自查记录.md` |
| 17 | `stage4/week17/04_文档/README.md`、`实验报告.md`、`自查记录.md` |

## 八、展示材料

课程要求保存的展示材料在 `展示材料/`：

- `学期展示材料索引.md`：六段主线（数据来源 → 库被调用 → 库自己做事 → 并发 → NL2SQL → 预测驱动补货），每段配"打开哪个文件、一句话讲什么"；含 32 张图的清单、三条可现场执行的验证 SQL/脚本、四个必答问题。
- `第16周_展示清单.md`、`第17周_展示清单.md`：当周演示步骤与预期输出。

图片素材本身分布在 `自然语言查询结果/截图/`（7 张）、`预测销量代码/图/`（3 张）、`补货闭环/05_图/`（3 张）与 `stage3/week10~week13/result/screenshots/`（19 张）。

## 九、已知局限

- 模型是线性回归 + 手工特征，商品只有 10 个、历史只有 90 天，样本量小；MAE 1.05 件是这一个数据集上的结果，不代表能推广。
- 补货安全库存取"日均 × 6（下限 10 件）"的固定倍数，未考虑提前期与缺货成本。
- 预测结果表在 `retail_ml`、补货在 `retail_store`，跨库无法建外键，完整性靠视图与检查脚本保证。
- 第 17 周未做补货的并发双会话压测（第 13 周的并发框架可直接复用）。
- 第 14 周的模型调用走"人工回填"通道（本机无外部 API 密钥），提示词与解析流程与 API 通道完全一致。