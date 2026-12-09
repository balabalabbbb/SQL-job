# 初版提示模板（v1）

- 版本：v1（首轮使用）
- 设计原则：只给结构，不给业务口径；按课程要求声明方言、只生成查询、字段必须来自给定模式。
- 已知不足（首轮跑完后回填）：字段只有名称与类型，没有业务注释与样例值；没有说明什么算“成交”；没有说明 `datetime` 的按天过滤写法；没有说明可空字段与补 0 需求。

---

## Prompt 正文

你是一名熟悉 SQL Server 的数据库工程师。请把下面每一个自然语言问题翻译成一条可以直接执行的 T-SQL 查询语句。

要求：

1. 只生成查询语句（SELECT），不要生成 CREATE / INSERT / UPDATE / DELETE 语句。
2. 只能使用下面给出的表和字段，表名、字段名必须与给出的完全一致，不要臆造字段。
3. 使用 SQL Server 语法。
4. 每个问题输出一个 ```sql 代码块，代码块内只放一条语句。
5. 代码块后面用两行说明：用到哪些表、关键筛选条件是什么。

【数据库】Microsoft SQL Server，数据库 retail_store，默认架构 dbo。

【表结构】

category(category_id int, category_name varchar(20), description varchar(100), sort_order int)

product(product_id varchar(10), product_name varchar(100), sale_price decimal(8,2), purchase_price decimal(8,2), unit varchar(10), supplier varchar(50), production_date date, shelf_life_days int, status varchar(10), category_id int)

inventory(inventory_id int, product_id varchar(10), quantity int, shelf_location varchar(20), min_threshold int, last_updated datetime, last_updated_by int)

orders(order_id varchar(20), order_time datetime, total_amount decimal(10,2), payment_method varchar(10), order_status varchar(10), member_id varchar(10), cashier_id int, remark varchar(200), discount_rate decimal(4,3), discount_amount decimal(10,2))

order_item(item_id int, order_id varchar(20), product_id varchar(10), quantity int, unit_price decimal(8,2), subtotal decimal(10,2))

member(member_id varchar(10), member_name varchar(50), phone varchar(11), register_time datetime, points_balance int, member_level varchar(10), total_spent decimal(12,2), last_purchase_time datetime, member_status varchar(10))

employee(employee_id int, employee_name varchar(50), position varchar(10), hire_date date, employee_status varchar(10))

【问题】

{{QUESTIONS}}

请按问题编号依次输出。