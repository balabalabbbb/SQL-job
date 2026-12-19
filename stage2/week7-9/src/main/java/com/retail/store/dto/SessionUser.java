package com.retail.store.dto;

/**
 * 当前登录会话的身份快照。
 * <p>userId：员工编号（employee.user_id）或会员编号（member.member_id）；
 * userRole：manager / cashier / customer；userType：employee / member。</p>
 * <p>引入该对象的目的：授权判断必须在服务端基于会话完成，
 * 不能依赖前端隐藏按钮，也不能信任请求体里的 memberId。</p>
 */
public record SessionUser(String userId, String userRole, String userType) {

    public boolean isMember() {
        return "member".equals(userType);
    }

    public boolean isManager() {
        return "manager".equals(userRole);
    }

    public boolean isCashier() {
        return "cashier".equals(userRole);
    }

    /** 是否为门店员工（店长或店员） */
    public boolean isStaff() {
        return "employee".equals(userType);
    }
}
