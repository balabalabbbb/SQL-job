# 第一阶段提交物（数据库原型 v0.1）

本目录为第一阶段（第 1—4 周）对外提交的成品，过程材料仍在同级 `week1`—`week4`、`sql/`、`result/` 中。

| 文件 | 说明 |
|---|---|
| `阶段报告.docx` | 第一阶段总报告（Word 正式交付件）：设计思路、ER 与表结构、索引与视图、角色权限、实验过程与总结，含表格数据 |
| `阶段报告.md` | 与 docx 同内容的 Markdown 源；改完后用仓库根目录 `tools/md2docx.py` 重新生成 docx |
| `组内分工.md` | 四位成员的周次分工、交付物与贡献占比 |
| `ai_log.md` | 全阶段 AI 使用记录：每次的建议内容、人工修改与验证结论 |

## 重新生成 docx

```powershell
python tools/md2docx.py --src stage1/提交物/阶段报告.md --out stage1/提交物/阶段报告.docx ^
  --stage "第一" --weeks "第 1—4 周（数据库原型 v0.1）" --subtitle "可运行的关系数据库原型"
```

## 与其他阶段的一致性

四个阶段的目录结构统一为：阶段根 `README.md` + `提交物/`（`阶段报告.docx` + `阶段报告.md` + `组内分工.md` + `ai_log.md`）+ 各周目录。第二阶段的报告由 `提交物/gen_report.py` 脚本生成，故无独立 md 源。
