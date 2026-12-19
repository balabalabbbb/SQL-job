# 第一阶段：可运行的数据库原型 v0.1

> 第1-4周 | 完成时间：2026-09-23 | 验证环境：SQL Server 2019+ / Windows（脚本已从MySQL迁移至SQL Server）

## 项目范围

本阶段以校园小卖部为真实经营场景，设计并实现一个完整的关系型数据库管理系统，覆盖商品管理、库存管理、订单处理、会员管理和员工管理五大核心模块。

## 核心对象

| 对象 | 表名 | 说明 |
|---|---|---|
| 商品 | `product` | 小卖部售卖的商品基本信息，包括编号、名称、分类、单价等 |
| 库存 | `inventory` | 商品的库存数量、货架位置、最低库存阈值 |
| 订单 | `orders` | 顾客的交易订单，包括订单编号、下单时间、总金额、支付方式 |
| 订单明细 | `order_item` | 订单中每个商品的明细，包括商品编号、数量、小计金额 |
| 会员 | `member` | 注册会员的信息，包括姓名、手机号、积分余额、会员等级 |
| 员工 | `employee` | 店铺工作人员信息，包括姓名、岗位、登录账号、权限 |

## 业务角色

| 角色 | 说明 | 核心职责 | 数据库角色 |
|---|---|---|---|
| 店长 | 店铺最高管理者 | 商品管理、库存管理、员工管理、销售统计、财务核对 | `store_manager` |
| 店员 | 日常运营执行者 | 收银结账、商品上架、库存盘点、会员注册、顾客服务 | `cashier` |
| 会员 | 注册会员顾客 | 购物消费、查看积分、查看个人消费记录 | `member` |
| 非会员顾客 | 普通散客 | 购物消费，不享受会员权益 | `guest` |

### 角色权限矩阵

| 操作/数据 | 店长 | 店员 | 会员 | 非会员顾客 |
|---|---|---|---|---|
| 查看商品信息 | ✅ | ✅ | ✅ | ✅ |
| 修改商品信息 | ✅ | ❌ | ❌ | ❌ |
| 查看库存 | ✅ | ✅ | ❌ | ❌ |
| 更新库存 | ✅ | ✅ | ❌ | ❌ |
| 创建订单 | ✅ | ✅ | ❌ | ❌（店员代建） |
| 查看订单 | ✅ | ✅ | ✅（仅本人） | ❌ |
| 删除订单 | ✅ | ❌ | ❌ | ❌ |
| 查看会员信息 | ✅ | ✅ | ✅（仅本人） | ❌ |
| 管理员工 | ✅ | ❌ | ❌ | ❌ |
| 查看销售报表 | ✅ | ❌ | ❌ | ❌ |

详细角色职能说明请参考 `week1/角色与职能清单.md`。

## 环境要求

- 数据库管理系统：SQL Server 2019+（支持 CHECK 约束、STRING_AGG 等特性）
- 操作系统：Windows / Linux / macOS
- 身份验证：SQL Server 身份验证（sa 或具有 CREATE DATABASE 权限的账号）

## 整体链路

```
顾客进店 → 浏览商品 → 挑选商品 → 店员结账 → 生成订单 → 扣减库存
     ↓
  会员积分（如为会员）
     ↓
  交接班/销售统计
     ↓
  库存预警 → 补货采购
```

## 目录结构

```
stage1/
├── README.md                    # 本文件（第一阶段说明）
├── 提交物/                       # 阶段交付（四个阶段统一结构）
│   ├── 阶段报告.docx             # 第一阶段总报告（Word，正式交付件）
│   ├── 阶段报告.md               # 同内容 Markdown 源
│   ├── 组内分工.md               # 小组分工与贡献占比
│   └── ai_log.md                 # AI 使用记录（建议/人工修改/验证结论）
├── sql/                         # 统一SQL脚本目录（按执行顺序编号）
│   ├── 01_create_database.sql
│   ├── 02_create_tables.sql
│   ├── 03_insert_sample_data.sql
│   ├── 04_crud_operations.sql
│   ├── 05_index_optimization.sql
│   ├── 06_queries.sql
│   ├── 07_views.sql
│   ├── 08_constraints.sql
│   ├── 09_roles.sql
│   └── README.md
├── result/                      # 执行结果（本地实际输出+截图，注：截图为MySQL环境历史记录）
│   ├── 01-10_*.txt
│   ├── screenshots/             # 10张操作截图
│   └── README.md
├── week1/                       # 第一周：需求分析与业务建模
├── week2/                       # 第二周：关系模式设计
├── week3/                       # 第三周：DDL与数据修改
└── week4/                       # 第四周：连接查询、视图、完整性与授权
```

## 数据库设计概要

### 表结构统计

| 表名 | 字段数 | 主码 | 唯一约束 | 外键数 | CHECK约束数 |
|---|---|---|---|---|---|
| product（商品） | 10 | product_id | 0 | 0 | 7 |
| member（会员） | 9 | member_id | 1 (phone) | 0 | 5 |
| employee（员工） | 9 | employee_id | 1 (login_account) | 0 | 3 |
| inventory（库存） | 7 | inventory_id | 1 (product_id) | 2 | 2 |
| orders（订单） | 8 | order_id | 0 | 2 | 3 |
| order_item（明细） | 6 | item_id | 1 (order_id+product_id) | 2 | 4 |
| **合计** | **49** | **6** | **4** | **6** | **24** |

### 表间关系

- `product` 1:1 `inventory`（一个商品对应一条库存记录）
- `product` 1:N `order_item`（一个商品可出现在多个订单明细中）
- `orders` 1:N `order_item`（一个订单包含多个明细）
- `member` 1:N `orders`（一个会员可有多个订单，非会员订单member_id为空）
- `employee` 1:N `orders`（一个收银员可处理多个订单）
- `employee` 1:N `inventory`（一个员工可更新多条库存记录）

## 复现步骤

### 第一周（需求分析）
本周为需求分析阶段，不涉及代码运行。产出物为业务流程文档、角色职能清单、数据边界清单。

### 第二周（关系模式设计）
本周为设计阶段，不涉及代码运行。产出物为表清单与关系模式设计文档。

### 第三周（DDL与CRUD）
按顺序执行以下SQL脚本：

```bash
# 使用 sqlcmd 执行（替换为你的服务器、用户名和密码）
sqlcmd -S localhost -U sa -P your_password -i week3/01_create_database.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/02_create_tables.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/03_insert_sample_data.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/04_crud_operations.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/05_index_optimization.sql
```

详细说明请参考 `week3/复现说明.md`。

### 第四周（连接查询、视图、完整性与授权）

```bash
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/query.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/view.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/constraint.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/role.sql
```

**注意**：
- `constraint.sql` 中的反例测试以注释形式呈现，手动取消注释可验证报错
- `role.sql` 会创建4个测试用户，密码分别为 Manager@123 / Cashier@123 / Member@123 / Guest@123

## v0.1 完整复现

从空数据库开始，依次执行：

```bash
sqlcmd -S localhost -U sa -P your_password -i week3/01_create_database.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/02_create_tables.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/03_insert_sample_data.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week3/05_index_optimization.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/query.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/view.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/constraint.sql
sqlcmd -S localhost -U sa -P your_password -d retail_store -i week4/role.sql
```

执行完成后，数据库包含：
- 6张表、49个字段、58条样例数据
- 24个CHECK约束、6个外键、4个唯一约束
- 7个统计视图
- 4个数据库角色（店长/店员/会员/顾客）
- 14个辅助索引

## 样例数据统计

| 表名 | 记录数 |
|---|---|
| product（商品） | 10 |
| member（会员） | 5 |
| employee（员工） | 3 |
| inventory（库存） | 10 |
| orders（订单） | 10 |
| order_item（订单明细） | 20 |
| **合计** | **58** |

## 小组成员

| 姓名 | 学号 | 角色 |
|---|---|---|
| 胡海博 | 24325098 | 组长 |
| 胡懿桓 | 24325103 | 组员 |
| 林一 | 24325168 | 组员 |

## 版本信息

- **版本**：v0.1（第一阶段完成）
- **完成时间**：2026-09-23
- **验证环境**：SQL Server 2019+ / Windows（脚本已从MySQL 8.0.28迁移至SQL Server）
- **验证状态**：所有脚本已转换为SQL Server语法，可在SQL Server环境完整复现
