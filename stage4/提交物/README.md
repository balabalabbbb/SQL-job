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
| 第四阶段 | 15 | 销量数据集 | 合成 98 天业务数据、980 行每日销量特征集（v1 快照 900 行）、按时间切分 |
| 第四阶段 | 16 | 线性回归预测 | 按商品建 10 维特征模型、次日预测、写回库、21 项检查 |
| 第四阶段 | 17 | 预测驱动补货 | 有效预测选择、新补货事务、补货反馈、20 项检查、学期整合 |

三条可验证的硬结论：

1. **自然语言转 SQL 的瓶颈不是语法而是业务口径**：首轮 14 题全部可执行但只有 6 题结果正确（42.9%），把业务规则写进提示后第二轮 14/14 正确。
2. **按时间切分才有意义**：销量数据集 980 行 = 10 商品 × 98 天，训练 840 行、测试 140 行，测试集全部晚于训练集（v1 快照为 900 / 760 / 140）；线性回归测试集平均 MAE 1.17 件/商品/天（v1 快照 1.05），优于"昨日销量"基线（3.77）与"7 日均值"（1.30）两个基线。
3. **补货闭环可以三方对账**：一次运行实际入库 55 件，反馈量、补货单数量、库存调整流水量三者都是 55；失败运行 0 张补货单，但失败原因与 10 条失败反馈仍留痕。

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

> 下表是 Windows 上的原始环境；非 Windows（Linux + SQL Server 2022 + `pwsh`）的复现步骤与实测结果见仓库根目录 `README.md` 的「在 Linux 云主机上复现」一节，脚本已做跨平台处理。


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
    ├── week14/  自然语言转 SQL（01_模式上下文 / 02_问题与提示 / 03_调用脚本 / 04_首轮SQL / 05_第二轮SQL / 06_结果与分析）
    ├── week15/  销量数据集（建库与生成 / 特征数据集 / 数据文件 / 数据说明 / 质量检查）
    ├── week16/  线性回归预测（建表 / 脚本 / 结果 / 文档 / 图）
    ├── week17/  预测驱动补货闭环（建表 / 脚本 / 执行 / 结果 / 文档 / 图）
    └── 提交物/  ★ 本文件所在目录：阶段作业 v3.0（README + 代码汇总 + 两条流程 + 报告 + 分工 + ai_log）
```

`提交物/` 内部（只放课程要求的那几项，其他都在 `stage4/week14`—`week17` 里）。**压缩包 `数据库数据调用与分析_第四阶段.zip` 解开后的顶层就是下面这 8 个条目，没有按周拆的 `week14/`—`week17/` 目录**——第四阶段是一个整体，周只是写作与执行顺序：

```
提交物/
├── README.md                  ← 本文件（v3.0）
├── 阶段报告.docx               阶段报告正式交付件（Word，35 张图）
├── 阶段报告_图/                正文引用的 35 张图，文件名与图号一一对应（图3-1.png … 图7-3.png）
├── 组内分工.md
├── ai_log.md                  AI 使用记录（按诉求逐条，含人工修正）
├── 代码/                      第 10—13 周数据库对象脚本（汇总版）+ 并发实验 + 前置测试 + 第 17 周补货事务
│   ├── 并发实验SQL/            exp1–exp5 对应的 SQL 原句（锁等待 / 脏读与已提交读 / 不可重复读与可重复读 / 死锁 / 双会话购买）
│   ├── 补货事务_预测驱动/       第 17 周：01_建表（01_loop_schema）/ 02_脚本（02_restock_from_prediction、check_restock_loop、daily_job）/ 03_执行（重置、test_loop、并发压测、注册计划任务）/ 03_结果（查询_闭环.sql + 运行记录，见下）
│   └── 前置与测试脚本/        00_schema_change / reset_demo / 00_setup（层级表与补货单）/ test_trigger_window / test_week12
├── 自然语言查询结果/            第 14 周：01_模式上下文 / 02_问题与提示模板 / 03_调用脚本 / 04_首轮SQL / 05_第二轮SQL / 06_结果与分析 / _model_out / 截图
└── 预测销量代码/                第 15—16 周：01_建表 / 02_脚本 / 03_结果（当前 v2 + 快照_v1）/ 04_说明 / 数据集 / 图
```

**两套路径的关系（重要）**：本目录是仓库的切片，命令里的 `stage3/...`、`stage4/...` 都是**仓库根相对路径**；如果你只拿到这个压缩包，用包内副本即可，两者内容逐字节相同：

| 仓库路径 | 包内副本 |
| --- | --- |
| `stage4/week14/01_模式上下文/` | `自然语言查询结果/01_模式上下文/` |
| `stage4/week14/02_问题与提示模板/` | `自然语言查询结果/02_问题与提示模板/` |
| `stage4/week14/03_调用脚本/` | `自然语言查询结果/03_调用脚本/`（含 `nl2sql.py`、`run_sql_round.py`、`rendered_prompts/`） |
| `stage4/week14/04_首轮SQL/`、`05_第二轮SQL/` | 同名目录 |
| `stage4/week14/06_结果与分析/` | `自然语言查询结果/06_结果与分析/` |
| `stage4/week14/_model_out/` | `自然语言查询结果/_model_out/`（28 份模型原始回答） |
| `stage4/week15/*` | `预测销量代码/数据集/` |
| `stage4/week16/01_建表/`、`02_脚本/`、`03_结果/` | `预测销量代码/01_建表/`、`02_脚本/`、`03_结果/` |
| `stage4/week17/01_建表`、`02_脚本`、`03_执行`、`03_结果/查询_闭环.sql` | `代码/补货事务_预测驱动/`（同名子目录） |
| `stage4/week17/03_结果/*.txt`、`03_结果/每日_*/`（补货取证） | `代码/补货事务_预测驱动/03_结果/运行记录/`（8 份记录 + 5 次每日运行的原样输出） |

编号前缀不是摆设：`nl2sql.py` 与 `run_sql_round.py` 都按"上一级目录下的 `04_首轮SQL`"定位文件，所以在包内也能直接跑，不必改路径。

## 四、输入与输出

| 流程 | 输入 | 输出 |
| --- | --- | --- |
| 数据库对象（10—13） | `retail_store` 基础表（商品/订单/明细/库存/员工/会员） | 存储过程、函数、触发器、视图、审计表；事务与并发实验的验证输出 |
| 自然语言转 SQL（14） | 数据库模式上下文 + 14 个自然语言问题 + 提示模板 | 每题的 SQL、执行结果、人工核对记录、两轮对比分析 |
| 销量数据集（15） | 合成订单/明细/商品/库存（`retail_ml` 5 张表） | `feature_dataset.csv`（980 行 22 列）、`train.csv`（840 行）、`test.csv`（140 行）；v1 快照为 900 / 760 / 140 |
| 线性回归（16） | `feature_dataset`（数据库内） | `prediction_run` / `prediction_result` 表、`预测结果.csv`、`测试集评估.txt` |
| 补货闭环（17） | `retail_ml.prediction_result` + `retail_store.inventory` | `restock_batch` / `restock_feedback` 表、补货单、库存调整流水、`补货反馈.csv` |

## 五、脚本执行顺序（从零到闭环）

> 下面的命令都在**本 README 所在目录**执行：仓库里是 `stage4\提交物\`，压缩包里就是包根，路径不用改。先定义这几个变量，后面照抄即可。

```powershell
$sqlcmd = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
$CODE   = "代码"                    # 对象脚本与并发实验；脚本原件在仓库 stage3\week10-13
$NL     = "自然语言查询结果"          # 第 14 周；仓库 stage4\week14
$ML     = "预测销量代码"              # 第 15—16 周；仓库 stage4\week15 + week16
$LOOP   = "代码\补货事务_预测驱动"     # 第 17 周；仓库 stage4\week17
```

**A. 业务库与数据库对象（第 10—13 周）**

```powershell
# A1 建对象（脚本幂等或带 DROP，重复执行安全）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\前置与测试脚本\00_schema_change.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\procedure.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\function.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\trigger.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\window_query.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\前置与测试脚本\00_setup.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\recursive_query.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\order_transaction.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\restock_transaction.sql"

# A2 验证（脚本自带断言与预期输出；出现 FAIL 才是问题）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\test_procedure.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\test_function.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\前置与测试脚本\test_trigger_window.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\前置与测试脚本\test_week12.sql"

# A3 并发实验（内部开两个 sqlcmd 会话；必须先 init、跑完 cleanup 复位库存）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\并发实验SQL\00_init.sql"
powershell -File "$CODE\exp1_lock_wait.ps1"
powershell -File "$CODE\exp2_dirty_read.ps1"
powershell -File "$CODE\exp3_repeatable_read.ps1"
powershell -File "$CODE\exp4_deadlock.ps1"
powershell -File "$CODE\exp5_regression.ps1"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$CODE\并发实验SQL\99_cleanup.sql"
```

**B. 分析线（第 14—17 周，当前数据版本 v2）**

```powershell
# B1 第 14 周：模式上下文 → 两轮 SQL（只读，不改任何数据）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -W -s "|" -i "$NL\01_模式上下文\schema_dump.sql" -o "$NL\01_模式上下文\schema_dump.txt"
python "$NL\03_调用脚本\nl2sql.py" --round 1 --provider cache --template v1
python "$NL\03_调用脚本\run_sql_round.py" 1
python "$NL\03_调用脚本\nl2sql.py" --round 2 --provider cache --template v2
python "$NL\03_调用脚本\run_sql_round.py" 2

# B1b 第 14 周 api 通道自检（本机起一个只监听 127.0.0.1 的 OpenAI 兼容桩服务，跑通真实 HTTP 往返后自动关闭）
powershell -NoProfile -File "$NL\03_调用脚本\test_api_channel.ps1"

# B2 第 15 周：建分析库 → 生成合成业务数据 → 灌数 → 特征集 → 导出 → 质量检查（v2）
& $sqlcmd -S localhost\SQLEXPRESS -E -d master -f 65001 -i "$ML\数据集\01_schema_retail_ml.sql"
python "$ML\数据集\02_gen_synthetic_orders.py"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\01_建表\02_load_data_v2.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\数据集\feature_dataset_v2.sql"
python "$ML\数据集\export_dataset.py"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\数据集\quality_check_v2.sql"

# B3 第 16 周：建预测表 → 训练与写回 → 预测侧自检
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\01_建表\prediction_schema.sql"
python "$ML\02_脚本\train_predict.py"
python "$ML\02_脚本\check_prediction.py"

# B4 第 17 周：补货闭环（重置 → 四场景 → 20 项检查）
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\01_建表\01_loop_schema.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\02_脚本\02_restock_from_prediction.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\03_执行\00_重置演示环境.sql"
& $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\03_执行\test_loop.sql"
python "$LOOP\02_脚本\check_restock_loop.py"
```

两点必须知道：

- **本包默认走 v2**（数据到 2026-12-17、特征集 980 行、预测日 2026-12-18）。想复现第 15 周交付时的 v1 口径（900 行、预测日 2026-12-10），把 B2 的 `02_load_data_v2.sql` 换成仓库 `stage4\week15\01_建库与数据生成\02_load_data.sql`、`feature_dataset_v2.sql` 换成 `feature_dataset.sql`，对应结果在 `预测销量代码\03_结果\快照_v1\`。
- 第 17 周的补货脚本已收进本包 `代码\补货事务_预测驱动\`，所以 B4 可以直接跑；本轮把 B4 的取证文件也一并收进了 `代码\补货事务_预测驱动\03_结果\运行记录\`：`检查结果.txt`（20 项）、`并发压测记录.txt`（20 项：A 锁等待 / B 竞争窗口 3 轮 / C 唯一索引兜底 / D 并发销售）、`每日调度验证.txt`（V0—V5）、`每日调度日志.txt`、`回放_三条流程.txt`、`回放_第14周.txt`、`闭环记录.txt`、`补货反馈.csv`，另有 **5 次每日运行的原样输出**（`每日_20261217_155256` … `每日_20261217_163056`，每次一套 `预测结果.csv`/`写回脚本.sql`/`测试集评估.txt`/`补货建议_情景演练.csv`），用来证明"再跑一次只新增记录、不覆盖旧记录"。报告图 6-6 ~ 6-10、6-14、7-1 ~ 7-3 已收进 `阶段报告_图/`，不开库也能看。
- 第 14 周那条线（B1）的记录录于 2026-12-09，当时 P0009、P0010 的库存都是 0；之后第 15—17 周在同一套库上继续跑，P0009 已被补货到 11 件，所以现在重跑 Q01 会从 2 行变 1 行，其余题目行数不变（2026-12-19 实测），Q14 仍为 0 行。要对齐仓库证据请先恢复第 14 周快照，或直接看 `自然语言查询结果\06_结果与分析\执行结果_round1.txt`。

## 六、两类流程的完整复现

### 6.0 预测线代码结构图

下图是当前 v2 口径（2120 单 / 4205 明细 / 特征集 980 行 / 训练 840 / 预测 2026-12-18）。v1 快照对应 1933 单 / 3816 明细 / 900 行 / 训练 760，仅作对照。

```
stage4/week15/                                     stage4/week16/
┌──────────────────────────────┐                   ┌─────────────────────────────┐
│ 01_建库与数据生成/             │                   │ 01_建表/                     │
│  01_schema_retail_ml.sql     │                   │  prediction_schema.sql      │
│      └→ retail_ml 5 张表      │                   │   prediction_run            │
│  02_gen_synthetic_orders.py  │                   │   prediction_result          │
│      └→ 02_load_data.sql     │                   │        ▲                     │
│           └→ 2120 单 / 4205 明细│                  │        │ 写回（run 级 10 行） │
│ 02_特征数据集/                 │                   │ 02_脚本/                     │
│  feature_dataset.sql         │                   │  train_predict.py ───────────┘
│      └→ feature_dataset 980 行│  ──── 读 ────→    │   ├ 读 feature_dataset       │
│  export_dataset.py           │                   │   ├ 按商品拟合 10 个线性模型  │
│      └→ feature_dataset.csv  │                   │   ├ 预测次日 2026-12-18       │
│         train.csv(840)/      │                   │   ├ 算 pred_qty_int + 建议量  │
│         test.csv(140)        │                   │   └ 出 预测结果.csv          │
│ 05_质量检查/                  │                   │  check_prediction.py         │
│  quality_check.sql → 16 项   │                   │   └→ 21 项 PASS/FAIL         │
└──────────────────────────────┘                   └──────────────┬──────────────┘
                                                                  │ retail_ml
                                                                  ▼
                                            stage4/week17/02_脚本/02_restock_from_prediction.sql
                                              ├ 选 vw_valid_prediction_run（rn_latest=1）
                                              ├ 锁读 retail_store.inventory
                                              ├ 写 restock_batch / restock_order
                                              ├ 改 inventory + inventory_adjustment
                                              └ 写 restock_feedback（成功/失败逐行）
```

一句话读这张图：**左半边解决"数据从哪来、长什么样"，中间解决"模型怎么算、结果写哪张表"，右边解决"谁在什么条件下允许被业务动作消费"**。跨库唯一的接口是 `retail_ml.prediction_result`，`retail_store` 侧只通过视图读它，不直接写分析库。

### 6.1 流程一：一条自然语言问题 → 一条可信 SQL（第 14 周）

完整步骤。第 14 周目录在本包里叫 `自然语言查询结果`，仓库里叫 `stage4\week14`，两者内容一致（脚本按编号目录定位，不依赖父目录名）：

```powershell
$NL     = "自然语言查询结果"          # 仓库里改成 $NL = "stage4\week14"
$sqlcmd = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
```

1. **导出模式上下文**（可复跑，输出与仓库内文件一致）
   ```powershell
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -W -s "|" `
       -i "$NL\01_模式上下文\schema_dump.sql" -o "schema_dump.txt"
   ```
   v1.0 业务库是 7 张表、12 条外键、28 条 CHECK（第 14 周时点；第 17 周新增补货表后为 **13 条外键、33 条 CHECK**，模式上下文文件保留的是第 14 周快照）。整理成 `01_模式上下文/schema_context.md`，另附 `data_profile.txt` 记录行数与取值分布。登录账号、密码列不进提示词。
2. **确认问题清单**：`02_问题与提示模板/questions.md`（与 `questions.json` 一一对应）14 个问题，覆盖统计、排行、分组、时间窗、对账、库存预警等类型。
3. **渲染初版 prompt**（不调模型，只看拼出来的东西对不对）
   ```powershell
   python "$NL\03_调用脚本\nl2sql.py" --round 1 --template v1 --dry-run
   ```
   渲染结果落在 `03_调用脚本/rendered_prompts/`，题目与上下文、输出格式要求都在里面。
4. **取模型回答并落盘 SQL**。两种通道，任选其一：
   ```powershell
   # 通道 a：有 OpenAI 兼容接口
   python "$NL\03_调用脚本\nl2sql.py" --round 1 --template v1 --provider api --model <模型名>
   # 通道 b：本机无 API 凭据（本项目实际使用的方式）——把同一份 prompt 投给任意对话式模型，
   #        回答原样存进 _model_out/round1/qNN.txt，再让脚本按同一逻辑解析
   python "$NL\03_调用脚本\nl2sql.py" --round 1 --template v1 --provider cache
   # 只想校验"重跑能不能复现"，加 --out-dir 写到别处，别覆盖第 14 周证据文件
   python "$NL\03_调用脚本\nl2sql.py" --round 1 --template v1 --provider cache --out-dir "$NL\_replay"
   # 试跑还想不污染正式日志与 prompt 存档：再加 --log-path / --prompt-dir 指到临时目录
   python "$NL\03_调用脚本\nl2sql.py" --round 1 --template v1 --provider cache --out-dir "$env:TEMP\nl2sql_try" --log-path "$env:TEMP\nl2sql_try\run_log.jsonl" --prompt-dir "$env:TEMP\nl2sql_try\prompts"
   ```
   两条通道产出的 prompt 与解析逻辑完全相同，`run_log.jsonl` 记录模板版本、模板指纹、SQL 指纹，可事后核对"这批 SQL 是不是这个模板生成的"。注意：文件头带生成时间戳，重跑后正文不变、时间会变，比对时忽略 `--` 开头的注释行。

   **api 通道已实测，不是"设计上支持"**。本机没有外部大模型凭据，所以用同一份 OpenAI 协议起了一台只监听 `127.0.0.1` 的桩服务（`03_调用脚本/mock_chat_server.py`，把 `_model_out` 里已存的模型回答按 `Q01…Q14` 拼成一条完整回答返回），再让 `nl2sql.py` 真正走 HTTP 取回答：
   ```powershell
   python "$NL\03_调用脚本\mock_chat_server.py" --port 8791        # 终端 1：起桩服务
   $env:NL2SQL_API_KEY = "sk-mock-verify"
   python "$NL\03_调用脚本\nl2sql.py" --round 1 --provider api --template v1 `
       --base-url "http://127.0.0.1:8791/v1" --model mock-replay --out-dir "$env:TEMP\nl2sql_api_check\round1"
   ```
   一键版是 `powershell -NoProfile -File "$NL\03_调用脚本\test_api_channel.ps1"`，**预期 14 项全 PASS**：两轮各落盘 14/14、与 cache 通道的 28 条 SQL 逐字一致、桩服务实收 2 次请求且都带 Bearer 头、请求体含全部 14 个题号；另测三条失败路径——服务不可达（退出码 4、零落盘）、服务返回 500（退出码 4、零落盘）、未设密钥（退出码 2）。控制台原始输出与截屏见 `06_结果与分析/api通道验证记录.txt`、`截图/图9_api通道验证.png`、`截图/图10_api通道验证汇总.png`。

   换成真服务只需两步：`run_config.json` 里把 `api.base_url`、`api.model` 填成本组可用的服务，环境变量 `NL2SQL_API_KEY` 填密钥，然后去掉 `--base-url` 再跑一次；脚本代码一行不用改。
5. **真跑首轮 SQL**（不复用任何缓存结果）
   ```powershell
   python "$NL\03_调用脚本\run_sql_round.py" 1
   ```
   产出 `06_结果与分析/执行结果_round1.txt`。**预期：14 条全部可执行，逐题人工核对后仅 6 条正确（42.9%）**。若该文件已存在，脚本会**自动另存为 `执行结果_round1_重跑.txt`** 而不覆盖证据（加 `--overwrite` 才覆盖）——因为第 17 周补货改了库存，今天重跑的 Q01 行数会从 2 变成 1。
6. **逐题核对并归纳错误**：`06_结果与分析/核对基准.sql` 是独立写的"标准答案"SQL，与模型 SQL 结果逐格比对；8 条错题归为四类——状态口径（把已退款算进销量）、日期边界（`BETWEEN` 与 `>=` 混用）、空值补 0、连接丢行（`INNER JOIN` 掉了无销量商品）。明细见 `06_结果与分析/人工核对记录.md`。
7. **改模板成 v2，第二轮重跑**：四类错误逐条写成显式约束（"已退款不计入""日期用左闭右开""用 LEFT JOIN + ISNULL 补 0"），其余不变。
   ```powershell
   python "$NL\03_调用脚本\nl2sql.py" --round 2 --template v2 --provider cache
   python "$NL\03_调用脚本\run_sql_round.py" 2
   ```
   **预期：14/14 正确，且首轮已对的 6 题没有回归**。两轮对比与 8 条修正前后的 SQL 见 `06_结果与分析/分析报告.md`。
8. **只读复现校验**（不改动任何证据文件）
   ```powershell
   # 该脚本要读仓库的周目录，包里未收；只拿到包时跳过这一步，不影响两条主流程
   ```
   **预期：28 条 SQL 全部可执行，23 条结果与留存证据逐字节一致**；不一致的 5 条全在库存/补货类，原因是第 17 周补货改变了实时库存（P0009 已从 0 补到 11 件），属预期变化，报告里已列明。脚本在仓库 `stage4/week17/02_脚本/replay_week14.py`，只读，输出写 `week17/03_结果/回放_第14周.txt`，不动第 14 周任何文件。

### 6.2 流程二：数据集 → 训练预测 → 补货（第 15—17 周）

路径变量同第五节（`$ML`、`$LOOP`、`$sqlcmd`）。下面每一步的预期值是**当前 v2 数据实测**的，v1 的历史值附在每步后面作对照。

1. **建分析库并生成合成业务数据**
   ```powershell
   & $sqlcmd -S localhost\SQLEXPRESS -E -d master -f 65001 -i "$ML\数据集\01_schema_retail_ml.sql"
   python "$ML\数据集\02_gen_synthetic_orders.py"
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\01_建表\02_load_data_v2.sql"
   ```
   **预期 v2：`dim_product` 10、`dim_calendar` 396、`fact_order` 2120、`fact_order_item` 4205、`fact_inventory_snapshot` 980。** 日期窗口 2026-09-11~12-17 连续 98 天，含国庆、中秋的销量抬升与工作日/周末差异。（v1：1933 / 3816 / 900，窗口到 12-09。）

2. **构造宽表数据集并导出**
   ```powershell
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\数据集\feature_dataset_v2.sql"
   python "$ML\数据集\export_dataset.py"
   ```
   **预期 v2：980 行 × 22 列（10 商品 × 98 天，无销量日已补 0，全期合计 5504 件）；`train.csv` 840 行（09-11~12-03）、`test.csv` 140 行（12-04~12-17）**，按 `split_flag` 切分，不随机打乱。（v1：900 行 / 760 / 140 / 5005 件。）

3. **数据集质量检查**
   ```powershell
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\数据集\quality_check_v2.sql"
   ```
   **预期：16 项断言全部 PASS**（脚本内日期已按 v2 写死 12-17 / 训练截止 12-03；末列出现 FAIL 才是不通过）。检查项含"测试集最早日期晚于训练集最晚日期""lag/ma7 可复算""周末标记与星期几一致"。

4. **建预测表并训练、预测、写回**
   ```powershell
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_ml -f 65001 -i "$ML\01_建表\prediction_schema.sql"
   python "$ML\02_脚本\train_predict.py"
   ```
   **预期：测试集平均 MAE 1.17（基线 lag1 3.12、ma7 2.25），10/10 商品优于双基线；写回 1 条 `prediction_run`（状态成功）+ 10 条 `prediction_result`（`predict_date=2026-12-18`、`train_end=2026-12-03`、`data_version` 带 980 行与文件 sha256）**。只想算不写库加 `--no-write`。注意"训练段 84 天、每商品 77 行参与拟合"与"84 天"不矛盾：lag7、ma7 需要前 7 天热身，热身期不计入拟合样本。

5. **预测侧自检**
   ```powershell
   python "$ML\02_脚本\check_prediction.py"
   ```
   **预期：21 项 PASS**（含"预测值非负""`pred_qty_int` 与 `pred_qty` 的取整关系一致""训练截止日早于预测日""本次运行的数据版本可比对"）。

6. **补货闭环**（脚本在 `$LOOP`，逐条说明见仓库 `stage4/week17/04_文档/README.md`）
   ```powershell
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\01_建表\01_loop_schema.sql"
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\02_脚本\02_restock_from_prediction.sql"
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\03_执行\00_重置演示环境.sql"
   & $sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -f 65001 -i "$LOOP\03_执行\test_loop.sql"
   python "$LOOP\02_脚本\check_restock_loop.py"
   ```
   **预期：场景 0 被拒（53102，零写入）、场景 1 失败（53199，补货单 0 / 流水 0 / 失败反馈 10）、场景 2 成功（4 商品 55 件：P0001 +13、P0004 +24、P0005 +7、P0009 +11）、场景 3 成功但实入 0（命中幂等）；20 项 PASS；对账 55 = 55 = 55，库存 385 + 55 = 440**。另有两件可单独跑：`03_执行\并发压测.ps1`（四段实验：X 持锁 8 秒、Y 等待 5.45 秒；同一 run 两会话真竞争时只新增 1 张补货单、库存只加一次；唯一索引兜底把第二次插入转成"跳过"；20 项 PASS）与 `03_执行\register_daily_job.ps1`（注册计划任务 → 触发 → 三处落库 → 删任务，V0—V5 全 PASS）；报告图 6-14、7-1 ~ 7-3 是这两件的截屏。

7. **口径与取整的约定**（最容易算错的地方）：预测值是小数，补货用 `CEIL` 向上取整后与安全库存相加，再减实时库存、取非负；分析库自带的 `suggest_qty` 只作参考列 `suggest_qty_pred` 落库，不参与计算，差异写进 `reason`。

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

## 八、阶段报告插图（`阶段报告_图/`）

阶段报告正文按「图 3-1 … 图 7-3」编号插了 **35 张**图，全部是跑出来的屏或现场从库算出来的图，不是画出来的。为让报告脱离仓库也能单独看，35 张按图号统一收在 `阶段报告_图/`，文件名与正文图号一一对应：

| 图号 | 张数 | 内容 | 原始来源（仓库内） |
| --- | --- | --- | --- |
| 图 3-1 ~ 3-5 | 5 | 存储过程/函数调用与测试、库存审计触发器、窗口函数 | `stage3/week10`、`week11` 的结果截图 |
| 图 4-1 ~ 4-7 | 7 | 递归 CTE、订单与补货事务提交/回滚、锁等待、死锁 1205、并发购买回归 | `stage3/week12`、`week13` 的结果截图 |
| 图 5-1 ~ 5-6 | 6 | NL2SQL 首轮汇总与 Q05 口径错误、第二轮修正、第二轮 14 问重跑、api 通道实测两屏 | `自然语言查询结果/截图/` |
| 图 6-1 ~ 6-14 | 14 | 数据集 23 项、预测与 21 项检查、运行谱系、53102、四场景、闭环 20 项、追溯链、切分、残差、库存瀑布、并发时序 | `预测销量代码/图/`、`stage4/week15—week17` 的结果截图 |
| 图 7-1 ~ 7-3 | 3 | 并发压测（20 项断言）与结果记录、每日调度 V0—V5 | `stage4/week17/03_结果/截图/` |

图与同名 `.txt` 证据一一对应（`检查结果.txt`、`并发压测记录.txt`、`每日调度验证.txt`、`执行结果_round2.txt` 等）；重跑后数字若有变化以重跑为准，截图不追改。需要重拍时用 `stage4/截图工具/capture_window.ps1`（唯一标题开终端标签跑命令 → 整屏截图 → 关标签）。

## 九、已知局限

- 模型是线性回归 + 手工特征，商品只有 10 个、数据只有 98 天，样本量小；MAE 1.17 件是这一个数据集上的结果，不代表能推广。
- 补货安全库存取"日均 × 6（下限 10 件）"的固定倍数，未考虑提前期与缺货成本。
- 预测结果表在 `retail_ml`、补货在 `retail_store`，跨库无法建外键，完整性靠视图与检查脚本保证。
- 每日调度只验证到"计划任务触发一次并三处落库"，没有连续多天观察；SQL Express 不带 Agent，Agent 作业只给了等价建法。
- 第 14 周正式留存的 SQL 走"人工回填"通道（本机没有外部大模型密钥）。api 通道本身已用本地 OpenAI 兼容桩服务实测 14 项 PASS（请求构造、Bearer 鉴权、HTTP 往返、响应解析、QNN 切分、落盘、日志记账全部走到），**唯一没验证的是"接一家真服务后它生成什么 SQL"**——那取决于换了哪个模型，不在本项目的控制范围内。

## 十、补做与版本说明（本次更新）

原本写在"局限"里的三处，这一轮都已落地为可复跑的实测：

| 原局限 | 处理 | 证据 |
| --- | --- | --- |
| 预测日固定 2026-12-10，不是"今天推明天" | 脚本本来没写死，是数据只到 12-09；把数据窗口延到 12-17（**v2：98 天 / 980 行**），预测日自动变 **12-18** | `预测销量代码/数据集/v2/`、`prediction_run.data_version` |
| 补货并发双会话压测没做 | 新增 `stage4/week17/03_执行/并发压测.ps1`：锁等待 **5.45 秒**；同一 run 两会话真竞争只新增 **1 张**补货单、库存只加一次；唯一索引把并发第二次插入转成跳过（2601）；20 项断言全 PASS | `stage4/week17/03_结果/并发压测记录.txt`、报告图 7-1/8-2 |
| 每日自动调度未端到端验证 | 新增 `stage4/week17/02_脚本/daily_job.ps1` + `03_执行/register_daily_job.ps1`：注册计划任务→触发→三处落库→删任务，6 项断言全 PASS | `stage4/week17/03_结果/每日调度日志.txt`、`每日调度验证.txt`、报告图 7-3 |

数据版本口径：**v1 = 900 行（2026-09-11~12-09）**，是第 15 周交付快照，`数据集/` 下三个 CSV 保持原样；**v2 = 980 行（2026-09-11~12-17）**，是当前库内版本，CSV 在 `数据集/v2/`。两次版本各自对应不同的 `prediction_run`，靠 `data_version` 区分，新旧结果并存不覆盖。

检查项数：第 15 周 **16 项 SQL 质量检查 + 23 项数据集就绪检查**、第 16 周 **21 项**、第 17 周 **20 项**，另有并发压测 **20 项**、每日调度 **6 项**，全部 PASS。截图与这些数字一一对应，见 `阶段报告_图/`。
## 十一、全链复现后又修的四件事（本轮）

按"建库 → 数据集 → 预测 → 重置 → 补货四场景 → 并发压测 → 每日调度 → 两项检查"从头跑一遍，暴露并修掉四个问题：

| # | 问题 | 修法 | 复验 |
| --- | --- | --- | --- |
| 1 | `test_loop.sql` 的补货日写死 `2026-12-10`，数据升到 v2 后它悄悄指向 v1 的 run 2，"最新有效预测"这条要求被绕过 | 改为取 `vw_valid_prediction_run` 的最新有效预测日；补货过程加过期保护（早于最新有效预测日直接报 53102）；`test_loop.sql` 增加场景 0 验证 | 四场景跑通，补货量 55 件，批次指向最新 run |
| 2 | `02_load_data_v2.sql` 是手工补丁产物，生成器重生成后哈希对不上 | 生成器加 `--keep-product` | 重生成逐字节一致；重灌库后特征 CSV 三件套哈希全同，`data_version` 的 sha256 不变 |
| 3 | `check_dataset_ready.py` 写死 v1 的 900/760/140/5005，v2 校验不了 | 加 `--data-dir` / `--profile` | v1、v2 各 23/23 PASS |
| 4 | `register_daily_job.ps1` 把 State=Ready 当完成信号，出现"任务返回 0 但三处都没变"的假失败；调度器偶尔把任务挂 Queued | 改为等库内 `prediction_run` 真增长；Queued 时明确告警并降级验证；V1/V3 加上"确有新运行""批次指向本次 run" | V0–V5 全 PASS |

因此四场景演示那条链的合计从 **57 件 / 库存 442** 变成 **55 件 / 库存 440**（并发压测那条链是 150 件、385 + 150 − 95 = 440，两条链各自对账）（P0001 +13、P0004 +24、P0005 +7、P0009 +11），三方对账仍是 55 = 55 = 55。
## 十二、截图与证据

结果目录和阶段报告里的图都是**跑出来的屏**，不是画出来的：

- `阶段报告_图/` 35 张，文件名即图号（图3-1 … 图7-3）：对象与事务（图 3-x、4-x）、NL2SQL 两轮与 api 通道实测（5-x，共 6 张）、数据集/预测/闭环（6-x）、补做三项（8-x）。
- 第 14 周的 8 张图（图 1—图 8 是"真实输出渲染成终端样式"，图脚已注明非屏幕截图）另存一份在 `自然语言查询结果/截图/`；本轮 api 通道验证追加的 `图9`、`图10` 是真实屏摄，该目录共 10 张。
- 图与同名 `.txt` 证据一一对应（`检查结果.txt`、`并发压测记录.txt`、`每日调度验证.txt`、`执行结果_round2.txt` 等）；重跑后数字若有变化以重跑为准，截图不追改。

重拍方式（需要复现某张图时）：`stage4/截图工具/capture_window.ps1` 用唯一标题开一个终端标签跑命令、等结束、整屏截图、关标签；`-ScrollTop` 截输出开头，`-ScrollEnd` 截末行（汇总结论常在最底下），`-ZoomOut 5` 左右可让长行不被右缘裁掉。脚本与路径都按自身位置推导，换机器只需把 python 放到 PATH 或装到常见目录。第 14 周那张要特别注意脚本路径是 `stage4/week14/06_结果与分析/run_sql_round.py`（不是 `03_调用脚本/`），路径写错会截到一张 `No such file` 的废图。

第 14 周另有 2 张本轮新增的截屏：`自然语言查询结果/截图/图9_api通道验证.png`（情形 1—3 的实时控制台）与 `图10_api通道验证汇总.png`（整段输出一屏放下，末尾是"合计：PASS 14 项，FAIL 0 项"）。

## 十三、本轮补齐的两件事

上一版 README 的"已知局限"里挂了两条尾巴，这一轮都落成可查的东西，不再是口头承诺。

| 原尾巴 | 原来什么样 | 现在 |
| --- | --- | --- |
| 第 17 周补货的取证文件只在仓库、没进包 | 包里能跑出结果，但没有预置存档，验收人翻不到"20 项 PASS""5.45 秒锁等待""V0—V5"的原始记录 | 8 份记录 + 5 次每日运行的原样输出收进 `代码/补货事务_预测驱动/03_结果/运行记录/`（57 KB） |
| api 通道从没真跑过 | `nl2sql.py` 写了 `--provider api`，但只有 cache 通道有运行痕迹，等于"设计上支持" | 新增 `mock_chat_server.py`（本地 OpenAI 兼容桩）+ `test_api_channel.ps1`（4 种情形、14 项断言），**实跑 14 项全 PASS**，附 2 张终端截屏与 1 份控制台记录 |

顺带修掉的六个脚本缺陷（都是这轮实测才暴露的）：

- `--out-dir` 指到脚本根目录之外时，`relative_to(BASE)` 抛 `ValueError` 导致日志写一半就崩——改成异常兜底后按绝对路径记。
- 传了 `--model` 仍报"api.model 为空"——参数覆盖顺序错了，改为先覆盖再校验。
- HTTP 500 / 连不上原本直接抛栈——现在统一转成一行中文原因 + 退出码 4，且失败不落盘任何 SQL（证据目录保持干净）。
- `test_api_channel.ps1` 把 python 路径写成了本机绝对路径，换台机器直接崩——改成 `-Python` 默认空、按 PATH → 常见安装目录 → 沙箱运行时依次探测，找不到则明确提示并退出码 9。
- 试跑会往正式 `run_log.jsonl` 和 `rendered_prompts/` 里追加记录（一次 28 行），验收后再看就分不清哪些是正式留存——`nl2sql.py` 新增 `--log-path`、`--prompt-dir`，自检脚本把两者都指到 `%TEMP%`，实测跑完 `run_log.jsonl` 仍是 28 行、prompt 哈希不变。
- 报告图号原本从 图6-14 直接跳到 图8-x（早期章节合并留下的），现统一为连续的 图3-1…图7-3，共 35 张，正文 35 处引用与文件名一一对应。

## 附：交付后代码评审的修复（2026-12-19，只动实现、不动口径）

评审提出 9 条问题，逐条复核后**全部成立**并已修复实测。完整的问题—证据—改法见仓库根目录的 `IMPLEMENTATION_REVIEW.md`（评审汇总文档，不随本压缩包提交）；这里只列会影响复现的几点：

1. **补货过程改用筛选唯一索引兜底幂等**：`restock_order(prediction_run_id, product_id)` 加了 `WHERE prediction_run_id IS NOT NULL` 的唯一索引（人工补货单该列为 NULL，不加筛选会挡住第二张人工单）。过程里 `INSERT` 用 `TRY/CATCH` 捕获 2601/2627 转成"跳过：并发冲突"。
2. **带筛选索引的表做 DML 时，会话必须是 `QUOTED_IDENTIFIER ON` + `ANSI_NULLS ON`**（sqlcmd 默认 OFF，否则报 1934）。因此：
   - `02_脚本/02_restock_from_prediction.sql` 在 `CREATE OR ALTER` 之前显式打开了两个选项（模块创建时的 SET 会被固化，这一步必须重跑一次建过程脚本）；
   - 所有直接写 `restock_order` 的脚本（`前置与测试脚本/test_week12.sql`、`并发实验SQL/00_init.sql`、`99_cleanup.sql`、`补货事务_预测驱动/03_执行/00_重置演示环境.sql`）都加了同样两行；
   - 用 `sqlcmd -Q` 手工做 DML 时也要先执行这两条 SET。
3. **并发压测脚本重写**（`补货事务_预测驱动/03_执行/并发压测.ps1`）：A 锁等待、B 真实竞争窗口（新 run + 外部锁 + 两会话 0.8 秒错开，3 轮）、C 唯一索引兜底（第三个会话插单，确定性复现 2601）、D 并发销售。**20 项断言全 PASS**，结束后库存回到快照值 440。原先的"同一 run 先补一次再双跑"会被 `IF EXISTS` 平凡拦下，已废弃。
4. **销售汇总口径**：`fn_sales_summary` 与 `usp_sales_statistics` 改为先按日期与"已支付"过滤、再聚合、再连接商品。修复前 09-15 单日返回 16 件（把 09-10/12/14 也算进来），修复后 5 件，与明细一致；空区间返回 0 件 0 元。`sales_amount` 是折前原价金额，折后实收看 `orders.total_amount`。
