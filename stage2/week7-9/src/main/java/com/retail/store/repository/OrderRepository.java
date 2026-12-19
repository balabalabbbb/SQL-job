package com.retail.store.repository;

import com.retail.store.entity.Order;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;
import java.util.List;

@Repository
public interface OrderRepository extends JpaRepository<Order, String> {
    @Query("SELECT o FROM Order o LEFT JOIN FETCH o.member LEFT JOIN FETCH o.cashier ORDER BY o.orderTime DESC")
    List<Order> findAllWithRelations();

    /** 会员只能看到自己的订单：查询时按会员编号过滤，授权在 SQL 层就完成 */
    @Query("SELECT o FROM Order o LEFT JOIN FETCH o.member LEFT JOIN FETCH o.cashier " +
           "WHERE o.memberId = :memberId ORDER BY o.orderTime DESC")
    List<Order> findByMemberIdWithRelations(@Param("memberId") String memberId);

    @Query("SELECT MAX(CAST(SUBSTRING(o.orderId, 12, 4) AS int)) FROM Order o WHERE o.orderId LIKE :prefix")
    Integer findMaxSeqByPrefix(String prefix);

    /**
     * 新格式订单号（ORD+4位序号，长度7，如 ORD0014）的最大序号。
     * 仅用于历史数据核对；订单号生成已改为数据库序列，见 {@link #nextOrderId()}。
     */
    @Query("SELECT MAX(CAST(SUBSTRING(o.orderId, 4, 4) AS int)) FROM Order o " +
           "WHERE LENGTH(o.orderId) = 7 AND o.orderId LIKE 'ORD%'")
    Integer findMaxShortSeq();

    /**
     * 由数据库序列生成订单号：ORD + yyyyMMdd + 6 位序列（共 17 字符，与历史单号等长）。
     * 序列在数据库端保证唯一，多个会话并发下单不会撞主键；
     * 序列值可能因回滚出现空洞，但订单号只要求唯一、不要求连续。
     */
    @Query(value = "SELECT 'ORD' + CONVERT(char(8), CAST(SYSDATETIME() AS date), 112) "
                 + "+ RIGHT('000000' + CAST(NEXT VALUE FOR dbo.seq_order_no AS varchar(10)), 6)",
           nativeQuery = true)
    String nextOrderId();

    /**
     * 条件更新：只有当前状态为"已支付/待支付"的订单才会被改为"已取消"。
     * 返回受影响行数，调用方据此判断"本次请求是否真正完成了状态转换"，
     * 避免并发取消时两次都返还库存、都退还积分。
     */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("UPDATE Order o SET o.orderStatus = '已取消' " +
           "WHERE o.orderId = :orderId AND o.orderStatus IN ('已支付', '待支付')")
    int markCancelled(@Param("orderId") String orderId);
}
