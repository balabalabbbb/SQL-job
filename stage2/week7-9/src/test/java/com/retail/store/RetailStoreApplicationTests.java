package com.retail.store;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.retail.store.dto.OrderRequest;
import com.retail.store.dto.SessionUser;
import com.retail.store.exception.BusinessRuleException;
import com.retail.store.service.OrderService;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.web.servlet.MockMvc;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;
/**
 * 集成测试（真实数据库）。
 * <p>覆盖：登录与角色权限、商品 CRUD、订单创建/取消、会员订单归属隔离、
 * 原子扣减库存（并发下单只成功一次）、支付方式与收银员规则。</p>
 * <p>测试使用专用商品 PT900（库存 10），结束统一清理；不修改业务商品的既有数据。</p>
 */
@SpringBootTest
@AutoConfigureMockMvc
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class RetailStoreApplicationTests {

    private static final String TEST_PRODUCT = "PT900";
    private static final List<String> createdOrders = Collections.synchronizedList(new ArrayList<>());
    private static Integer memberPointsBefore;
    private static Integer p0001StockBefore;

    @Autowired
    private MockMvc mockMvc;
    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private OrderService orderService;

    private static MockHttpSession managerSession;
    private static MockHttpSession cashierSession;
    private static MockHttpSession customerSession;

    private final ObjectMapper json = new ObjectMapper();

    // ------------------------------------------------------------------
    // 准备与清理
    // ------------------------------------------------------------------

    @BeforeAll
    static void prepare(@Autowired JdbcTemplate jdbc) {
        memberPointsBefore = jdbc.queryForObject(
                "SELECT points_balance FROM dbo.member WHERE member_id = 'M0001'", Integer.class);
        p0001StockBefore = jdbc.queryForObject(
                "SELECT quantity FROM dbo.inventory WHERE product_id = 'P0001'", Integer.class);
        jdbc.update("DELETE FROM dbo.order_item WHERE product_id = ?", TEST_PRODUCT);
        jdbc.update("DELETE FROM dbo.inventory WHERE product_id = ?", TEST_PRODUCT);
        jdbc.update("DELETE FROM dbo.product WHERE product_id = ?", TEST_PRODUCT);
        jdbc.update("INSERT INTO dbo.product (product_id, product_name, sale_price, purchase_price, unit, status, category_id) "
                + "VALUES (?, N'集成测试商品', 10.00, 6.00, '个', N'在售', 1)", TEST_PRODUCT);
        jdbc.update("INSERT INTO dbo.inventory (product_id, quantity, shelf_location, min_threshold, last_updated, last_updated_by) "
                + "VALUES (?, 10, 'T-01', 5, SYSDATETIME(), 1)", TEST_PRODUCT);
    }

    @AfterAll
    static void cleanup(@Autowired JdbcTemplate jdbc) {
        for (String orderId : createdOrders) {
            jdbc.update("DELETE FROM dbo.order_item WHERE order_id = ?", orderId);
            jdbc.update("DELETE FROM dbo.orders WHERE order_id = ?", orderId);
        }
        jdbc.update("DELETE FROM dbo.order_item WHERE product_id = ?", TEST_PRODUCT);
        jdbc.update("DELETE FROM dbo.inventory WHERE product_id = ?", TEST_PRODUCT);
        jdbc.update("DELETE FROM dbo.product WHERE product_id = ?", TEST_PRODUCT);
        // 越权用例夹具：测试自建的他人订单，跑完删掉，避免污染业务数据
        jdbc.update("DELETE FROM dbo.order_item WHERE order_id = 'ORD_OTHERPAID'");
        jdbc.update("DELETE FROM dbo.orders WHERE order_id = 'ORD_OTHERPAID'");
        // 积分：会员 M0001 的积分余额恢复为测试前的值
        if (memberPointsBefore != null) {
            jdbc.update("UPDATE dbo.member SET points_balance = ? WHERE member_id = 'M0001'", memberPointsBefore);
        }
        // 库存：测试单被删除后要把它扣掉的库存补回来，否则会污染业务数据
        if (p0001StockBefore != null) {
            jdbc.update("UPDATE dbo.inventory SET quantity = ?, last_updated = SYSDATETIME(), last_updated_by = 1 "
                    + "WHERE product_id = 'P0001'", p0001StockBefore);
        }
    }

    private String postJson(String url, String body, MockHttpSession session) throws Exception {
        return mockMvc.perform(post(url).session(session)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
    }

    private int stockOf(String productId) {
        Integer q = jdbc.queryForObject("SELECT quantity FROM dbo.inventory WHERE product_id = ?", Integer.class, productId);
        return q == null ? -1 : q;
    }

    // ------------------------------------------------------------------
    // 登录与只读接口
    // ------------------------------------------------------------------

    @Test
    @Order(1)
    void test01_managerLogin() throws Exception {
        String body = "{\"login_type\":\"employee\",\"account\":\"manager01\",\"password\":\"Manager@123\"}";
        var result = mockMvc.perform(post("/login").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.success").value(true))
                .andReturn();
        managerSession = (MockHttpSession) result.getRequest().getSession();
    }

    @Test
    @Order(2)
    void test02_productInventoryOrderList() throws Exception {
        mockMvc.perform(get("/products/api/list").session(managerSession)).andExpect(status().isOk());
        mockMvc.perform(get("/inventory/api/list").session(managerSession)).andExpect(status().isOk());
        mockMvc.perform(get("/orders/api/list").session(managerSession))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.success").value(true));
    }

    @Test
    @Order(3)
    void test03_notLoggedInRejected() throws Exception {
        mockMvc.perform(get("/products/api/list")).andExpect(status().isUnauthorized());
        mockMvc.perform(get("/orders/api/list")).andExpect(status().isUnauthorized());
    }

    // ------------------------------------------------------------------
    // 商品 CRUD（含必填字段，避免过去"少传字段→500"）
    // ------------------------------------------------------------------

    @Test
    @Order(4)
    void test04_addProduct() throws Exception {
        String body = "{\"productId\":\"PT001\",\"productName\":\"测试商品\",\"salePrice\":9.99,"
                + "\"purchasePrice\":5.00,\"unit\":\"瓶\",\"status\":\"在售\",\"categoryId\":\"1\"}";
        mockMvc.perform(post("/products/api/add").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.success").value(true));
    }

    @Test
    @Order(5)
    void test05_duplicateProductRejected() throws Exception {
        String body = "{\"productId\":\"PT001\",\"productName\":\"重复商品\",\"salePrice\":1.00,"
                + "\"purchasePrice\":0.50,\"unit\":\"瓶\",\"status\":\"在售\",\"categoryId\":\"1\"}";
        mockMvc.perform(post("/products/api/add").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error_code").value("VALIDATION_ERROR"));
    }

    @Test
    @Order(6)
    void test06_updateProduct() throws Exception {
        String body = "{\"productId\":\"PT001\",\"productName\":\"测试商品-修改\",\"salePrice\":19.99,"
                + "\"purchasePrice\":8.00,\"unit\":\"瓶\",\"status\":\"在售\",\"categoryId\":\"1\"}";
        mockMvc.perform(post("/products/api/update").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.success").value(true));
    }

    @Test
    @Order(7)
    void test07_deleteProduct() throws Exception {
        mockMvc.perform(post("/products/api/delete/PT001").session(managerSession))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.success").value(true));
    }

    // ------------------------------------------------------------------
    // 订单创建：订单号来自序列、现金必须有收银员
    // ------------------------------------------------------------------

    @Test
    @Order(8)
    void test08_createOrderByCashier() throws Exception {
        String body = "{\"items\":[{\"productId\":\"P0001\",\"quantity\":1}],\"paymentMethod\":\"现金\",\"memberId\":\"M0001\"}";
        String resp = postJson("/orders/api/create", body, managerSession);
        JsonNode node = json.readTree(resp);
        assertTrue(node.get("success").asBoolean(), resp);
        String orderId = node.at("/data/order/orderId").asText();
        createdOrders.add(orderId);
        assertTrue(orderId.matches("ORD\\d{14}"), "订单号应为 ORD+yyyyMMdd+6位序列，实际 " + orderId);
        assertEquals(1, node.at("/data/order/cashierId").asInt(), "门店订单必须记录收银员");
    }

    @Test
    @Order(9)
    void test09_orderIdIsUniqueAcrossOrders() throws Exception {
        String body = "{\"items\":[{\"productId\":\"P0001\",\"quantity\":1}],\"paymentMethod\":\"微信\"}";
        String first = json.readTree(postJson("/orders/api/create", body, managerSession)).at("/data/order/orderId").asText();
        String second = json.readTree(postJson("/orders/api/create", body, managerSession)).at("/data/order/orderId").asText();
        createdOrders.add(first);
        createdOrders.add(second);
        assertNotEquals(first, second, "连续下单不应生成相同订单号（原实现固定 ORD0001 会撞主键）");
    }

    @Test
    @Order(10)
    void test10_invalidProductRejected() throws Exception {
        String body = "{\"items\":[{\"productId\":\"INVALID\",\"quantity\":1}],\"paymentMethod\":\"现金\"}";
        mockMvc.perform(post("/orders/api/create").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isNotFound());
    }

    @Test
    @Order(11)
    void test11_badRequestReturns400() throws Exception {
        mockMvc.perform(post("/orders/api/create").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content("{oops}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error_code").value("VALIDATION_ERROR"));

        String body = "{\"items\":[{\"productId\":\"P0001\",\"quantity\":0}],\"paymentMethod\":\"现金\"}";
        mockMvc.perform(post("/orders/api/create").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    @Order(12)
    void test12_insufficientStockRollsBack() throws Exception {
        int before = stockOf(TEST_PRODUCT);
        long ordersBefore = jdbc.queryForObject("SELECT COUNT(*) FROM dbo.orders", Long.class);
        String body = "{\"items\":[{\"productId\":\"" + TEST_PRODUCT + "\",\"quantity\":" + (before + 1) + "}],"
                + "\"paymentMethod\":\"现金\"}";
        mockMvc.perform(post("/orders/api/create").session(managerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error_code").value("BUSINESS_RULE_ERROR"));
        assertEquals(before, stockOf(TEST_PRODUCT), "库存不足时不应扣减任何库存");
        assertEquals(ordersBefore,
                jdbc.queryForObject("SELECT COUNT(*) FROM dbo.orders", Long.class).longValue(),
                "库存不足时不应留下订单残行（事务应整体回滚）");
    }

    // ------------------------------------------------------------------
    // 角色权限
    // ------------------------------------------------------------------

    @Test
    @Order(13)
    void test13_cashierLoginAndPermissionDenied() throws Exception {
        String body = "{\"login_type\":\"employee\",\"account\":\"cashier01\",\"password\":\"Manager@123\"}";
        var result = mockMvc.perform(post("/login").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk()).andReturn();
        cashierSession = (MockHttpSession) result.getRequest().getSession();

        String product = "{\"productId\":\"PT002\",\"productName\":\"越权商品\",\"salePrice\":1.00,"
                + "\"purchasePrice\":0.50,\"unit\":\"瓶\",\"status\":\"在售\",\"categoryId\":\"1\"}";
        mockMvc.perform(post("/products/api/add").session(cashierSession)
                        .contentType(MediaType.APPLICATION_JSON).content(product))
                .andExpect(status().isForbidden());
    }

    @Test
    @Order(14)
    void test14_memberLoginAndNoProductPermission() throws Exception {
        String body = "{\"login_type\":\"member\",\"phone\":\"13800138001\"}";
        var result = mockMvc.perform(post("/login").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk()).andReturn();
        customerSession = (MockHttpSession) result.getRequest().getSession();

        String product = "{\"productId\":\"PT003\",\"productName\":\"越权商品\",\"salePrice\":1.00,"
                + "\"purchasePrice\":0.50,\"unit\":\"瓶\",\"status\":\"在售\",\"categoryId\":\"1\"}";
        mockMvc.perform(post("/products/api/add").session(customerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(product))
                .andExpect(status().isForbidden());
    }

    // ------------------------------------------------------------------
    // 会员订单归属隔离（P0）
    // ------------------------------------------------------------------

    @Test
    @Order(15)
    void test15_memberSeesOnlyOwnOrders() throws Exception {
        String resp = mockMvc.perform(get("/orders/api/list").session(customerSession))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        JsonNode data = json.readTree(resp).get("data");
        assertTrue(data.isArray());
        for (JsonNode o : data) {
            assertEquals("M0001", o.get("memberId").asText(), "会员不应看到他人订单: " + o);
        }
    }

    @Test
    @Order(16)
    void test16_memberCannotReadOrCancelOthersOrder() throws Exception {
        // 夹具：固定一张 M0002 名下的“已支付”订单。
        // 不能直接取 M0002 的第一张历史订单——那条可能已经是“已取消”，
        // 后面“越权取消后状态不应变成已取消”的断言就永远成立不了（假失败）。
        jdbc.update("IF NOT EXISTS (SELECT 1 FROM dbo.orders WHERE order_id = 'ORD_OTHERPAID') "
                + "INSERT INTO dbo.orders (order_id, order_time, total_amount, payment_method, order_status, member_id, cashier_id, remark) "
                + "VALUES ('ORD_OTHERPAID', SYSDATETIME(), 1.00, N'微信', N'已支付', 'M0002', NULL, N'越权用例夹具')");
        String otherOrder = "ORD_OTHERPAID";

        mockMvc.perform(get("/orders/api/" + otherOrder).session(customerSession))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error_code").value("PERMISSION_ERROR"));

        mockMvc.perform(post("/orders/api/cancel/" + otherOrder).session(customerSession))
                .andExpect(status().isForbidden());

        String status = jdbc.queryForObject("SELECT order_status FROM dbo.orders WHERE order_id = ?", String.class, otherOrder);
        assertNotEquals("已取消", status, "越权取消不应改变订单状态");
    }

    @Test
    @Order(17)
    void test17_memberSelfServiceOrderUsesSessionMember() throws Exception {
        // 请求体故意传 M0002：服务端必须忽略，按会话会员 M0001 建单
        String body = "{\"items\":[{\"productId\":\"" + TEST_PRODUCT + "\",\"quantity\":1}],"
                + "\"paymentMethod\":\"微信\",\"memberId\":\"M0002\"}";
        String resp = postJson("/orders/api/create", body, customerSession);
        JsonNode node = json.readTree(resp);
        assertTrue(node.get("success").asBoolean(), resp);
        createdOrders.add(node.at("/data/order/orderId").asText());
        assertEquals("M0001", node.at("/data/order/memberId").asText(), "会员号必须取自会话，不能由请求体指定");
        assertTrue(node.at("/data/order/cashierId").isNull(), "自助订单没有收银员");
    }

    @Test
    @Order(18)
    void test18_memberCashOrderRejected() throws Exception {
        String body = "{\"items\":[{\"productId\":\"" + TEST_PRODUCT + "\",\"quantity\":1}],\"paymentMethod\":\"现金\"}";
        mockMvc.perform(post("/orders/api/create").session(customerSession)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error_code").value("BUSINESS_RULE_ERROR"));
    }

    @Test
    @Order(19)
    void test19_cancelOwnOrderTwiceRestoresStockOnce() throws Exception {
        int before = stockOf(TEST_PRODUCT);
        String body = "{\"items\":[{\"productId\":\"" + TEST_PRODUCT + "\",\"quantity\":2}],\"paymentMethod\":\"支付宝\"}";
        String orderId = json.readTree(postJson("/orders/api/create", body, customerSession)).at("/data/order/orderId").asText();
        createdOrders.add(orderId);
        assertEquals(before - 2, stockOf(TEST_PRODUCT));

        mockMvc.perform(post("/orders/api/cancel/" + orderId).session(customerSession))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.order.orderStatus").value("已取消"));
        assertEquals(before, stockOf(TEST_PRODUCT), "取消应返还库存");

        mockMvc.perform(post("/orders/api/cancel/" + orderId).session(customerSession))
                .andExpect(status().isConflict());
        assertEquals(before, stockOf(TEST_PRODUCT), "重复取消不得再次返还库存");
    }

    // ------------------------------------------------------------------
    // 并发下单：原子扣减（P0）
    // ------------------------------------------------------------------

    @Test
    @Order(20)
    void test20_concurrentOrdersCannotOversell() throws Exception {
        jdbc.update("UPDATE dbo.inventory SET quantity = 4 WHERE product_id = ?", TEST_PRODUCT);
        int threads = 2;
        CountDownLatch start = new CountDownLatch(1);
        CountDownLatch done = new CountDownLatch(threads);
        AtomicInteger success = new AtomicInteger();
        AtomicInteger rejected = new AtomicInteger();
        SessionUser employee = new SessionUser("1", "manager", "employee");

        for (int i = 0; i < threads; i++) {
            new Thread(() -> {
                try {
                    start.await();
                    OrderRequest req = new OrderRequest();
                    OrderRequest.OrderItemRequest item = new OrderRequest.OrderItemRequest();
                    item.setProductId(TEST_PRODUCT);
                    item.setQuantity(3);
                    req.setItems(List.of(item));
                    req.setPaymentMethod("现金");
                    var result = orderService.createOrder(req, employee);
                    success.incrementAndGet();
                    com.retail.store.entity.Order saved = (com.retail.store.entity.Order) result.get("order");
                    createdOrders.add(saved.getOrderId());
                } catch (BusinessRuleException e) {
                    rejected.incrementAndGet();
                } catch (Exception e) {
                    rejected.incrementAndGet();
                } finally {
                    done.countDown();
                }
            }).start();
        }
        start.countDown();
        assertTrue(done.await(30, java.util.concurrent.TimeUnit.SECONDS), "并发下单未在 30 秒内结束");

        assertEquals(1, success.get(), "库存 4、每单 3 件，只能有一单成功");
        assertEquals(1, rejected.get(), "另一单必须因库存不足被拒绝");
        assertEquals(1, stockOf(TEST_PRODUCT), "成功一单后库存应为 1，不能被扣两次");
    }
}
