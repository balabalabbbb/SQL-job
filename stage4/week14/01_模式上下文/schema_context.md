# 数据库模式上下文（schema context）

本文件是提供给大模型的结构上下文，内容与 `retail_store` 实际库逐项核对一致，可直接作为提示词的一部分使用。
生成方式：读取 `sys.tables / sys.columns / sys.key_constraints / sys.foreign_keys / sys.check_constraints` 与真实数据画像（`data_profile.txt`），人工补写业务含义后整理。

## 一、运行环境

| 项目 | 取值 |
| --- | --- |
| DBMS | Microsoft SQL Server 2022 Express（16.0.1000.6，RTM） |
| 实例 | `localhost\SQLEXPRESS` |
| 数据库 | `retail_store` |
| 默认架构 | `dbo` |
| 方言 | T-SQL（分页用 `TOP` / `OFFSET FETCH`，**不支持** `LIMIT`；日期用 `DATEADD` / `DATEDIFF` / `EOMONTH`；字符串拼接用 `+` 或 `CONCAT`） |
| 隔离级别 | 默认 READ COMMITTED（RCSI 关闭、快照隔离关闭） |
| 排序规则 | 中文环境，字符串字段为 `varchar`（非 Unicode），中文常量可直接书写 |
| 数据时间跨度 | 订单时间范围为 `2026-09-10` 至 `2026-09-15`，共 10 张订单 |

> 敏感信息处理：`employee` 表的 `login_account` / `login_password` 属于凭据字段，**不进入提示词**，也不允许出现在任何生成 SQL 的查询结果中；服务器地址、账户口令同样不提供给模型。

## 二、表与字段

共 17 张表。核心业务表 7 张（product、inventory、orders、order_item、member、employee、category），其余为阶段一至阶段三的基线与日志表。

### 1. product（商品，10 行）

| 字段 | 类型 | 可空 | 说明 / 取值范围 |
| --- | --- | --- | --- |
| product_id | varchar(10) | 否 | 主键，形如 `P0001` |
| product_name | varchar(100) | 否 | 商品名称，如 `伊利纯牛奶250ml` |
| sale_price | decimal(8,2) | 否 | 零售价，> 0 |
| purchase_price | decimal(8,2) | 否 | 进货价，> 0 且 ≤ sale_price |
| unit | varchar(10) | 否 | 计量单位，枚举：个 / 包 / 袋 / 瓶 / 罐 / 桶 / 盒 / 支 / 斤 / 其他 |
| supplier | varchar(50) | 是 | 供应商名称 |
| production_date | date | 是 | 生产日期，文具类为 NULL |
| shelf_life_days | int | 是 | 保质期天数，文具类为 NULL |
| status | varchar(10) | 否 | 枚举：在售 / 缺货 / 下架 |
| category_id | int | 否 | 外键 → `category.category_id` |

说明：`product` 表曾删除过旧的 `category`（varchar）列，因此 `column_id` 不连续（缺少 3），不影响查询。

### 2. category（商品类别，4 行）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| category_id | int IDENTITY | 否 | 主键 |
| category_name | varchar(20) | 否 | 唯一，枚举：日用品 / 食品 / 文具 / 饮料 |
| description | varchar(100) | 是 | 目前全为 NULL |
| sort_order | int | 否 | 排序号，默认 0 |

### 3. inventory（库存，10 行，一个商品一条）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| inventory_id | int IDENTITY | 否 | 主键 |
| product_id | varchar(10) | 否 | 外键 → `product.product_id`，唯一 |
| quantity | int | 否 | 现有库存，≥ 0，实测范围 0–120 |
| shelf_location | varchar(20) | 是 | 货架位，如 `A-02` |
| min_threshold | int | 否 | 安全库存阈值，默认 10 |
| last_updated | datetime | 否 | 最后更新时间 |
| last_updated_by | int | 否 | 外键 → `employee.employee_id` |

业务口径：**库存不足 = `quantity <= min_threshold`**（含等于）；缺口数量 = `min_threshold - quantity`。

### 4. orders（订单主表，10 行）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| order_id | varchar(20) | 否 | 主键，形如 `ORD202609100001` |
| order_time | datetime | 否 | 下单时间 |
| total_amount | decimal(10,2) | 否 | 订单实付总额 = 明细 `subtotal` 之和（已按折扣计算） |
| payment_method | varchar(10) | 否 | 枚举：现金 / 微信 / 支付宝 / 其他 |
| order_status | varchar(10) | 否 | 枚举：待支付 / 已支付 / 已完成 / 已退款 / 已取消 |
| member_id | varchar(10) | 是 | 外键 → `member.member_id`；**NULL 表示散客** |
| cashier_id | int | 否 | 外键 → `employee.employee_id` |
| remark | varchar(200) | 是 | 备注 |
| discount_rate | decimal(4,3) | 否 | 折扣率，0–1，默认 1.000（无折扣） |
| discount_amount | decimal(10,2) | 否 | 折扣金额 |

业务口径：
- **销售额统计只计 `order_status = '已支付'`**（`已退款` / `已取消` / `待支付` 不计入）。
- 当前数据：已支付 9 单、已退款 1 单，10 单总额 170.00，其中已支付合计 **151.50**。

### 5. order_item（订单明细，20 行）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| item_id | int IDENTITY | 否 | 主键 |
| order_id | varchar(20) | 否 | 外键 → `orders.order_id` |
| product_id | varchar(10) | 否 | 外键 → `product.product_id` |
| quantity | int | 否 | 数量，> 0 |
| unit_price | decimal(8,2) | 否 | 成交单价，> 0 |
| subtotal | decimal(10,2) | 否 | 小计，恒等于 `quantity * unit_price`（有 CHECK 约束） |

约束：`(order_id, product_id)` 唯一，即同一订单内同一商品只出现一行。

### 6. member（会员，5 行）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| member_id | varchar(10) | 否 | 主键，形如 `M0001` |
| member_name | varchar(50) | 否 | 姓名 |
| phone | varchar(11) | 否 | 唯一，11 位手机号 |
| register_time | datetime | 否 | 注册时间 |
| points_balance | int | 否 | 积分，≥ 0 |
| member_level | varchar(10) | 否 | 枚举：普通 / 银卡 / 金卡 |
| total_spent | decimal(12,2) | 否 | 累计消费（历史累计值，不一定等于按当前订单表重算的结果） |
| last_purchase_time | datetime | 是 | 最后购买时间 |
| member_status | varchar(10) | 否 | 枚举：正常 / 冻结 / 注销 |

业务口径：`member.total_spent` 是冗余累计字段，**与 `orders` 实时汇总可能不一致**，做"消费金额"类问题时应说明采用哪个口径。

### 7. employee（员工，3 行）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| employee_id | int IDENTITY | 否 | 主键 |
| employee_name | varchar(50) | 否 | 姓名 |
| position | varchar(10) | 否 | 枚举：店员 / 店长 |
| login_account / login_password | varchar | — | **凭据字段，禁止查询、禁止出现在结果中** |
| phone | varchar(11) | 是 | 手机号 |
| hire_date | date | 否 | 入职日期 |
| employee_status | varchar(10) | 否 | 枚举：在职 / 休假 / 离职 |
| last_login_time | datetime | 是 | 最后登录时间 |

### 8. 其余表（阶段一至三产物，本次题目默认不使用）

| 表 | 行数 | 含义 |
| --- | --- | --- |
| inventory_adjustment | 2 | 库存调整流水（调整前/后数量、原因、操作人） |
| inventory_change_log | 23 | 库存审计日志（触发器写入，operation_type 为 INSERT/UPDATE/DELETE） |
| restock_order | 0 | 补货单（待入库 / 已入库 / 已取消），当前为空表 |
| category_hierarchy | 7 | 类别层级（cat_id、cat_name、parent_id 自引用，根为"全部商品"） |
| baseline_product_sales / baseline_inventory / baseline_order_detail / baseline_order_summary | 10/10/20/1 | 阶段一迁移前基线快照 |
| product_bak_v01 | 10 | 商品表备份 |
| migration_baseline | 6 | 迁移基线行数核对表 |

## 三、主键与外键

主键：`product.product_id`、`category.category_id`、`inventory.inventory_id`、`orders.order_id`、`order_item.item_id`、`member.member_id`、`employee.employee_id`、`restock_order.restock_id`、`category_hierarchy.cat_id`。

外键关系（子表.字段 → 父表.字段）：

| 子表.字段 | 父表.字段 | 约束名 |
| --- | --- | --- |
| product.category_id | category.category_id | fk_product_category |
| inventory.product_id | product.product_id | fk_inventory_product |
| inventory.last_updated_by | employee.employee_id | fk_inventory_employee |
| orders.member_id | member.member_id | fk_orders_member |
| orders.cashier_id | employee.employee_id | fk_orders_employee |
| order_item.order_id | orders.order_id | fk_order_item_orders |
| order_item.product_id | product.product_id | fk_order_item_product |
| inventory_adjustment.product_id | product.product_id | fk_adj_product |
| inventory_adjustment.operator_id | employee.employee_id | fk_adj_employee |
| restock_order.product_id | product.product_id | fk_restock_product |
| category_hierarchy.parent_id | category_hierarchy.cat_id | fk_cat_parent |

> 注意：`order_item` 与 `product` 之间**没有** `product_name` 冗余，取商品名必须 JOIN `product`；`orders` 与 `order_item` 是 1:N，直接 JOIN 后对 `orders.total_amount` 求和会按明细行数重复累加。

## 四、已建视图（可作为查询起点，也可由模型自行写等价 SQL）

| 视图 | 粒度 | 关键列 |
| --- | --- | --- |
| v_order_detail | 一行一个订单明细 | order_id、order_total、member_name、cashier_name、product_name、product_category、quantity、subtotal … |
| v_product_sales | 一行一个商品 | product_id、product_name、category、order_count、total_quantity、total_amount、gross_profit |
| v_category_sales | 一行一个类别 | category、product_count、order_count、total_quantity、total_sales、sales_percentage |
| v_daily_sales | 一行一天 | sale_date、order_count、total_sales、avg_order_value、member_order_count、guest_order_count |
| v_member_sales | 一行一个会员 | member_id、order_count、total_spent_calculated、avg_order_amount、days_since_last_purchase |
| v_inventory_status | 一行一个商品 | quantity、min_threshold、inventory_status、shortage_qty、inventory_retail_value |
| v_employee_performance | 一行一个员工 | order_count、total_sales、avg_order_value、served_members |

## 五、样例数据（用于校准字段理解）

- product：`P0001 伊利纯牛奶250ml / 类别4 饮料 / 3.50 / 2.20 / 盒 / 在售`；`P0009 得力订书机 / 类别3 文具 / 15.00 / 8.00 / 个 / 缺货`；`P0010 统一冰红茶500ml / 类别4 / 3.50 / 1.80 / 瓶 / 下架`
- inventory：`P0001 quantity=43, min_threshold=20`；`P0005 quantity=15, min_threshold=10`；`P0009 quantity=0, min_threshold=5`；`P0010 quantity=0, min_threshold=15`
- orders：`ORD202609150003 / 2026-09-15 10:05:33 / 18.50 / 支付宝 / 已退款 / M0002`；`ORD202609100002 / 现金 / 已支付 / member_id=NULL（散客）`
- order_item：`ORD202609140001` 有 3 条明细（P0001×5、P0008×2、P0006×1），合计 38.50
- member：`M0003 王五 / 金卡 / 正常`；`M0005 钱七 / 银卡 / 冻结`
- employee：`1 赵店长 / 店长`；`2 钱店员 / 店员`；`3 孙店员 / 店员（休假）`

## 六、字段命名的易错点（供提示词引用）

1. 商品价格是 `sale_price` / `purchase_price`，**没有** `price`、`cost`。
2. 类别名在 `category.category_name`，商品表里只有 `category_id`；历史备份表 `product_bak_v01` 才有 `category` 文本列。
3. 库存表没有 `product_name`，`inventory_status` 只在视图 `v_inventory_status` 里，基础表需自行用 `CASE` 判断。
4. 会员等级字段名是 `member_level`，不是 `level`；会员状态是 `member_status`，订单状态是 `order_status`，两者不要混用。
5. 时间列类型是 `datetime`（`inventory_change_log.operation_time` 为 `datetime2`），与字符串比较需用 `'2026-09-15'` 这类可隐式转换的常量，或用 `CAST(... AS date)`。