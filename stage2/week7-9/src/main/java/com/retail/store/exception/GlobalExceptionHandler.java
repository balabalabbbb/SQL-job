package com.retail.store.exception;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.ModelAndView;

import java.time.LocalDateTime;
import java.util.HashMap;
import java.util.Map;

@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(AppException.class)
    public Object handleAppException(AppException e, WebRequest request) {
        log.error("错误码={} HTTP={} 详情={}", e.getErrorCode(), e.getHttpStatus(), e.getDetail());
        return render(e.getErrorCode(), e.getMessage(), e.getHttpStatus(), request);
    }

    /**
     * 请求体/参数层面的错误统一按 400 返回，避免"少传一个字段"也变成 500。
     */
    @ExceptionHandler({
            org.springframework.http.converter.HttpMessageNotReadableException.class,
            org.springframework.web.bind.MissingServletRequestParameterException.class,
            org.springframework.web.method.annotation.MethodArgumentTypeMismatchException.class,
            org.springframework.web.bind.MissingPathVariableException.class,
            jakarta.validation.ConstraintViolationException.class
    })
    public Object handleBadRequest(Exception e, WebRequest request) {
        log.warn("请求参数不合法: {}", e.getMessage());
        return render("VALIDATION_ERROR", "请求参数格式不正确或不完整", 400, request);
    }

    /**
     * 数据库约束冲突（主键/唯一键重复、外键、NOT NULL、CHECK）统一返回 409。
     * 这是"业务规则层面的冲突"，不是系统故障，不能笼统返回 500。
     */
    @ExceptionHandler(org.springframework.dao.DataIntegrityViolationException.class)
    public Object handleDataIntegrity(org.springframework.dao.DataIntegrityViolationException e, WebRequest request) {
        log.warn("数据库约束冲突: {}", e.getMostSpecificCause().getMessage());
        return render("DATA_CONFLICT", "数据冲突：重复的编号或不符合表约束，请检查后重试", 409, request);
    }

    /** 死锁重试后仍然失败：给前端一个可理解的提示，而不是 500 */
    @ExceptionHandler(org.springframework.dao.DeadlockLoserDataAccessException.class)
    public Object handleDeadlock(org.springframework.dao.DeadlockLoserDataAccessException e, WebRequest request) {
        log.warn("死锁重试失败: {}", e.getMessage());
        return render("DEADLOCK", "系统繁忙，请稍后重试", 409, request);
    }

    /** 渲染：浏览器返回错误页，API 返回 JSON */
    private Object render(String errorCode, String message, int httpStatus, WebRequest request) {
        String accept = request.getHeader("Accept");
        if (accept != null && accept.contains("text/html")) {
            ModelAndView mav = new ModelAndView("error");
            mav.addObject("errorCode", errorCode);
            mav.addObject("message", message);
            mav.addObject("title", getTitleByErrorCode(errorCode));
            mav.setStatus(HttpStatus.valueOf(httpStatus));
            return mav;
        }

        Map<String, Object> body = new HashMap<>();
        body.put("success", false);
        body.put("message", message);
        body.put("error_code", errorCode);
        body.put("timestamp", LocalDateTime.now().toString());
        return ResponseEntity.status(httpStatus).body(body);
    }

    @ExceptionHandler(Exception.class)
    public Object handleException(Exception e, WebRequest request) {
        log.error("未预期异常: {}", e.getMessage(), e);

        String accept = request.getHeader("Accept");
        if (accept != null && accept.contains("text/html")) {
            ModelAndView mav = new ModelAndView("error");
            mav.addObject("errorCode", "SYSTEM_ERROR");
            mav.addObject("message", "系统暂时无法完成操作，请稍后重试");
            mav.addObject("title", "系统异常");
            mav.setStatus(HttpStatus.INTERNAL_SERVER_ERROR);
            return mav;
        }

        Map<String, Object> body = new HashMap<>();
        body.put("success", false);
        body.put("message", "系统暂时无法完成操作，请稍后重试");
        body.put("error_code", "SYSTEM_ERROR");
        body.put("timestamp", LocalDateTime.now().toString());
        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(body);
    }

    private String getTitleByErrorCode(String errorCode) {
        switch (errorCode) {
            case "AUTH_ERROR":
                return "请先登录";
            case "PERMISSION_ERROR":
            case "PERMISSION_DENIED":
                return "权限不足";
            case "VALIDATION_ERROR":
                return "输入有误";
            case "NOT_FOUND":
                return "资源不存在";
            case "BUSINESS_ERROR":
            case "BUSINESS_RULE_ERROR":
                return "操作无法完成";
            case "DATA_CONFLICT":
                return "数据冲突";
            case "DEADLOCK":
                return "系统繁忙";
            default:
                return "操作提示";
        }
    }
}
