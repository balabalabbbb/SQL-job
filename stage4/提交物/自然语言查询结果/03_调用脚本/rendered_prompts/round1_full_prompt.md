[nl2sql] round=1 template=v1 sha=8d35e0ac7852b29e questions=14 prompt_chars=2306
------------------------------------------------------------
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

Q01. 现在哪些商品的库存已经跌到安全库存线及以下？请列出商品编号、现有库存、安全库存阈值和还差多少件。
Q02. 库存数量最多的前 3 个商品是哪几个？给出商品编号和库存数量。
Q03. 2026 年 9 月 15 日这一天发生了哪些订单？列出订单号、下单时间、订单金额、支付方式和订单状态，按下单时间升序。
Q04. 给每一张订单补上会员姓名和收银员姓名，没有会员的订单在会员姓名处显示“散客”。给出订单号、会员姓名、收银员姓名、订单金额。
Q05. 按商品类别统计销售情况：类别名、订单数、销售件数、销售额，按销售额从高到低。只统计真正成交的订单。
Q06. 哪些商品的累计销售额超过 30 元？给出商品名称和销售额，按销售额降序。
Q07. 每位收银员各处理了多少张成交订单、合计金额多少？按合计金额降序。
Q08. 买过“伊利纯牛奶250ml”的会员有哪些？只要会员编号和姓名，同一个人不要重复出现。
Q09. 有哪些会员从来没有买过饮料类商品？给出会员编号和姓名。
Q10. 每个商品类别里销售额最高的商品是哪一个？给出类别、商品名和该商品销售额。
Q11. 按天统计 2026-09-10 到 2026-09-15 每天的成交订单数和销售额，没有成交的日子也要列出来并显示 0。
Q12. 收银对账：哪些订单的主表金额与明细小计之和对不上？给出订单号、主表金额、明细合计、差额。
Q13. 以数据中最近一张订单的日期为基准，最近 7 天内下过单的会员有几位、合计消费多少（不含散客）？
Q14. 生成补货优先级清单：对库存不足的商品，按近 30 天成交销量从高到低排，给出商品编号、商品名、现有库存、缺口、近 30 天销量和建议补货量（缺口 + 近 30 天销量）。

请按问题编号依次输出。
