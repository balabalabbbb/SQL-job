# 第 14 周：自然语言转换为 SQL

第四阶段（第 14—17 周）的第一步：把业务问题交给大模型翻成 T-SQL，再由人逐条核对、真跑、归纳问题、改提示、重跑对比。

**结论一句话**：首轮 14 题全部可执行但只有 6 题结果正确；把首轮暴露的四类问题写进提示模板后，第二轮 14 题全部可执行且全部正确，没有出现"改完反而错"的回归。

对应本周要求的三件事——**人工核对**（`06_结果与分析/人工核对记录.md`：逐条五关检查清单，表名/字段名、连接条件、筛选范围、聚合与 GROUP BY、方言与安全）、**执行**（`执行结果_round1/2.txt`：退出码、行数、完整输出）、**用业务数据验证**（`核对基准.sql` + 交叉恒等式：141.00 与 151.50 的差正好等于 Q12 的四单差额 10.50）——都可以逐项复核。28 条 SQL 全为只读查询，执行前后基线行数未变，不涉及回滚。

| 轮次 | 模板 | 可执行 | 结果正确 |
| --- | --- | --- | --- |
| 首轮 | prompt_v1（只有字段名和类型） | 14/14 | 6/14 |
| 第二轮 | prompt_v2（口径 + 日期 + 空值 + 输出格式） | 14/14 | 14/14 |

## 目录结构

```
week14/
├── 01_模式上下文/
│   ├── schema_context.md     # 交给模型的模式上下文：表、字段、主外键、业务口径、样例（已脱敏）
│   ├── schema_dump.sql       # 从 sys.* 导出结构与约束的脚本
│   ├── schema_dump.txt       # 上次导出的原始输出
│   ├── data_profile.sql      # 数据画像脚本（取值分布、范围、样例行）
│   └── data_profile.txt      # 上次导出的原始输出
├── 02_问题与提示模板/
│   ├── questions.md          # 14 个问题 + 预期业务含义 + 独立核对方法
│   ├── questions.json        # 同一份问题的机器可读版本（脚本读取）
│   ├── prompt_v1.md          # 初版提示模板（首轮）
│   └── prompt_v2.md          # 优化版提示模板（第二轮，含改动依据）
├── 03_调用脚本/
│   ├── nl2sql.py             # 调用脚本：拼 prompt → 取回答 → 抽 sql → 按题落盘 → 记日志
│   ├── run_config.json       # 运行配置（库、通道、模型、参数）
│   ├── run_log.jsonl         # 逐题运行日志（时间、模板指纹、模型、SQL 指纹）
│   └── rendered_prompts/     # 实际投出去的完整 prompt（每题一份，可复现）
├── 04_首轮SQL/               # round1_q01.sql … round1_q14.sql（原始生成，未人工改写）
├── 05_第二轮SQL/             # round2_q01.sql … round2_q14.sql
├── 06_结果与分析/
│   ├── 分析报告.md           # 正文交付物：检查记录、问题归纳、两轮对比、测试结论
│   ├── 人工核对记录.md       # 逐条五关检查 + 人工修改记录（最小改法）+ 业务验证对照表
│   ├── 执行结果_round1.txt   # 14 条 SQL 的真实执行输出 + 退出码 + 行数
│   ├── 执行结果_round2.txt
│   ├── 核对基准.sql          # 人工写的独立核对基准（不依赖模型 SQL）
│   ├── 核对基准_输出.txt
│   ├── run_sql_round.py      # 批量执行某一轮 14 条 SQL 的脚本
│   ├── render_figs.py        # 重出图 1—图 7（路径按自身位置推导，可搬目录重跑）
│   ├── show14.ps1            # 一键重现 7 屏结果画面（配合终端截图）
│   └── 截图/                 # 图 1—图 7
└── _model_out/               # 模型原始回答（round1/、round2/，供复核与复跑）
```

## 运行方式

```powershell
# 1. 启动实例
net start "MSSQL`$SQLEXPRESS"

# 2. 重新导出模式上下文与数据画像（可选，用于核对上下文是否过期）
sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -i 01_模式上下文\schema_dump.sql  -W -s "|" -f 65001
sqlcmd -S localhost\SQLEXPRESS -E -d retail_store -i 01_模式上下文\data_profile.sql -W -s "|" -f 65001

# 3. 生成 SQL（cache 通道读 _model_out；api 通道见 run_config.json）
python 03_调用脚本\nl2sql.py --round 1 --provider cache --template v1
python 03_调用脚本\nl2sql.py --round 2 --provider cache --template v2

# 4. 批量执行并汇总
python 06_结果与分析\run_sql_round.py 1
python 06_结果与分析\run_sql_round.py 2
```

`nl2sql.py --dry-run` 只渲染 prompt 不调用，可以用来核对模板改动。

## 关于生成通道（需要说明）

本机没有可用的外部大模型 API 密钥，两轮都走 `cache`（人工回填）通道：把脚本渲染好的 prompt 投给对话式大模型，把原始回答按题存进 `_model_out/roundN/qNN.txt`，再由脚本统一抽 SQL、落盘、记账。**提示词、解析逻辑、执行与核对全部是真的**，省掉的只是 HTTP 调用那一层；`run_config.json` 里的 `api` 段填上 `base_url` / `model` 并设置 `NL2SQL_API_KEY`，就能用同一份 prompt 原样复跑。

## 关于截图

本机终端伪控制台当前不可用（Windows Terminal 起子进程报 `0xD0000008`，ConPTY 建不起来），所以**没有屏幕截图**。`截图/` 里 7 张图是脚本捕获的真实 `sqlcmd` 输出按终端样式渲染的，内容逐字一致，图脚也注明了这一点；本机终端可用后跑 `show14.ps1 -Fig 1..7` 即可一键重拍同一批画面。渲染脚本 `06_结果与分析/render_figs.py` 已随包交付，执行 `python 06_结果与分析\render_figs.py` 可重出这 7 张图，重出结果与仓库内文件逐字节一致。

## 数据侧的一个真实发现

`orders.total_amount` 与 `SUM(order_item.subtotal)` 在 4 张订单上对不上（差额 1.50 / 1.00 / 7.00 / 1.00，合计 10.50）。这直接导致"按明细汇总"的类别销售额是 141.00，而"按主表汇总"的收银员业绩是 151.50。第 15—17 周做销量数据集和补货建议时，必须统一用明细口径。

## 分工

本阶段为个人独立完成：数据库上下文与数据画像、问题设计、两版提示模板、调用脚本、两轮生成与核对、分析报告均由本人完成；小组内的代码评审由组长负责，本周无对外依赖。

## 与其他周的关系

- 依赖第 10—13 周的 `retail_store` 结构与数据（订单、明细、库存、会员、员工、类别）；
- 第 15 周在此之上造销量数据集（`feature_dataset.sql`），第 16 周训练线性回归写回 `prediction_run` / `prediction_result`，第 17 周用预测替换人工模拟的补货量，形成闭环。本周的"口径必须声明"结论会直接影响第 15 周的统计口径设计。