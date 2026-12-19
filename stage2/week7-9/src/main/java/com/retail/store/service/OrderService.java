package com.retail.store.service;

import com.retail.store.dto.OrderRequest;
import com.retail.store.dto.SessionUser;
import com.retail.store.entity.*;
import com.retail.store.exception.BusinessRuleException;
import com.retail.store.exception.NotFoundException;
import com.retail.store.exception.PermissionDeniedException;
import com.retail.store.exception.ValidationException;
import com.retail.store.repository.*;
import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.DeadlockLoserDataAccessException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.math.BigDecimal;
import java.sql.SQLException;
import java.time.LocalDateTime;
import java.util.*;
import java.util.function.Supplier;

/**
 * 订单业务。
 * <p>本类集中处理三件容易被忽略的正确性问题：</p>
 * <ol>
 *   <li><b>授权</b>：会员只能看到/取消自己的订单，会员号只能取自会话，不接受请求体传入；</li>
 *   <li><b>并发一致性</b>：下单用数据库端原子条件扣减（UPDATE ... WHERE quantity &gt;= qty），
 *       取消用状态条件更新抢"唯一一次"状态转换，库存与积分只返还一次；</li>
 *   <li><b>死锁恢复</b>：多商品操作统一按 product_id 升序加锁；捕获 SQL Server 1205 后
 *       整事务重试（最多 {@value #MAX_DEADLOCK_RETRY} 次，带退避）。</li>
 * </ol>
 * 事务边界由 {@link TransactionTemplate} 显式控制：重试必须重建整个事务，
 * 因此不能依赖方法上的 {@code @Transactional}（同类自调用会失效）。
 */
@Slf4j
@Service
public class OrderService {

    /** 死锁重试次数上限（含首次执行） */
    private static final int MAX_DEADLOCK_RETRY = 3;
    /** 允许的支付方式，需与 orders.payment_method 的 CHECK 约束一致 */
    private static final Set<String> PAYMENT_METHODS = Set.of("现金", "微信", "支付宝", "其他");
    /** 会员自助下单只允许电子支付：现金必须由收银员经手 */
    private static final Set<String> SELF_SERVICE_PAYMENTS = Set.of("微信", "支付宝", "其他");

    private final OrderRepository orderRepository;
    private final OrderItemRepository orderItemRepository;
    private final ProductRepository productRepository;
    private final InventoryRepository inventoryRepository;
    private final MemberRepository memberRepository;
    private final DatabaseProgramDao programDao;
    private final TransactionTemplate txTemplate;

    public OrderService(OrderRepository orderRepository,
                        OrderItemRepository orderItemRepository,
                        ProductRepository productRepository,
                        InventoryRepository inventoryRepository,
                        MemberRepository memberRepository,
                        DatabaseProgramDao programDao,
                        PlatformTransactionManager transactionManager) {
        this.orderRepository = orderRepository;
        this.orderItemRepository = orderItemRepository;
        this.productRepository = productRepository;
        this.inventoryRepository = inventoryRepository;
        this.memberRepository = memberRepository;
        this.programDao = programDao;
        this.txTemplate = new TransactionTemplate(transactionManager);
    }

    // ------------------------------------------------------------------
    // 查询
    // ------------------------------------------------------------------

    /** 订单列表：会员只看自己的订单，员工看全部 */
    public List<Order> listOrders(SessionUser user) {
        return user.isMember()
                ? orderRepository.findByMemberIdWithRelations(user.userId())
                : orderRepository.findAllWithRelations();
    }

    /** 兼容旧调用：仅限员工侧使用 */
    public List<Order> getAllOrders() {
        return orderRepository.findAllWithRelations();
    }

    /** 订单详情：会员访问他人订单返回 403 */
    public Map<String, Object> getOrderDetail(String orderId, SessionUser user) {
        Order order = requireVisibleOrder(orderId, user);
        return buildDetail(order);
    }

    /** 取订单并做归属校验（会员只能操作自己的订单，员工不限） */
    private Order requireVisibleOrder(String orderId, SessionUser user) {
        Order order = orderRepository.findById(orderId)
                .orElseThrow(() -> new NotFoundException("订单不存在: " + orderId));
        if (user.isMember() && !user.userId().equals(order.getMemberId())) {
            throw new PermissionDeniedException("无权访问他人订单");
        }
        return order;
    }

    private Map<String, Object> buildDetail(Order order) {
        List<OrderItem> items = orderItemRepository.findByOrderOrderId(order.getOrderId());
        List<Map<String, Object>> itemDetails = new ArrayList<>();

        for (OrderItem item : items) {
            Map<String, Object> detail = new HashMap<>();
            detail.put("item_id", item.getItemId());
            detail.put("product_id", item.getProductId());
            Product product = productRepository.findById(item.getProductId()).orElse(null);
            detail.put("product_name", product != null ? product.getProductName() : "未知商品");
            detail.put("unit_price", item.getUnitPrice());
            detail.put("quantity", item.getQuantity());
            detail.put("subtotal", item.getSubtotal());
            itemDetails.add(detail);
        }

        Map<String, Object> result = new HashMap<>();
        result.put("order", order);
        result.put("items", itemDetails);
        return result;
    }

    // ------------------------------------------------------------------
    // 下单
    // ------------------------------------------------------------------

    /**
     * 创建订单（员工代客下单 / 会员自助下单）。
     * <p>身份相关规则：</p>
     * <ul>
     *   <li>会员：memberId 一律取会话用户，忽略请求体；只允许电子支付（无收银员）；</li>
     *   <li>员工：cashierId 取会话用户，memberId 可来自请求体（散客为空）。</li>
     * </ul>
     */
    public Map<String, Object> createOrder(OrderRequest request, SessionUser user) {
        if (request == null || request.getItems() == null || request.getItems().isEmpty()) {
            throw new ValidationException("订单商品不能为空");
        }
        return withDeadlockRetry("创建订单",
                () -> txTemplate.execute(status -> doCreateOrder(request, user)));
    }

    private Map<String, Object> doCreateOrder(OrderRequest request, SessionUser user) {
        // ---- 1. 身份与支付方式（授权规则在服务端，前端隐藏按钮不算）----
        String memberId = user.isMember() ? user.userId() : blankToNull(request.getMemberId());
        String paymentMethod = blankToNull(request.getPaymentMethod());
        if (paymentMethod == null) {
            paymentMethod = "现金";
        }
        if (!PAYMENT_METHODS.contains(paymentMethod)) {
            throw new ValidationException("不支持的支付方式: " + paymentMethod);
        }
        if (user.isMember() && !SELF_SERVICE_PAYMENTS.contains(paymentMethod)) {
            throw new BusinessRuleException("会员自助下单仅支持微信/支付宝等电子支付，现金支付请到店");
        }
        Integer cashierId = user.isStaff() ? parseEmployeeId(user.userId()) : null;

        // ---- 2. 合并同一商品的多行，按 product_id 升序处理（统一加锁顺序，减少死锁）----
        Map<String, Integer> qtyByProduct = new TreeMap<>();
        for (OrderRequest.OrderItemRequest item : request.getItems()) {
            if (item == null || blankToNull(item.getProductId()) == null) {
                throw new ValidationException("商品编号不能为空");
            }
            if (item.getQuantity() <= 0) {
                throw new ValidationException("商品数量必须大于0");
            }
            qtyByProduct.merge(item.getProductId(), item.getQuantity(), Integer::sum);
        }
        List<String> productIds = new ArrayList<>(qtyByProduct.keySet());

        Map<String, Product> products = new HashMap<>();
        productRepository.findAllById(productIds).forEach(p -> products.put(p.getProductId(), p));

        BigDecimal originalAmount = BigDecimal.ZERO;
        for (String productId : productIds) {
            Product product = products.get(productId);
            if (product == null) {
                throw new NotFoundException("商品不存在: " + productId);
            }
            if (!"在售".equals(product.getStatus())) {
                throw new BusinessRuleException("商品已下架: " + product.getProductName());
            }
            originalAmount = originalAmount.add(
                    product.getSalePrice().multiply(BigDecimal.valueOf(qtyByProduct.get(productId))));
        }

        // ---- 3. 折扣：由数据库函数计算，Java 只传参 ----
        BigDecimal rate = programDao.discountRate(memberId, originalAmount);
        if (rate == null) {
            rate = BigDecimal.ONE;   // 函数对非法会员返回 NULL，按无折扣处理
        }
        BigDecimal discountAmount = programDao.discountAmount(originalAmount, rate);
        if (discountAmount == null) {
            discountAmount = BigDecimal.ZERO;
        }
        BigDecimal totalAmount = originalAmount.subtract(discountAmount);

        // ---- 4. 订单号由数据库序列生成，并发下单不会撞主键 ----
        String orderId = orderRepository.nextOrderId();
        Order order = new Order();
        order.setOrderId(orderId);
        order.setOrderTime(LocalDateTime.now());
        order.setMemberId(memberId);
        order.setCashierId(cashierId);
        order.setPaymentMethod(paymentMethod);
        order.setOrderStatus("已支付");
        order.setRemark(request.getRemark());
        order.setDiscountRate(rate);
        order.setDiscountAmount(discountAmount);
        order.setTotalAmount(totalAmount);
        // 先落订单头：明细有外键指向 orders
        orderRepository.saveAndFlush(order);

        // ---- 5. 明细 + 原子扣减库存 ----
        for (String productId : productIds) {
            Product product = products.get(productId);
            int qty = qtyByProduct.get(productId);

            OrderItem oi = new OrderItem();
            oi.setOrderId(orderId);
            oi.setProductId(productId);
            oi.setUnitPrice(product.getSalePrice());
            oi.setQuantity(qty);
            oi.setSubtotal(product.getSalePrice().multiply(BigDecimal.valueOf(qty)));
            orderItemRepository.save(oi);

            if (!inventoryRepository.existsByProductProductId(productId)) {
                throw new BusinessRuleException("商品库存记录不存在: " + productId);
            }
            // 条件扣减：数据库端一条 UPDATE 完成"够不够 + 扣多少"，返回 0 即库存不足
            int rows = inventoryRepository.deductStock(productId, qty);
            if (rows != 1) {
                throw new BusinessRuleException("商品库存不足: " + product.getProductName());
            }
        }

        // ---- 6. 会员积分按折后实付金额累计 ----
        if (memberId != null) {
            memberRepository.findById(memberId).ifPresent(m -> {
                m.setPointsBalance(m.getPointsBalance() + totalAmount.intValue());
                memberRepository.save(m);
            });
        }

        log.info("订单创建成功: {} 操作人={}({}) 折前{} 折扣{} 实付{}",
                orderId, user.userId(), user.userType(), originalAmount, discountAmount, totalAmount);
        return buildDetail(orderRepository.findById(orderId)
                .orElseThrow(() -> new NotFoundException("订单不存在: " + orderId)));
    }

    // ------------------------------------------------------------------
    // 取消
    // ------------------------------------------------------------------

    /**
     * 取消订单。
     * <p>用 "WHERE order_id=? AND order_status IN ('已支付','待支付')" 的条件更新抢占状态转换，
     * 受影响行数为 1 的那一次才继续返还库存与积分；并发取消时其余请求得到 409。</p>
     */
    public Map<String, Object> cancelOrder(String orderId, SessionUser user) {
        return withDeadlockRetry("取消订单",
                () -> txTemplate.execute(status -> doCancelOrder(orderId, user)));
    }

    private Map<String, Object> doCancelOrder(String orderId, SessionUser user) {
        Order order = requireVisibleOrder(orderId, user);
        String statusBefore = order.getOrderStatus();
        if (!"已支付".equals(statusBefore) && !"待支付".equals(statusBefore)) {
            throw new BusinessRuleException("订单当前状态为「" + statusBefore + "」，不能取消");
        }

        int rows = orderRepository.markCancelled(orderId);
        if (rows != 1) {
            // 另一个事务已经完成了状态转换
            throw new BusinessRuleException("订单已被取消或状态已变更，请刷新后重试");
        }

        List<OrderItem> items = new ArrayList<>(orderItemRepository.findByOrderOrderId(orderId));
        items.sort(Comparator.comparing(OrderItem::getProductId));   // 统一资源顺序
        for (OrderItem item : items) {
            int restored = inventoryRepository.restoreStock(item.getProductId(), item.getQuantity());
            if (restored != 1) {
                throw new BusinessRuleException("库存记录缺失，取消操作已回滚: " + item.getProductId());
            }
        }

        // 只有已支付订单才累计过积分，取消时按同一口径扣回
        if ("已支付".equals(statusBefore) && order.getMemberId() != null) {
            memberRepository.findById(order.getMemberId()).ifPresent(m -> {
                int pointsToDeduct = order.getTotalAmount().intValue();
                m.setPointsBalance(Math.max(0, m.getPointsBalance() - pointsToDeduct));
                memberRepository.save(m);
            });
        }

        log.info("订单取消成功: {} 操作人={}", orderId, user.userId());
        return buildDetail(orderRepository.findById(orderId)
                .orElseThrow(() -> new NotFoundException("订单不存在: " + orderId)));
    }

    // ------------------------------------------------------------------
    // 工具
    // ------------------------------------------------------------------

    /** 整事务重试：只对死锁（SQL Server 1205 / SQLState 40001）重试，其他异常原样抛出 */
    private <T> T withDeadlockRetry(String action, Supplier<T> supplier) {
        for (int attempt = 1; ; attempt++) {
            try {
                return supplier.get();
            } catch (RuntimeException e) {
                if (!isDeadlock(e) || attempt >= MAX_DEADLOCK_RETRY) {
                    throw e;
                }
                log.warn("{}遇到死锁(1205)，第 {}/{} 次重试", action, attempt, MAX_DEADLOCK_RETRY - 1);
                sleepQuietly(50L * attempt);
            }
        }
    }

    private boolean isDeadlock(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause()) {
            if (t instanceof DeadlockLoserDataAccessException) {
                return true;
            }
            if (t instanceof SQLException sql
                    && (sql.getErrorCode() == 1205 || "40001".equals(sql.getSQLState()))) {
                return true;
            }
        }
        return false;
    }

    private void sleepQuietly(long millis) {
        try {
            Thread.sleep(millis);
        } catch (InterruptedException ie) {
            Thread.currentThread().interrupt();
        }
    }

    private Integer parseEmployeeId(String userId) {
        try {
            return Integer.valueOf(userId);
        } catch (NumberFormatException e) {
            throw new BusinessRuleException("员工编号异常，无法登记收银员: " + userId);
        }
    }

    private String blankToNull(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
