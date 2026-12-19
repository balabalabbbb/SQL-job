# 实现评审问题清单与修复记录（汇总入口）

- 汇总日期：2026-12-19
- 适用范围：`stage1`（库与表）、`stage2/week7-9`（Spring Boot Web 应用）、`stage3/week10-13`（数据库程序对象、事务、并发）、`stage4`（第 14—17 周：自然语言转 SQL、销量数据集、线性回归预测、预测驱动补货）
- 数据口径：**v1 = 900 行特征集（2026-09-11 ~ 12-09）**，第 15 周交付快照，仅作对照；**v2 = 980 行（2026-09-11 ~ 12-17）**，当前库内版本，预测日 2026-12-18。两者靠 `prediction_run.data_version` 区分，旧记录不覆盖。

本文替代此前散落在评审表里的描述，作为"问题 → 现状 → 证据"的统一入口。**下面 9 条均已在本机真实复现、修改并实测**，不是设计承诺。

---

## 一、P0：会员订单没有按所有权隔离

**原问题**：`OrderController.listOrders` 只校验登录就返回全表；`getOrderDetail` / `cancelOrder` 不校验归属；`createOrder` 的 `memberId` 直接取请求体，等于可以替别人下单。

**现状**：控制器统一从 `AuthService.currentUser(session)` 取 `SessionUser`（新增 `dto/SessionUser.java`），不再各自解析 session。

- 会员列表：`OrderRepository.findByMemberIdWithRelations(memberId)`，服务层按会话会员号过滤；员工仍看全部。
- 详情 / 取消：服务层比对 `order.memberId` 与会话会员号，不一致抛 `PermissionDeniedException` → 403。
- 会员下单：`memberId` 强制取会话，请求体里的值被忽略。

**验证**：集成用例 `test15_memberSeesOnlyOwnOrders`（库里有他人订单时不出现）、`test16_memberCannotReadOrCancelOthersOrder`（403）、`test17_memberSelfServiceOrderUsesSessionMember`（请求体里的会员号被忽略）。`mvn test` 20/20 通过。

---

## 二、P0：下单与取消存在并发一致性风险

**原问题**：下单先读库存实体再 `setQuantity` 保存（读-改-写，丢失更新）；仓库里已有条件扣减 `deductStock(productId, qty)` 却从未被调用；取消先读订单状态再返库存与积分，并发会重复返还；订单号用 `MAX+1`。

**补充发现（比原描述更严重）**：`generateOrderId()` 用 `LENGTH(orderId) = 7` 找"新格式"，而实际单号是 17 位 `ORD202609150006`，`findMaxShortSeq` 恒为 NULL，**每单都会生成 `ORD0001`，第二单必撞主键**。

**现状**：

| 位置 | 改法 |
|------|------|
| 扣库存 | `InventoryRepository.deductStock` 条件更新 `quantity >= ?`，服务层校验影响行数 = 1，否则整单回滚（`clearAutomatically/flushAutomatically` 避免一级缓存脏读） |
| 订单号 | 新建序列 `dbo.seq_order_no`，`nextOrderId()` 取 `NEXT VALUE FOR`，订单号 = `ORD + yyyyMMdd + 6 位`（17 位，与历史单号等长） |
| 取消 | `OrderRepository.markCancelled`：`UPDATE ... WHERE order_id=? AND order_status='已支付'`，只有影响行数 = 1 的那一次请求才返库存、退积分 |
| 多商品 | 库存与明细按 `product_id` 升序处理，与补货、订单完成过程保持同一资源顺序 |
| 死锁 | `withDeadlockRetry` 捕获 1205/40001，200ms→400ms→800ms 退避重试整个事务，最多 3 次；事务用 `TransactionTemplate` 显式控制，保证重试的是完整业务事务而不是单条语句 |

**验证**：`test20_concurrentOrdersCannotOversell`（库存 4 件，两单各 3 件，只成功 1 单）；`test19_cancelOwnOrderTwiceRestoresStockOnce`；连续取号实测 `ORD20261219000001`、`ORD20261219000002`（长度 17）。测试前后库存合计 440、订单 10 条不变。

---

## 三、P1：第 17 周双跑幂等压测没有覆盖关键竞争窗口

**原问题**：实验 A 已经用同一个 run 补过 P0009，实验 B 再双跑时两个会话都在 `IF EXISTS(... '已入库')` 处直接跳过，"幂等保护"平凡成立，从未进入 `UPDLOCK, HOLDLOCK` 竞争窗口。

**现状**：`stage4/week17/03_执行/并发压测.ps1` 重写为四段实验（每次都先跑一次 `train_predict.py` 生成全新 run，保证没有既有补货单）：

- **A 锁等待**：外部会话对 `inventory(P0004)` 持 `UPDLOCK, HOLDLOCK` 8 秒，补货会话计时 → 5.41s（被挡住），并按实时库存补齐 84 / 11。
- **B 竞争窗口**（3 轮：P0009 / P0005 / P0001）：外部会话持库存锁 6 秒，两补货会话相隔 0.8 秒启动，双双越过 `IF EXISTS`；锁释放后**只新增 1 张补货单、库存只加一次、两个批次都成功**。后到者的跳过原因实测出现两种合法结局：第 1、2 轮为"幂等保护"（先到者已提交，后到者的 `IF EXISTS` 被唯一索引的键范围锁串行化后复查看到新行），第 3 轮为"库存充足"（已过检查、读到已抬高的库存）。脚本断言改为"三者之一且只有一条跳过"，不再硬性要求某一种。
- **C 唯一索引兜底（确定性复现 2601）**：补货会话先通过 `IF EXISTS`、再被外部会话的库存行锁卡住；第三个会话此时插入同 `(run, 商品)` 的补货单并提交；锁释放后补货会话走到 `INSERT`，被 `UX_restock_pred_run_product` 拦下 → 反馈记"并发冲突：…（唯一索引拦截），本次未重复入库"，库存保持 41 不变，批次仍提交成功（实际入库 0 个商品）。
- **D 并发销售**：补货等待期间一笔销售扣 5 件，最终库存 = 预置 + 实补 − 5（30 = 23 + 12 − 5），`live_stock_before + 实补 = 需求阈值`（23 + 12 = 35）。

**全量结果**：A1–A2、B1-1~B3-4、C1–C4、D1–D3、R1–R3 **共 20 项断言全部 PASS**，退出码 0，结束后 10 个商品库存逐个回到快照值（合计 440），无重复补货单。

> 踩坑记录（对复现很重要）：`restock_order` 上有筛选唯一索引，**带筛选索引的表在做 INSERT/UPDATE/DELETE 时要求会话的 `QUOTED_IDENTIFIER` / `ANSI_NULLS` 为 ON**，sqlcmd 默认 OFF 会报 `1934`。因此：创建补货过程时在文件头显式 `SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;`（模块创建时的 SET 选项会被固化）；所有直接写 `restock_order` 的脚本（`test_week12.sql`、`week13/00_init.sql`、`99_cleanup.sql`、`00_重置演示环境.sql`）都加了同样两行；用 `sqlcmd -Q` 手工做 DML 时也要带上。

---

## 四、P1：补货幂等缺少数据库级约束

**原问题**：`(prediction_run_id, product_id)` 只有普通索引 `IX_restock_pred_run`，过程里的 `IF EXISTS` 与后续 `INSERT` 之间存在竞争，数据库没有最终防线。

**现状**：新增 `stage4/week17/01_建表/03_unique_restock_pred_product.sql`：

```sql
CREATE UNIQUE INDEX UX_restock_pred_run_product
    ON dbo.restock_order(prediction_run_id, product_id)
    WHERE prediction_run_id IS NOT NULL;
```

用了筛选索引，因为人工补货单的 `prediction_run_id` 为 NULL，SQL Server 的唯一索引把 NULL 视为相等，不加筛选会挡住第二张人工补货单。建索引前先查历史重复组合（0 组）。过程内把 `INSERT restock_order` 包进 `TRY/CATCH`，捕获 2601/2627 转成"跳过：并发冲突"并继续处理其它商品（过程头 `SET XACT_ABORT OFF`，否则语句错误会直接掀掉整批事务）。

**验证**：`sys.indexes` 查得 `is_unique=1, has_filter=1`，过滤条件 `([prediction_run_id] IS NOT NULL)`；实验 C 真实触发 2601 并正确转成跳过。

---

## 五、P1：死锁治理与恢复没有贯穿业务路径

**原问题**：第 13 周实验通过统一资源顺序消除了特定实验里的循环等待，但业务代码没有锁顺序约束；订单完成过程用集合式库存更新，顺序不定；事务捕获异常后回滚重抛，没有 1205 的限次退避重试。

**现状**：

- `createOrder` / `cancelOrder` / 订单完成过程涉及的多商品操作一律按 `product_id` 升序处理（`OrderService` 里对明细排序后再扣减；补货过程按 `product_id` 游标顺序）。
- `withDeadlockRetry`：只对 SQL Server 1205 / 40001 重试，三次退避（200/400/800ms），重试的是整个 `TransactionTemplate` 事务；订单号来自序列，重试不会留下半截单据，天然幂等。
- `GlobalExceptionHandler` 增加 `DeadlockLoserDataAccessException` → 409，避免重试耗尽后被兜底成 500。

**验证**：并发下单用例与第 13 周 `exp4_deadlock` 脚本都通过；20 个集成用例全绿。

**遗留（明确不做的部分）**：没有为"补货与销售交错 + 不同订单重叠商品"再单独设计一套跨模块死锁压测——第 17 周实验 D 只覆盖了"补货等待期间发生销售"。这是新增实验范围，不是当前缺陷。

---

## 六、P1：销售汇总的日期与状态筛选口径错误

**原问题**：`stage3/week10/function.sql` 的 `fn_sales_summary` 把日期与"已支付"条件写在 `LEFT JOIN ... ON` 里，区间外的历史销量仍被 `SUM`；`procedure.sql` 的 `usp_sales_statistics` 商品明细同病，外层 `HAVING COUNT(DISTINCT o.order_id) > 0` 挡不住"同一商品既有区间内又有区间外销量"。

**修复前实测**（可作为反例留档）：`fn_sales_summary('2026-09-15','2026-09-15')` 返回 P0001 = 16 件（把 09-10 / 09-12 / 09-14 的销量也算进来了）；空区间 `2026-01-01 ~ 01-02` 返回 42 件 / 159.50 元。

**现状**：两处都改为**先过滤再连接**——`WITH s AS (SELECT ... FROM orders INNER JOIN order_item WHERE 日期区间 AND 已支付 GROUP BY product_id)` 再 `LEFT JOIN product`；过程里商品明细改成派生表先聚合并 `INNER JOIN product`，`HAVING` 条件随之去掉。

**修复后实测**：

| 用例 | 结果 |
|------|------|
| `fn_sales_summary('2026-09-15','2026-09-15')` | P0001 = 5 件 / 17.50 元（与直接查明细一致） |
| 空区间 `2026-01-01 ~ 01-02` | 0 件 / 0.00 元 |
| 2026-09 整月 | 37 件 / 141.00 元 |
| `usp_sales_statistics('2026-09-01','2026-09-30')` | 订单 9、数量 37、金额 141.00；明细 8 行求和自洽（12+4+4+6+2+5+3+1 = 37；42+26+18+18+16+10+6+5 = 141） |

口径已在函数注释写明：`sales_amount` 是**折前原价金额**（`quantity × unit_price`），折后实收在订单层 `total_amount` 统计；两者不可混用。

---

## 七、P1：会员下单与数据库字段约束冲突

**原问题**：`orders.cashier_id INT NOT NULL`，而会员自助下单没有收银员，插入违反约束 → 接口 500。

**现状**：`stage1/sql/02_create_tables.sql` 改为 `cashier_id INT NULL`，并新增

```sql
CONSTRAINT chk_orders_cashier_by_payment
    CHECK (payment_method <> N'现金' OR cashier_id IS NOT NULL)
```

语义定为"会员电子支付即已完成，不需要收银员；现金订单必须有收银员"。服务层同时拒绝会员以现金下单（409），把数据库约束翻译成可理解的业务错误。

**验证**：实库迁移脚本 `stage2/week7-9/sql/01_orders_cashier_nullable.sql` 执行后 `cashier_id` 的 `is_nullable = 1`；用例 `test18_memberCashOrderRejected`（409）与 `test17_memberSelfServiceOrderUsesSessionMember` 通过。

---

## 八、P2：自动化测试与接口、数据约束漂移

**原问题**：Java 集成测试 10/15 通过；失败主要是商品请求缺 `categoryId/purchasePrice/status` 必填字段、订单 JSON 断言路径过期（断言 `$.data.orderId`，实际是 `$.data.order.orderId`），不能据此判断功能不可用；输入错误统一被兜底成 500。

**现状**：测试类重写为 20 个用例，请求体补齐必填字段，断言路径改为真实结构；每个用例自己造数据、`@AfterAll` 统一清理，库存与订单在测试后回到快照值（首轮曾因未还原导致库存 440 → 437，已加 `p0001StockBefore` 快照还原）。`GlobalExceptionHandler` 补齐 400（`HttpMessageNotReadable` / `MissingParameter` / `TypeMismatch` / `ConstraintViolation`）、409（`DataIntegrityViolation` / 死锁）。

**验证**：`mvn test` → `Tests run: 20, Failures: 0, Errors: 0`，跑完 `SELECT SUM(quantity) FROM inventory` = 440、订单数 10 不变。

---

## 九、P2：评估文档覆盖范围不一致

**原问题**：`IMPLEMENTATION_REVIEW.md` 在仓库里不存在（旧评审表的来源在仓库外）；交付 README 同时保留 v1（900 行）与 v2（980 行）两套数字，容易误读。

**现状**：

- 本文件作为当前汇总入口，日期 2026-12-19，覆盖第 13、17 周的并发工作。
- `stage4/提交物/README.md` 明确标注：**v2（980 行 / 2120 单 / 4205 明细 / 预测日 2026-12-18）是当前默认口径**；v1（900 行 / 1933 单 / 3816 明细 / 预测日 2026-12-10）是第 15 周交付快照，仅作对照，文件在 `数据集/v1/` 与 `03_结果/快照_v1/`。
- 根 `README.md` 第 185 行提到的 900 行属于"第 15 周/第 16 周当时状态"的叙述，已由上下文限定，不视为当前口径。

---

## 十、尚未解决 / 明确不做

| 事项 | 说明 |
|------|------|
| 预测日固定 2026-12-18（随 v2 数据自动确定） | 不是"今天推明天"。要改成真正动态，需要同时扩展第 15 周的订单生成与 `dim_calendar`（只到 12-09 / v2 到 12-17），会动已验收的数据集，故保留固定口径并在 README 写明 |
| 每日自动调度只做了脚本级验证 | `prediction_run` 能记录每次运行、失败也写 `error_msg`，注册脚本 `register_daily_job.ps1` 与 `daily_job.ps1` 已跑通；但没有在系统的计划任务 / SQL Agent 里长期挂着跑 |
| 会员订单"待支付 + 员工确认"流程 | 现在采用"电子支付即时已支付 + cashier_id 可空"。若改成待支付，需要另一套状态机与库存占用策略，未采用 |
| `application.properties` 的 1433 | 本项目开发机的 SQL Server Express 用动态端口 22816，1433 不监听。改端口需要管理员权限，因此 README 写明用命令行参数覆盖，配置文件保留通用默认值 |
