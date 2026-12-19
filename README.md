# 小卖部管理系统 - 数据库课程项目

中山大学数据库课程项目，以校园小卖部为真实经营场景，设计并实现完整的关系型数据库管理系统。项目已完成第一阶段（数据库原型）、第二阶段（规范化与Web应用）、第三阶段（存储过程/函数、触发器/窗口函数、递归查询与业务事务、并发控制）、第四阶段（自然语言转 SQL、销量数据集、线性回归预测、预测驱动补货闭环），当前版本 **v3.0**（学期完整项目，见 [stage4/提交物/](stage4/提交物/)）。

包内另附 **[周次索引.md](周次索引.md)**：第 1—17 周逐周列出「主题 / 代码路径 / 结果与文档 / 验证命令与判定标准」，并给出从零复现的最短命令序列与 6 条已知坑。

代码评审的汇总入口是 **[IMPLEMENTATION_REVIEW.md](IMPLEMENTATION_REVIEW.md)**（2026-12-19）：9 条评审问题逐条给出「原问题 / 复核结论 / 改法 / 实测证据」，并列出明确不做的三项（动态预测日、长期挂计划任务、会员待支付流程）。

## 项目概览

| 项目 | 内容 |
|---|---|
| 场景 | 校园小卖部 |
| 核心对象 | 商品类别、商品、库存、订单、订单明细、会员、员工（7张表，v1.0） |
| 数据库 | SQL Server 2019+ |
| Web框架 | Spring Boot 3.2.5 + JDK 17 + Spring Data JPA + Thymeleaf |
| 小组 | 胡海博（组长）、胡懿桓、林一 |
| 仓库 | https://github.com/balabalabbbb/SQL-job |

## 阶段导航

| 阶段 | 周次 | 主题 | 状态 | 详细说明 |
|---|---|---|---|---|
| **第一阶段** | 第1-4周 | 可运行的数据库原型 v0.1 | ✅ 已完成 | [stage1/README.md](stage1/README.md) |
| **第二阶段** | 第5-6周 | ER图设计与规范化迁移 v1.0 | ✅ 已完成 | [stage2/week5](stage2/week5/)、[stage2/week6](stage2/week6/) |
| **第二阶段** | 第7-9周 | Spring Boot Web应用（四层架构） | ✅ 已完成 | [stage2/week7-9](stage2/week7-9/) |
| **第三阶段** | 第10周 | 存储过程与函数 | ✅ 已完成 | [stage3/week10](stage3/week10/) |
| **第三阶段** | 第11周 | 触发器与窗口函数 | ✅ 已完成 | [stage3/week11](stage3/week11/) |
| **第三阶段** | 第12周 | 递归查询与业务事务 | ✅ 已完成 | [stage3/week12](stage3/week12/) |
| **第三阶段** | 第13周 | 并发控制（锁/隔离/死锁） | ✅ 已完成 | [stage3/week13](stage3/week13/) |
| **第四阶段** | 第14周 | 自然语言转换为 SQL | ✅ 已完成 | [stage4/week14](stage4/week14/) |
| **第四阶段** | 第15周 | 销量数据集构造 | ✅ 已完成 | [stage4/week15](stage4/week15/) |
| **第四阶段** | 第16周 | 线性回归销量预测与写回 | ✅ 已完成 | [stage4/week16](stage4/week16/) |
| **第四阶段** | 第17周 | 预测驱动的补货闭环 | ✅ 已完成 | [stage4/week17](stage4/week17/) |
| **学期交付** | 第1-17周 | 完整实验项目（17 周代码、结果、文档汇总；第四阶段提交物见 `stage4/提交物/`） | ✅ 已完成 | **[周次索引.md](周次索引.md)**（逐周代码/结果/验证）、[stage4/提交物](stage4/提交物/) |

## 第一阶段快速入口（v0.1）

- **SQL脚本**：[stage1/sql/](stage1/sql/) — 9个脚本按执行顺序编号
- **执行结果**：[stage1/result/](stage1/result/) — 本地实际执行输出 + 操作截图
- **阶段报告**：[stage1/提交物/阶段报告.docx](stage1/提交物/阶段报告.docx)
- **AI使用记录**：[stage1/提交物/ai_log.md](stage1/提交物/ai_log.md)
- **小组分工**：[stage1/提交物/组内分工.md](stage1/提交物/组内分工.md)

### v0.1 一键复现

```bash
# 使用 sqlcmd 执行（SQL Server 身份验证，替换为你的服务器和账号）
sqlcmd -S localhost -U sa -P your_password -i stage1/sql/01_create_database.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/02_create_tables.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/03_insert_sample_data.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/04_crud_operations.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/05_index_optimization.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/06_queries.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/07_views.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/08_constraints.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i stage1/sql/09_roles.sql
```

## 第二阶段快速入口

### 第5周：ER图与业务规则
- **ER图**：[stage2/week5/ER图.html](stage2/week5/ER图.html)（浏览器打开查看）
- **业务规则映射**：[stage2/week5/业务规则与映射清单.md](stage2/week5/业务规则与映射清单.md)
- **v0.1问题清单**：[stage2/week5/v0.1问题清单.md](stage2/week5/v0.1问题清单.md)

### 第6周：函数依赖与规范化迁移（v0.1 → v1.0）
- **依赖与范式分析**：[stage2/week6/依赖与范式分析.md](stage2/week6/依赖与范式分析.md)
- **数据字典（v1.0）**：[stage2/week6/数据字典.md](stage2/week6/数据字典.md)
- **迁移脚本**：[stage2/week6/migration.sql](stage2/week6/migration.sql)
- **回归测试**：[stage2/week6/regression.sql](stage2/week6/regression.sql)

### 第7-9周：Spring Boot Web应用
- **项目目录**：[stage2/week7-9/](stage2/week7-9/)
- **操作手册**：[stage2/week7-9/README.md](stage2/week7-9/README.md)
- **集成测试**：[stage2/week7-9/integration_test.ps1](stage2/week7-9/integration_test.ps1)（15项测试）
- **阶段报告**：[stage2/week7-9/阶段报告.md](stage2/week7-9/阶段报告.md)

#### 启动方式

```bash
cd stage2/week7-9
mvn package -DskipTests
java -jar target/retail-store-1.0.0.jar
# 访问 http://localhost:8080
```

#### 测试账号

| 角色 | 账号 | 密码 |
|---|---|---|
| 店长 | manager01 | Manager@123 |
| 店员 | cashier01 | Manager@123 |
| 会员 | 手机号 13800138001 | （手机号直接登录） |

#### 集成测试（`mvn test`）的三步前置

第 7-9 周的 20 个集成用例依赖应用侧的三处数据库改动，**顺序不能省**，否则下单类用例会连锁失败（缺 `dbo.seq_order_no` 时是 7 个）：

```bash
cd stage2/week7-9/sql
sqlcmd -S "localhost\SQLEXPRESS" -E -d retail_store -f 65001 -i 01_orders_cashier_nullable.sql
sqlcmd -S "localhost\SQLEXPRESS" -E -d retail_store -f 65001 -i 02_order_no_sequence.sql
sqlcmd -S "localhost\SQLEXPRESS" -E -d retail_store -f 65001 -i 03_retail_app_grants.sql
cd .. && mvn test
```

连接参数可用 Maven 属性临时覆盖（默认见 `src/main/resources/application.properties`）：

```bash
mvn test -Dspring.datasource.url="jdbc:sqlserver://127.0.0.1,1433;databaseName=retail_store;encrypt=true;trustServerCertificate=true"
```

#### 连接参数口径

仓库脚本里的 `-S` 参数就是唯一的连接口径，默认写 `localhost\SQLEXPRESS`（对应本机默认实例）。若你的实例是**默认实例并监听 1433**（如云主机、SQL Server Linux 容器），把它换成 `127.0.0.1,1433` 即可，例如：

```bash
sqlcmd -S 127.0.0.1,1433 -U sa -P "你的密码" -C -f 65001 -i stage1/sql/01_create_database.sql
```

Windows 上若用集成认证，把 `-U/-P` 换成 `-E`；Linux 上没有 `-E`，必须给 `-U sa -P ... -C`。

> 执行任何命令前，先把 `-S` 后面的 `localhost\SQLEXPRESS` 换成你自己的实例名（默认实例直接写 `localhost`，命名实例写 `localhost\实例名`，远程或容器写 `主机,端口`）。

各周 `result/`、`复现记录.md`、`分析报告.md` 里的 `-S` 是当时真实执行的命令行原文，用于对照输出，不要为了统一而改写它们。

## 目录结构

```
SQL-job/
├── README.md                    # 本文件（项目总览）
├── .gitignore
├── fixes/                       # 历史脚本修复补丁
├── tools/                       # md2docx.py：把阶段报告 Markdown 生成为统一排版的 Word
├── stage1/                      # 第一阶段：v0.1 数据库原型（第1-4周）
│   ├── sql/                     # 统一SQL脚本（01-09）
│   ├── result/                  # 执行结果+截图
│   ├── week1/ ~ week4/          # 各周详细交付物
│   └── 提交物/                  # 阶段报告.docx、组内分工.md、ai_log.md
├── stage2/                      # 第二阶段：规范化与Web应用（第5-9周）
│   ├── 提交物/                  # 阶段报告.docx（含 19 张运行截图）、组内分工.md、ai_log.md、gen_report.py
│   ├── week5/                   # ER图设计与业务规则
│   ├── week6/                   # 函数依赖分析与规范化迁移（v0.1→v1.0）
│   ├── week7-9/                 # Spring Boot Web应用
│   │   ├── pom.xml
│   │   ├── src/main/java/com/retail/store/
│   │   │   ├── controller/      # 页面层（4个Controller）
│   │   │   ├── service/         # 业务层（4个Service，含事务）
│   │   │   ├── repository/      # 数据访问层（6个Repository）
│   │   │   ├── entity/          # 实体类（7个）
│   │   │   ├── exception/       # 异常体系（8类+全局处理器）
│   │   │   ├── dto/             # 数据传输对象
│   │   │   └── config/          # 安全配置
│   │   ├── src/main/resources/
│   │   │   ├── templates/       # Thymeleaf页面（6个）
│   │   │   ├── static/          # CSS样式
│   │   │   └── application.properties
│   │   ├── integration_test.ps1 # 集成测试脚本
│   │   ├── README.md            # 操作手册
│   │   ├── 阶段报告.md
│   │   ├── 小组分工报告.md
│   │   └── AI使用记录.md
│   └── result/                  # 第二阶段成果（ER图、数据字典、Web测试等）
├── stage3/                      # 第三阶段：高级数据库对象、业务事务与并发控制（第10-13周）
│   ├── 提交物/                  # 定版交付：阶段报告.docx（封面/目录/19 图/页码）、组内分工.md、截图索引
│   ├── week10/                  # 存储过程与函数（result/images 网页截图、result/screenshots 终端截图 5 张）
│   ├── week11/                  # 触发器与窗口函数（result/screenshots 4 张）
│   ├── week12/                  # 递归查询与业务事务（result/screenshots 5 张）
│   └── week13/                  # 并发控制（锁等待/隔离级别/死锁与改进，result 证据与 screenshots 5 张）
├── stage4/                      # 第四阶段：数据调用与分析（第14-17周）
│   ├── week14/                  # 自然语言转换为 SQL（模式上下文、两版提示模板、调用脚本、两轮 SQL、分析报告）
│   ├── week15/                  # 销量数据集构造（建库与合成数据、特征数据集、训练/测试集、质量检查、分析报告）
│   ├── week16/                  # 线性回归预测（建表、train_predict.py、21 项检查、结果与图、实验报告）
│   ├── week17/                  # 预测驱动补货闭环（建表、补货过程、四场景演示、证据查询、20 项检查、文档与图）
│   └── 提交物/                  # ★ 第四阶段提交物（README、阶段报告.docx+35 图、组内分工、ai_log、代码汇总、两条流程）
└── 周次索引.md                  # ★ 学期总索引：17 周逐周对照（代码 / 结果 / 文档 / 验证方式 / 已知坑）

## 技术架构（第7-9周 Web应用）

```
页面层 (Controller + Thymeleaf)
    ↓ 调用
业务层 (Service + @Transactional)
    ↓ 调用
数据访问层 (Repository + JPA 参数化查询)
    ↓ 连接
数据库层 (SQL Server + 约束 + 视图 + 受限账户)
```

## 小组成员

| 姓名 | 学号 | 角色 | 贡献 |
|---|---|---|---|
| 胡海博 | 24325098 | 组长 | 50% |
| 胡懿桓 | 24325103 | 组员 | 25% |
| 林一 | 24325168 | 组员 | 25% |

## 阶段三提交物与验收截图

- `stage3/提交物/阶段报告.docx`：阶段总报告定版（v2.0）：封面、目录、五章正文（新增「运行环境与复现步骤」）、19 张真实运行截图与图注、页眉页脚页码（正文页码自 1 起算）。
- `stage3/提交物/组内分工.md`：小组分工与贡献占比。
- `stage3/提交物/README.md`：19 张截图的图号—文件—路径对照表与编号差异说明。
- 截图原图：`stage3/week10|week11|week12|week13/result/screenshots/`（分别为 5、4、5、5 张），均为 2026-11-25 在 Windows Terminal + sqlcmd 对 `retail_store` 的实际执行画面，与各周 `result/` 下的原始输出文本出自同一次运行。
- 各周结果文档已同步更新：`week10/结果记录.md`、`week11/结果记录.md`、`week12/验证记录.md`、`week13/结果记录.md`，均在末尾新增「真实运行截图」一节。
- 定版标签：`v2.0`（第三阶段提交件冻结版本）。

## 第四阶段 · 第 14 周：自然语言转换为 SQL

- 交付目录：[stage4/week14/](stage4/week14/)，含模式上下文、14 个业务问题与核对方法、两版提示模板、调用脚本与运行日志、两轮生成的各 14 条 SQL、执行结果与 7 张结果图。
- 核心数据：首轮 14 条 SQL 全部可执行、结果正确 6 条；改模板后第二轮 14 条全部可执行且全部正确，错误修正 8/8，无回归。
- 首轮错误集中在四类：统计口径（未区分已支付/已退款，5 题）、日期边界（`datetime` 等值比较、缺日历补 0，2 题）、相对日期基准（用了 `GETDATE()`，1 题）、连接方式（`INNER JOIN` 丢掉无销量商品，1 题）。
- 顺带查出一个真实数据问题：`orders.total_amount` 与 `SUM(order_item.subtotal)` 在 4 张订单上对不上，差额合计 10.50，这解释了"明细口径 141.00 与主表口径 151.50"的差异，第 15 周造销量数据集时需统一口径。
- 生成通道说明：本机无外部大模型 API 密钥，两轮均走 `cache`（人工回填）通道，提示词、解析、执行与核对均为真实流程；`run_config.json` 里预留了 `api` 通道，填入密钥即可原样复跑。

## 第四阶段 · 第 15 周：销量数据集构造

- 交付目录：[stage4/week15/](stage4/week15/)，含建库脚本与合成数据生成器、特征数据集 SQL、完整数据集与训练/测试 CSV、数据说明、质量检查脚本与结果、分析报告与 3 张图。
- 核心数据：新库 `retail_ml`（5 张表，`retail_store` 未改动），90 天窗口 2026-09-11 ~ 12-09，1,933 单 / 3,816 条明细 / 900 条库存快照；特征数据集 **900 行 = 10 商品 × 90 天**，无销售日补 0 共 59 行。
- 训练/测试：按日期切分，**760 行（76 天）/ 140 行（14 天）**，测试集全部晚于训练集（不随机打乱），切分标记写在 SQL 里随数据集导出。
- 质量检查：**16 项库内检查 + 23 项 CSV 就绪检查全部 PASS**，含行数、商品×日期唯一、日期连续、`qty` 非空非负、数据集汇总与明细直接汇总对账（5,005 件 / 18,022.50 元）、切分不交叉、库存 `期初−销量+补货=期末`、库存日销量与数据集逐行一致、滚动均值可复算。
- 口径延续第 14 周：只算 `已支付`、销量按明细件数求和、金额用明细 `subtotal`（主表与明细存在 10.50 元差额，此前已查实）。
- 关键写法：用日历做驱动表 `CROSS JOIN` 出完整网格再 `LEFT JOIN` 销量并补 0（从订单出发会漏掉零销量日）；滞后特征在补 0 之后的网格上用窗口函数计算，且注意 `AVG(int)` 会截断小数（须先 `CAST` 为 `decimal`）、不足 7 天历史置 `NULL`。合成参数（种子 2027、周末 1.35、节假日 1.75、促销 2.6）在数据说明中如实标注为设定值，不作为经营结论。

## 第四阶段 · 第 16 周：简单线性回归销量预测与补货写回

- 交付目录：[stage4/week16/](stage4/week16/)，含建表脚本（`prediction_run` / `prediction_result` / 视图 `vw_latest_prediction`）、训练预测脚本、21 项库内检查脚本、出图脚本、结果文件与 3 张图、实验报告与 AI 使用记录。
- 建模：按 10 个商品各自训练 10 维线性回归（星期哑变量以周一为基准 + 周末合并 + 节假日 + 促销 + `qty_lag1` + `qty_ma7`），严格按时间切分——训练 ≤ 2026-11-25（每商品 69 行），测试 2026-11-26 ~ 12-09（14 行），**未随机打乱**。
- 效果：测试集平均 **MAE 1.05 件**，优于"昨日销量"基线（1.77）与"7 日均值"基线（1.30），**8/10 商品同时优于两基线**；低销量商品（订书机、中性笔）R² 不稳定（−0.08 / 0.00），已在报告中如实说明并以 MAE 为主口径。
- 预测与补货：预测 2026-12-10（周四），补货量 = `max(0, ceil(预测) + 安全库存 − 当前库存)`，安全库存沿用第 15 周快照的 `min_threshold`（日均 × 6，下限 10）。因库存 214~239 件远高于需求阈值（最大 86 件），**10 个商品建议量均为 0**；另附 `补货建议_情景演练.csv` 与图 3 验证公式在缺货时确实出正数。
- 写回与追溯：运行记录保存在 `prediction_run`（含 `data_version`、`script_sha`），结果在 `prediction_result`（`CK_suggest_formula` 由数据库校验补货公式）。库内现有 run 1、2 成功（各 10 条）+ run 4 失败留痕（外键冲突回滚，run 3 因 identity 消耗而跳号）。检查 **21 项全 PASS**。
- 环境说明：本机 Python 无 numpy / scikit-learn / pyodbc，回归为纯 Python 实现（正规方程 + 部分主元消元），数据库读写经 `sqlcmd`，写回语句落盘为可复算的 `.sql`。

## 第四阶段 · 第 17 周：预测驱动的补货闭环

- 交付目录：[stage4/week17/](stage4/week17/)，含建表脚本（`restock_batch` / `restock_feedback` / 视图 `vw_valid_prediction_run`、`vw_restock_trace`）、补货存储过程 `usp_restock_from_prediction`、演示脚本、8 节证据查询、20 项检查脚本、出图脚本与 6 份文档。
- 改造点：补货量不再用人工模拟值，改为从 `retail_ml.prediction_result` 读预测销量与安全库存，减去 `retail_store.inventory` 的**实时库存**（`UPDLOCK, HOLDLOCK` 锁读）；补货单新增 `prediction_run_id`，可反查是哪次预测。
- 有效预测：视图要求"运行成功 + 10 条结果齐全 + `train_end < predict_date` + 同日取最新"，实跑选中 run 2（预测日 2026-12-10，训练截止 2026-11-25），库里失败的 run 4 被自动排除。
- 三场景实测：① `@simulate_fail=1` 失败回滚——补货单 0 张、流水 0 条，但批次状态"失败"、错误 53199 与 10 条失败反馈在回滚后独立留痕；② 正常提交——4 个商品入库 **57 件**（P0001 43→57、P0004 60→86、P0005 15→21、P0009 0→11 并缺货→在售）；③ 重复执行——实入 0 件，4 个商品命中幂等保护。
- 对账：反馈实际量 57 = 补货单数量 57 = 库存调整流水 57；库存合计 442 = 基线 385 + 57。检查 **20 项全 PASS**（含失败批次 0 单、追溯视图行数=反馈行数、跨库反查运行成功）。
- 一个需要说明的差异：分析库算出的 `suggest_qty` 十个全为 0，因为它按 12-09 的快照库存（214~239 件）计算；交易库真实库存在 43/35/15/0。本周按实时库存重算，分析库建议值作为参考列 `suggest_qty_pred` 落库并在 `reason` 写明差异。

## 学期完整项目 v3.0（`stage4/提交物/`）

第四阶段结束后按作业要求把整个学期整合成一个完整项目，入口是 [stage4/提交物/README.md](stage4/提交物/README.md)。提交物只收课程要求的那几项（README、代码目录、自然语言查询结果、预测销量代码、阶段报告、组内分工、ai_log）：

| 内容 | 位置 |
| --- | --- |
| README（环境、依赖、输入输出、目录、脚本顺序、两类流程复现） | `stage4/提交物/README.md` |
| 阶段报告（设计思路 / 实验过程 / 实验总结，重点讲 NL2SQL 提示模板两轮分析与回归如何用于补货） | `stage4/提交物/阶段报告.docx` |
| 代码汇总（`procedure.sql` / `function.sql` / `trigger.sql` / `window_query.sql` / `recursive_query.sql` / `order_transaction.sql` / `restock_transaction.sql` / 并发实验脚本 / 第 17 周补货事务 `补货事务_预测驱动/`） | `stage4/提交物/代码/` |
| 自然语言查询结果（模式上下文、问题清单与两版提示、首轮/二轮 SQL、结果与分析、8 张图） | `stage4/提交物/自然语言查询结果/` |
| 预测销量代码（数据集脚本与 CSV、训练/测试说明、`train_predict.py`、预测结果、运行记录、9 张图） | `stage4/提交物/预测销量代码/` |
| 阶段报告插图（35 张，文件名即图号） | `stage4/提交物/阶段报告_图/` |
| 组内分工 / ai_log | `stage4/提交物/组内分工.md`、`ai_log.md` |
| 第 17 周补货闭环（不在提交物内，证据留在周目录） | `stage4/week17/` |

## 在 Linux 云主机上复现（2026-12-19 实测）

非 Windows 环境只需 SQL Server 引擎 + `sqlcmd`，脚本本身不用改。已在 Ubuntu 22.04 + SQL Server 2022（Developer）上从零跑通全链。

```bash
sudo apt-get install -y mssql-server mssql-tools18 unixodbc-dev
sudo -u mssql ACCEPT_EULA=Y MSSQL_SA_PASSWORD='你的密码' MSSQL_PID=Developer /opt/mssql/bin/sqlservr &

S="sqlcmd -S localhost -U sa -P 你的密码 -C"
$S -i stage1/sql/01_create_database.sql      # 建库（已指定 Chinese_PRC_CI_AS）
$S -i stage1/sql/02_create_tables.sql
$S -i stage1/sql/03_insert_sample_data.sql
$S -i fixes/00_prepare.sql                   # retail_app 登录/用户
$S -i stage2/week6/migration.sql
$S -i fixes/week6_view_fix.sql               # migration 里 4 个 ALTER VIEW 需单独批次
$S -i stage4/week15/01_建库与数据生成/01_schema_retail_ml.sql
python3 stage4/week15/01_建库与数据生成/02_gen_synthetic_orders.py --end 2026-12-17 --out /tmp/load_v2.sql
$S -i /tmp/load_v2.sql
$S -i stage4/week15/02_特征数据集/feature_dataset_v2.sql
python3 stage4/week15/02_特征数据集/export_dataset.py
python3 stage4/week16/02_脚本/train_predict.py
python3 stage4/week17/02_脚本/check_restock_loop.py
```

四个只在非 Windows 环境才踩到的点：

1. **建库必须带中文排序规则**：`CREATE DATABASE retail_store COLLATE Chinese_PRC_CI_AS;`。SQL Server on Linux 默认 `SQL_Latin1_General_CP1_CI_AS`，不加这一句商品名整列变成 `?????`。
2. **`-E` 集成认证不可用**：换成 `-U sa -P <密码> -C`（`-C` = 信任自签证书）。
3. **脚本里的 sqlcmd 路径**先找 Windows ODBC 目录、找不到再退回 `PATH`，把 `/opt/mssql-tools18/bin` 加进 `PATH` 即可。
4. **PowerShell 脚本**（第 13 周 `exp*.ps1`、第 17 周 `并发压测.ps1`）已改成跨平台写法：`Join-Path` 载入同目录文件、`-WindowStyle` 只在 Windows 传、临时目录走 `[IO.Path]::GetTempPath()`、Python 查找回退到 `python3`。装 `pwsh` 后可直接在 Linux 执行。

### 2026-12-19 在 Linux 上的实测结果

环境：Ubuntu 22.04 + SQL Server 2022 Developer + `mssql-tools18` + PowerShell 7 + OpenJDK 17 + Maven 3.6.3。

| 环节 | 命令 | 实测结果 |
| --- | --- | --- |
| 第 13 周并发实验 | `pwsh -File stage3/week13/exp1_lock_wait.ps1` 至 `exp5_regression.ps1` | exp1 提交场景 P=13、回滚场景 P=15，与预期一致；exp2 已提交读读不到未提交值；exp3 可重复读被拦；exp4 先复现 1205 死锁，改按 P→Q 顺序后两会话都提交；exp5 双会话同抢 P×6 只成一单（P=4） |
| 第 13 周收尾 | `sqlcmd -i stage3/week13/99_cleanup.sql` | 测试数据清理完成 |
| 第 14 周两轮 SQL 执行 | `python3 stage4/week14/06_结果与分析/run_sql_round.py 1`、`... 2 --overwrite` | 两轮各 14/14 可执行，第二轮 Q03 由 0 行变 6 行 |
| 第 17 周四场景与闭环 | `test_loop.sql` → `check_restock_loop.py` | 库存 385→440，补货 4 商品 55 件，20/20 PASS |
| 第 17 周并发压测 | `pwsh -File "stage4/week17/03_执行/并发压测.ps1"` | 24 项断言全 PASS（A1-A2、B1-B3、C1-C4、D1-D3、R1-R3） |
| Spring Boot 集成测试 | `cd stage2/week7-9; mvn test` | 20/20 通过 |

这一轮又修了 5 处“Windows 上不暴露、Linux 上必现”的问题：

1. 第 13 周脚本用 `"$PSScriptRoot\00_init.sql"` 拼路径，Linux 下反斜杠不是分隔符，初始化文件永远加载失败 → 全部改成 `Join-Path`。
2. `Reset-Baseline` 只调一次并把输出丢掉，重置失败时后续断言直接跑偏 → 改成重试 + 校验 P/Q 回到 10/8，失败即抛错。
3. `exp5` 的“结果落盘”判定只认“已完成并提交 / 消息 5xxxx”，漏了“不足”这行提示 → 补进正则。
4. 第 17 周压测写死 `..\..\week16\...`、`$env:TEMP`、`Start-Process -WindowStyle`（Linux 的 pwsh 不支持该参数）、只找 `python.exe` → 改成跨平台写法。
5. 第 14 周 `run_sql_round.py` 只认中文“行受影响”，英文实例统计不到行数 → 正则兼容 `rows affected`；员工初始密码哈希是占位值，导致 `mvn test` 登录返回 401 → 种子数据换成真正对应 `Manager@123` 的 bcrypt 哈希。
