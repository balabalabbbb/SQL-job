package com.retail.store.repository;

import com.retail.store.entity.Inventory;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;
import java.util.List;
import java.util.Optional;

@Repository
public interface InventoryRepository extends JpaRepository<Inventory, Integer> {
    @Query("SELECT i FROM Inventory i LEFT JOIN FETCH i.product ORDER BY i.productId")
    List<Inventory> findAllWithProduct();

    Optional<Inventory> findByProductProductId(String productId);

    boolean existsByProductProductId(String productId);

    /**
     * 原子条件扣减：数据库端一条 UPDATE 完成"判断+扣减"。
     * 返回受影响行数：1=扣减成功，0=库存不足或记录不存在。
     * 调用方必须校验返回值，不能用"先读数量再保存"的方式扣库存。
     */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("UPDATE Inventory i SET i.quantity = i.quantity - :qty, i.lastUpdated = CURRENT_TIMESTAMP " +
           "WHERE i.productId = :productId AND i.quantity >= :qty")
    int deductStock(@Param("productId") String productId, @Param("qty") int qty);

    /**
     * 原子返还库存（取消订单时使用）。返回受影响行数，0 表示库存记录缺失。
     */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("UPDATE Inventory i SET i.quantity = i.quantity + :qty, i.lastUpdated = CURRENT_TIMESTAMP " +
           "WHERE i.productId = :productId")
    int restoreStock(@Param("productId") String productId, @Param("qty") int qty);
}
