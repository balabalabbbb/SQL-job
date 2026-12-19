package com.retail.store.controller;

import com.retail.store.dto.ApiResponse;
import com.retail.store.dto.OrderRequest;
import com.retail.store.dto.SessionUser;
import com.retail.store.entity.Order;
import com.retail.store.service.AuthService;
import com.retail.store.service.OrderService;
import jakarta.servlet.http.HttpSession;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

/**
 * 订单接口。
 * <p>所有授权判断都基于会话身份（{@link SessionUser}）：</p>
 * <ul>
 *   <li>列表/详情/取消：会员只能访问自己的订单，员工（店长/店员）可访问全部；</li>
 *   <li>下单：会员号取自会话，会员不能替他人下单；现金支付只能由员工录入。</li>
 * </ul>
 */
@Controller
@RequestMapping("/orders")
@RequiredArgsConstructor
public class OrderController {
    private final OrderService orderService;
    private final AuthService authService;

    @GetMapping("/")
    public String ordersPage(HttpSession session) {
        authService.requireLogin(session);
        return "orders";
    }

    @GetMapping("/create")
    public String createPage(HttpSession session) {
        authService.requireLogin(session);
        return "order_create";
    }

    @GetMapping("/api/list")
    @ResponseBody
    public ApiResponse<List<Order>> listOrders(HttpSession session) {
        SessionUser user = authService.currentUser(session);
        return ApiResponse.ok(orderService.listOrders(user));
    }

    @GetMapping("/api/{orderId}")
    @ResponseBody
    public ApiResponse<Map<String, Object>> getOrder(@PathVariable String orderId, HttpSession session) {
        SessionUser user = authService.currentUser(session);
        return ApiResponse.ok(orderService.getOrderDetail(orderId, user));
    }

    @PostMapping("/api/create")
    @ResponseBody
    public ApiResponse<Map<String, Object>> createOrder(@RequestBody OrderRequest request, HttpSession session) {
        SessionUser user = authService.currentUser(session);
        return ApiResponse.ok("订单创建成功", orderService.createOrder(request, user));
    }

    @PostMapping("/api/cancel/{orderId}")
    @ResponseBody
    public ApiResponse<Map<String, Object>> cancelOrder(@PathVariable String orderId, HttpSession session) {
        SessionUser user = authService.currentUser(session);
        return ApiResponse.ok("订单取消成功", orderService.cancelOrder(orderId, user));
    }
}
