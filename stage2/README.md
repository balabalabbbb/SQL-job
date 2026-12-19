# 第二阶段：需求规范化与 Web 应用（第 5—9 周）

| 周次 | 主题 | 目录 |
|---|---|---|
| 5 | 业务规则、ER 建模与 v0.1 问题清单 | `week5/` |
| 6 | 函数依赖分析、范式判定与 v0.1→v1.0 迁移 | `week6/` |
| 7—9 | Spring Boot + Thymeleaf 实现小卖部管理系统（订单、库存、会员、员工） | `week7-9/` |
| — | 阶段成果与迁移前后查询对比 | `result/` |

## 提交物

`提交物/` 下是本阶段的正式交付件：

| 文件 | 说明 |
|---|---|
| `阶段报告.docx` | 第二阶段阶段报告（Word）：ER 建模、范式分析、迁移脚本、Web 应用实现与集成测试，含 19 张运行截图 |
| `gen_report.py` | 生成上述 docx 的脚本（python-docx；截图取自 `result/screenshots/`） |
| `组内分工.md` | 分工索引：按周记录在 `week5/组内分工表.md`、`week7-9/小组分工报告.md` |
| `ai_log.md` | AI 记录索引：`week5`、`week6`、`week7-9` 各有一份 `AI使用记录.md` |

## 运行 Web 应用

见 `week7-9/README.md`（Maven + JDK 17 + SQL Server，`mvn spring-boot:run`）。
