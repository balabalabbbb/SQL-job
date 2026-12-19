# 小卖部管理系统 - Spring Boot Web应用

## 项目概述

基于 Spring Boot 3.2.5 + JDK 17 + SQL Server 构建的小卖部管理系统，采用四层架构：
**页面层(Controller) → 业务层(Service) → 数据访问层(Repository) → 数据库层(SQL Server)**

## 技术栈

| 层级 | 技术 |
|------|------|
| 页面层 | Spring MVC + Thymeleaf |
| 业务层 | Spring Service + @Transactional |
| 数据访问层 | Spring Data JPA + mssql-jdbc |
| 数据库 | SQL Server 2019 |
| 安全 | Spring Security + Session |
| 构建 | Maven 3.9+ |

## 目录结构

```
week7-9/
├── pom.xml
├── src/main/java/com/retail/store/
│   ├── RetailStoreApplication.java    # 主应用
│   ├── config/
│   │   └── SecurityConfig.java        # 安全配置
│   ├── controller/                    # 页面层
│   │   ├── AuthController.java
│   │   ├── ProductController.java
│   │   ├── InventoryController.java
│   │   └── OrderController.java
│   ├── service/                       # 业务层
│   │   ├── AuthService.java
│   │   ├── ProductService.java
│   │   ├── InventoryService.java
│   │   └── OrderService.java
│   ├── repository/                    # 数据访问层
│   │   ├── ProductRepository.java
│   │   ├── InventoryRepository.java
│   │   ├── OrderRepository.java
│   │   ├── OrderItemRepository.java
│   │   ├── MemberRepository.java
│   │   └── EmployeeRepository.java
│   ├── entity/                        # 实体类
│   ├── dto/                           # 数据传输对象
│   └── exception/                     # 异常体系
├── src/main/resources/
│   ├── application.properties
│   ├── templates/                     # Thymeleaf模板
│   └── static/style.css
└── src/test/java/                     # 集成测试
```

## 快速开始

### 1. 环境要求
- JDK 17+
- Maven 3.9+
- SQL Server 2019+（数据库 retail_store 已建库）

### 2. 配置数据库连接
编辑 `src/main/resources/application.properties`：
```properties
spring.datasource.url=jdbc:sqlserver://localhost:1433;databaseName=retail_store;encrypt=true;trustServerCertificate=true
spring.datasource.username=retail_app
spring.datasource.password=retail123456
```
> 端口以本机 SQL Server 的实际 TCP 端口为准。Express 版默认常用动态端口（本项目开发机是 **22816**，1433 并不监听），
> 用 `SELECT local_tcp_port FROM sys.dm_exec_connections WHERE session_id = @@SPID` 或
> `Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\MSSQL*.MSSQLSERVER\SuperSocketNetLib\Tcp\IPAll'` 查。
> 不改配置文件也能跑：命令行加 `-Dspring.datasource.url=jdbc:sqlserver://localhost:22816;databaseName=retail_store;encrypt=true;trustServerCertificate=true` 覆盖。

### 2.1 数据库准备（三个幂等迁移脚本，必须按顺序执行）
库建好、`retail_app` 账户建好之后，再执行本目录 `sql/` 下的三个脚本（都可重复执行）：

| 脚本 | 作用 |
|------|------|
| `sql/01_orders_cashier_nullable.sql` | `orders.cashier_id` 改为可空，并加约束 `chk_orders_cashier_by_payment`：现金支付必须有收银员，电子支付（会员自助下单）可以为空——否则会员下单违反 NOT NULL 直接 500 |
| `sql/02_order_no_sequence.sql` | 新建序列 `dbo.seq_order_no`，订单号改为 `ORD + yyyyMMdd + 6 位序列`（17 位，与历史单号等长），并授权 `retail_app` 取号；替代原来的 `MAX+1` |
| `sql/03_retail_app_grants.sql` | 给 `retail_app` 授予业务表的 DML 权限（原脚本只给了 orders 的 SELECT/UPDATE，其余表一操作就报权限不足） |

执行方式：
```powershell
$sqlcmd = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
foreach ($f in "01_orders_cashier_nullable","02_order_no_sequence","03_retail_app_grants") {
    & $sqlcmd -S "localhost\SQLEXPRESS" -E -f 65001 -b -i ".\sql\$f.sql"
}
```

### 3. 编译运行
```bash
mvn clean package
java -jar target/retail-store-1.0.0.jar
```
或开发模式：
```bash
mvn spring-boot:run
```

### 4. 访问
浏览器打开 http://localhost:8080

### 5. 运行集成测试
测试类 `src/test/java/com/retail/store/RetailStoreApplicationTests.java` 共 20 个用例（登录、权限、订单归属隔离、会员下单、重复取消、并发下单等），
直接连真实库跑，**跑完会把库存和订单恢复原值**（用例里做了快照与还原）。

先跑完 `sql/` 下的三个应用侧迁移脚本，否则下单类用例会因缺 `dbo.seq_order_no` 连锁失败：

```powershell
$sqlcmd = "sqlcmd"
foreach ($f in @("01_orders_cashier_nullable.sql","02_order_no_sequence.sql","03_retail_app_grants.sql")) {
    & $sqlcmd -S "localhost\SQLEXPRESS" -E -d retail_store -f 65001 -i "sql\$f"
}
```

然后再跑测试（把实例改成本机的，默认实例监听 1433 时写 `127.0.0.1,1433`）：

```powershell
$env:JAVA_HOME = "C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot"
& "C:\Tools\apache-maven-3.9.9\bin\mvn.cmd" -B test `
  "-Dspring.datasource.url=jdbc:sqlserver://localhost:22816;databaseName=retail_store;encrypt=true;trustServerCertificate=true;sendStringParametersAsUnicode=true;characterEncoding=UTF-8"
```
预期 `Tests run: 20, Failures: 0, Errors: 0`。跑完核对：`SELECT SUM(quantity) FROM dbo.inventory` 与跑之前一致、订单数不变。


## 测试账号

| 角色 | 账号 | 密码 | 权限 |
|------|------|------|------|
| 店长 | manager01 | Manager@123 | 全部操作 |
| 店员 | cashier01 | Manager@123 | 查询/库存/下单，不可管理商品 |
| 会员 | 13800138001 | （手机号登录） | 查询/下单 |

## 功能模块

### 1. 登录认证
- 员工登录（账号+密码，BCrypt验证）
- 会员登录（手机号）
- Session管理，未登录自动跳转登录页

### 2. 商品管理
- 商品列表查询（含类别名称）
- 新增商品（店长权限）
- 修改商品（店长权限）
- 删除商品（店长权限）
- 后端校验：ID非空、名称非空、价格非负、ID重复检查

### 3. 库存管理
- 库存列表查询（含商品名称）
- 低库存预警（数量≤阈值标红）
- 库存数量调整（店员/店长权限）
- 后端校验：数量非负

### 4. 订单管理
- 订单列表**按登录身份过滤**：会员只看自己的订单（`member_id = 会话会员号`），员工看全部
- 订单明细、取消订单都会在服务层校验归属，越权返回 403（前端隐藏按钮不算授权）
- 创建订单（一个事务内完成）：
  1. 校验商品存在、上架
  2. **库存条件扣减**：`UPDATE inventory SET quantity = quantity - ? WHERE product_id = ? AND quantity >= ?`，影响行数必须为 1，否则整单回滚（不再"先读实体再回写"）
  3. 订单号取自数据库序列 `dbo.seq_order_no`，不再 `MAX+1`
  4. 写订单主表、明细（明细按商品编号升序写）
  5. 更新会员积分
- 会员自助下单：会员号强制取自会话（不接受请求体传入），只允许电子支付，`cashier_id` 留空；
  现金订单必须有收银员，由数据库 CHECK 约束兜底
- 取消订单：`UPDATE orders SET order_status='已取消' WHERE order_id=? AND order_status='已支付'`，
  只有抢到状态转换的那一次请求才返还库存与积分，重复取消不会重复返还
- 任一语句捕获到 1205（死锁牺牲者）时，由调用层按 200ms→400ms→800ms 退避重试整个事务，最多 3 次

## 四层架构调用链路

### 查询示例：商品列表
```
浏览器 → AuthController.requireLogin()
       → ProductController.listProducts()
       → ProductService.getAllProducts()
       → ProductRepository.findAllWithCategory()
       → SQL Server (SELECT + JOIN category)
```

### 修改示例：创建订单
```
浏览器 → OrderController.createOrder()
       → AuthService.canCreateOrder()  [权限检查]
       → OrderService.createOrder()    [@Transactional]
         ├─ ProductRepository.findById()    [校验商品]
         ├─ InventoryRepository.findByProductProductId() [校验库存]
         ├─ OrderRepository.save()          [写订单]
         ├─ OrderItemRepository.save()      [写明细]
         ├─ InventoryRepository.deductStock() [扣库存]
         └─ MemberRepository.addPoints()    [加积分]
       → SQL Server
```

## 异常体系

| 异常类 | HTTP状态码 | 错误码 | 场景 |
|--------|-----------|--------|------|
| ValidationException | 400 | VALIDATION_ERROR | 参数校验失败 |
| AuthException | 401 | AUTH_ERROR | 未登录/认证失败 |
| PermissionDeniedException | 403 | PERMISSION_ERROR | 无权限 |
| NotFoundException | 404 | NOT_FOUND | 资源不存在 |
| BusinessRuleException | 409 | BUSINESS_RULE_ERROR | 业务规则冲突（库存不足） |
| ConstraintException | 400 | CONSTRAINT_ERROR | 数据库约束冲突 |
| DatabaseException | 500 | DATABASE_ERROR | 数据库操作失败 |
| TransactionException | 500 | TRANSACTION_ERROR | 事务失败 |

**统一响应格式**：
```json
{"success": true, "message": "操作成功", "data": {...}}
{"success": false, "message": "无权限执行此操作", "error_code": "PERMISSION_ERROR", "timestamp": "..."}
```

前端只显示 `message`，不暴露 SQL/堆栈/连接信息；详细错误写入 `logs/app.log`。

## 权限控制（三层一致）

1. **页面层**：Thymeleaf按角色显示/隐藏按钮
2. **业务层**：`AuthService.requireRole()` 强制校验，越权抛403
3. **数据库层**：`retail_app` 账户仅有 SELECT/INSERT/UPDATE/DELETE，无DDL权限

## 安全特性

- 所有SQL通过JPA参数化查询，无字符串拼接
- 密码BCrypt加密存储
- 统一异常处理，不泄露内部信息
- Session超时30分钟
- CSRF已禁用（API模式下使用自定义Session认证）

## 会话身份与授权（本轮加固）

`AuthService.currentUser(session)` 统一返回 `SessionUser`（record：userId / loginName / role / memberId / employeeId，
带 isMember() / isStaff() 等判定）。控制器只从这里拿身份，不再各自解析 session 里的零散字段。

| 场景 | 规则 |
|------|------|
| 会员查订单列表 | 只返回本人在 orders.member_id 下的订单 |
| 会员查订单明细 / 取消订单 | 服务层比对订单归属，越权 403，不泄露“订单是否存在” |
| 会员下单 | memberId 强制用会话里的会员号；请求体里传入的会员号被忽略 |
| 会员下单支付方式 | 只允许电子支付；传现金 → 409（会员订单不经收银员，cashier_id 为空） |
| 员工下单 | 必须是登录员工本人作收银员 |

异常映射（GlobalExceptionHandler）：参数缺失/类型不匹配/JSON 解析失败 → 400；
唯一键与约束冲突 → 409；死锁牺牲者重试耗尽 → 409；库存不足 → 409；未登录 401；越权 403。
原来这些都会被兜底成 500。

## 并发与一致性要点

- 扣库存是**条件更新**（quantity >= ?）+ 影响行数校验，天然避免“先读后写”的丢失更新，也不需要悲观锁。
- 取消订单用**状态条件更新**做幂等闸门，只有一次请求能完成 已支付 → 已取消 的转换。
- 多商品事务统一按 product_id 升序处理，和补货过程、订单完成过程保持同一资源顺序，减少循环等待。
- 死锁不靠“祈祷不发生”，而是捕获 1205 后重试整个事务（重试是幂等的：订单号取自序列，失败的单据不会落库）。
- 20 个集成用例覆盖：会员列表隔离、越权 403、会员现金 409、重复取消只返一次、4 件库存下两单各 3 件只成功 1 单。
