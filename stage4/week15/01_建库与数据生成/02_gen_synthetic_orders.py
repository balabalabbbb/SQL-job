# -*- coding: utf-8 -*-
"""第 15 周 · 合成业务数据生成器

生成内容：商品维度、日历维度（含节假日/周末/促销标记）、近 90 天的订单与明细、
每日库存快照。全部落成一个可直接执行的 02_load_data.sql（UTF-8 带 BOM），
由 sqlcmd 灌进 retail_ml 库。

为什么用脚本生成而不是直接手写 SQL：
  1) 需要随机性（销量波动、订单拆分、商品搭配），手写不现实；
  2) 需要可复现——固定随机种子 SEED，重跑得到逐字节相同的 SQL。

口径（与第 14 周一致，写进数据说明）：
  · 销量只算 order_status = '已支付' 的订单明细数量；
  · 库存快照里的 sold_qty 也用同一口径，退款单视为货已退回、不计出库。

运行：
    python 02_gen_synthetic_orders.py                          # 默认 2026-09-11 起 90 天（v1，第15周交付口径）
    python 02_gen_synthetic_orders.py --end 2026-12-17         # 延到指定日期（v2，支持“今天推明天”的动态预测日）
产物：
    02_load_data.sql
"""
import argparse
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import os
SEED = int(os.environ.get('NL_SEED', '2027'))   # 可用环境变量换种子；默认 2027（试过 7/42 有异常低日，2027 无低日）
START = date(2026, 9, 11)       # 数据集窗口起点（含）
DAYS = 90                       # 默认窗口长度：2026-09-11 ~ 2026-12-09（v1）
OUT = Path(__file__).resolve().parent / "02_load_data.sql"

# 商品：与 retail_store.product 的 10 个在售商品一致（编号、名称、类别、售价、单位）
# daily_lambda = 该商品的日均销量强度，按品类常见动销水平设定，是合成参数不是观测值
PRODUCTS = [
    ("P0001", "伊利纯牛奶250ml",     "饮料",  3.50, "盒",  8.0),
    ("P0002", "康师傅红烧牛肉面",     "食品",  4.50, "桶",  5.0),
    ("P0003", "晨光中性笔0.5mm",     "文具",  2.00, "支",  1.5),
    ("P0004", "农夫山泉550ml",      "饮料",  2.00, "瓶", 12.0),
    ("P0005", "乐事薯片原味70g",     "食品",  6.50, "袋",  3.0),
    ("P0006", "心相印抽纸100抽",     "日用品", 5.00, "包",  1.2),
    ("P0007", "可口可乐330ml",      "饮料",  3.00, "罐",  7.0),
    ("P0008", "奥利奥饼干原味116g",   "食品",  8.00, "盒",  2.0),
    ("P0009", "得力订书机",          "文具", 15.00, "个",  0.35),
    ("P0010", "统一冰红茶500ml",     "饮料",  3.50, "瓶",  4.0),
]

# 节假日：2026 年，按"节日当天 + 常见连休区间"近似标注（合成日历，不是官方放假表）
HOLIDAYS = [
    ("2026-01-01", "2026-01-03", "元旦"),
    ("2026-02-15", "2026-02-21", "春节"),
    ("2026-04-04", "2026-04-06", "清明"),
    ("2026-05-01", "2026-05-05", "劳动节"),
    ("2026-06-19", "2026-06-21", "端午"),
    ("2026-09-25", "2026-09-27", "中秋"),
    ("2026-10-01", "2026-10-07", "国庆"),
]
PROMOS = [("2026-06-18", "618"), ("2026-11-11", "双十一"), ("2026-12-12", "双十二")]

DOW = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def q(s):
    """SQL 字符串字面量：中文走 NVARCHAR 前缀 N'...'"""
    return "N'" + str(s).replace("'", "''") + "'"


def emit_insert(add, header, values, size=500):
    """分批写 INSERT：每批都带完整的 INSERT 头，避免 SQL Server 把后续批次当成语法错误"""
    for i in range(0, len(values), size):
        add(header + " VALUES")
        add(",\n".join(values[i:i + size]) + ";")


def main():
    global START, DAYS
    ap = argparse.ArgumentParser(description="第15周合成业务数据生成器（默认 90 天，可延到指定结束日）")
    ap.add_argument("--start", default=START.isoformat(), help=f"窗口起点，默认 {START}")
    ap.add_argument("--end", default=None, help="窗口结束日（含）；给了就把窗口延伸到这一天")
    ap.add_argument("--days", type=int, default=None, help="窗口长度；与 --end 二选一")
    ap.add_argument("--out", default=str(OUT), help="输出 SQL 路径，默认同目录 02_load_data.sql")
    ap.add_argument("--keep-product", action="store_true",
                    help="不重建 dim_product（该表已被 prediction_result 外键引用，二次灌数时只能追加数据）")
    args = ap.parse_args()
    START = date.fromisoformat(args.start)
    if args.end:
        DAYS = (date.fromisoformat(args.end) - START).days + 1
    elif args.days:
        DAYS = args.days
    if DAYS < 30:
        raise SystemExit("窗口太短（<30 天），无法做 7 日滞后特征与 14 天测试集")
    out_path = Path(args.out)

    rnd = random.Random(SEED)
    lines = []
    add = lines.append

    add("USE retail_ml;")
    add("SET NOCOUNT ON;")
    add("GO")
    add("/* 清空后重建，保证脚本可重复执行 */")
    add("DELETE FROM dbo.fact_order_item; DELETE FROM dbo.fact_order;")
    if args.keep_product:
        add("DELETE FROM dbo.fact_inventory_snapshot; DELETE FROM dbo.dim_calendar;  -- 商品维度不动：prediction_result 有外键引用")
        add("GO")
    else:
        add("DELETE FROM dbo.fact_inventory_snapshot; DELETE FROM dbo.dim_calendar; DELETE FROM dbo.dim_product;")
        add("GO")

    # ---- 1. 商品维度 ----
    if not args.keep_product:
        add("/* 1. 商品维度（10 个在售商品，与 retail_store 对齐） */")
        vals = [f"({q(p[0])}, {q(p[1])}, {q(p[2])}, {p[3]:.2f}, {q(p[4])}, {p[5]:.2f})" for p in PRODUCTS]
        emit_insert(add, "INSERT INTO dbo.dim_product (product_id, product_name, category_name, sale_price, unit, daily_lambda)", vals, 500)
        add("GO")

    # ---- 2. 日历维度：2026-01-01 ~ 2027-01-31 ----
    holi = {}
    for s, e, name in HOLIDAYS:
        d0, d1 = date.fromisoformat(s), date.fromisoformat(e)
        while d0 <= d1:
            holi[d0] = name
            d0 += timedelta(days=1)
    promo = {date.fromisoformat(s): n for s, n in PROMOS}

    rows = []
    d = date(2026, 1, 1)
    while d <= date(2027, 1, 31):
        wd = d.weekday() + 1                    # 1=周一 … 7=周日
        hn = holi.get(d)
        pn = promo.get(d)
        rows.append("({}, {}, {}, {}, {}, {}, {}, {})".format(
            f"'{d.isoformat()}'", wd, q(DOW[wd - 1]),
            1 if wd >= 6 else 0,
            1 if hn else 0,
            q(hn) if hn else "NULL",
            1 if pn else 0,
            q(pn) if pn else "NULL",
        ))
        d += timedelta(days=1)
    add("/* 2. 日历维度：2026-01-01 ~ 2027-01-31（节假日/周末/促销集中维护） */")
    emit_insert(add, "INSERT INTO dbo.dim_calendar (cal_date, day_of_week, dow_name, is_weekend, is_holiday, holiday_name, is_promo, promo_name)", rows, 200)
    add("GO")

    # ---- 3. 订单与明细：90 天 ----
    cal = []
    for i in range(DAYS):
        dd = START + timedelta(days=i)
        wd = dd.weekday() + 1
        factor = 1.0
        if wd >= 6:
            factor *= 1.35                       # 周末客流
        if dd in holi:
            factor *= 1.75                       # 节假日
        if dd in promo:
            factor *= 2.60                       # 大促
        factor *= 1.0 + 0.003 * i                # 缓慢增长趋势
        factor *= max(0.6, rnd.gauss(1.0, 0.12))  # 日噪声
        cal.append((dd, wd, factor, holi.get(dd), promo.get(dd)))

    orders, items = [], []
    oid_seq = {}
    item_id = 0
    for dd, wd, factor, hn, pn in cal:
        day_key = dd.strftime("%Y%m%d")
        n_orders_today = 0
        # 当日各商品的购买件数：对 lam_eff 做"取整 + 小数部分按概率进位"的抽样。
        # 注意这不是严格的泊松抽样（方差偏小），日间波动主要来自上面的乘性日噪声；
        # 这样写是为了不依赖 numpy，且随机数消耗顺序固定、结果可逐字节复现。
        day_items = []          # [(product_id, qty, unit_price)]
        for pid, name, cat, price, unit, lam in PRODUCTS:
            lam_eff = max(0.05, lam * factor)
            k = 0
            whole = int(lam_eff)
            for _ in range(whole):
                k += 1 if rnd.random() < 0.999 else 0
            k += 1 if rnd.random() < (lam_eff - whole) else 0
            k = int(round(k))
            if k <= 0:
                continue
            # 把 k 件拆成若干次购买，每次 1~2 件（水/可乐/牛奶这类会一次买多件，可到 3 件）
            left = k
            while left > 0:
                take = min(left, rnd.choice([1, 1, 1, 2, 2, 3]) if pid in ("P0004", "P0007", "P0001") else rnd.choice([1, 1, 1, 2]))
                day_items.append((pid, take, price))
                left -= take
        rnd.shuffle(day_items)

        # 每单 1~4 个不同商品
        idx = 0
        while idx < len(day_items):
            n = rnd.choice([1, 1, 1, 2, 2, 3, 4])
            basket = day_items[idx:idx + n]
            idx += n
            if not basket:
                continue
            n_orders_today += 1
            oid_seq[day_key] = oid_seq.get(day_key, 0) + 1
            order_id = f"SO{day_key}{oid_seq[day_key]:03d}"
            hh = rnd.randint(9, 21)
            mm = rnd.randint(0, 59)
            ss = rnd.randint(0, 59)
            r = rnd.random()
            status = "已支付" if r < 0.92 else ("已退款" if r < 0.97 else "已取消")
            total = sum(round(p * q_, 2) for _, q_, p in basket)
            member = rnd.choice([None, None, None, "M0001", "M0002", "M0003", "M0004", "M0005"])
            orders.append((order_id, dd, f"{dd.isoformat()} {hh:02d}:{mm:02d}:{ss:02d}", status,
                           rnd.choice(["现金", "微信", "支付宝"]), member, round(total, 2)))
            for pid, qty, price in basket:
                item_id += 1
                items.append((item_id, order_id, pid, qty, price, round(price * qty, 2)))

    add(f"/* 3. 订单主表：{len(orders)} 单（2026-09-11 ~ 2026-12-09，90 天） */")
    vals = ["({}, '{}', '{}', {}, {}, {}, {:.2f})".format(
        q(oid), dd.isoformat(), ts, q(st), q(pay), q(mem) if mem else "NULL", tot)
        for (oid, dd, ts, st, pay, mem, tot) in orders]
    emit_insert(add, "INSERT INTO dbo.fact_order (order_id, order_date, order_time, order_status, payment_method, member_id, total_amount)", vals, 500)
    add("GO")

    add(f"/* 4. 订单明细：{len(items)} 行 */")
    vals = ["({}, {}, {}, {}, {:.2f}, {:.2f})".format(it, q(o), q(p), qty, up, sub)
            for (it, o, p, qty, up, sub) in items]
    emit_insert(add, "INSERT INTO dbo.fact_order_item (item_id, order_id, product_id, quantity, unit_price, subtotal)", vals, 500)
    add("GO")

    # ---- 4. 每日库存快照 ----
    # 出库只算已支付（退款视为货已退回，不计出库）；每周一补货到 240，库存低于阈值时当天追加补货
    order_rows = {o[0]: o for o in orders}
    item_by_order = {}
    for it in items:
        item_by_order.setdefault(it[1], []).append(it)
    sold = {}
    for oid, its in item_by_order.items():
        o = order_rows[oid]
        if o[3] != "已支付":
            continue
        for it in its:
            key = (o[1], it[2])
            sold[key] = sold.get(key, 0) + it[3]

    snaps = []
    end_qty = {p[0]: 200 for p in PRODUCTS}       # 期初库存
    threshold = {p[0]: max(10, int(p[5] * 6)) for p in PRODUCTS}
    for i in range(DAYS):
        dd = START + timedelta(days=i)
        is_monday = dd.weekday() == 0
        for pid, name, cat, price, unit, lam in PRODUCTS:
            begin = end_qty[pid]
            s = sold.get((dd, pid), 0)
            restock = 0
            if begin - s < threshold[pid] or is_monday:
                target = 240
                restock = max(0, target - (begin - s))
            end = begin - s + restock
            snaps.append((dd, pid, begin, s, restock, end, threshold[pid]))
            end_qty[pid] = end

    add(f"/* 5. 每日库存快照：{len(snaps)} 行（10 商品 × 90 天），满足 期初-销量+补货=期末 */")
    vals = ["('{}', {}, {}, {}, {}, {}, {})".format(s[0].isoformat(), q(s[1]), s[2], s[3], s[4], s[5], s[6])
            for s in snaps]
    emit_insert(add, "INSERT INTO dbo.fact_inventory_snapshot (snap_date, product_id, begin_qty, sold_qty, restock_qty, end_qty, min_threshold)", vals, 500)
    add("GO")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    pay_cnt = sum(1 for o in orders if o[3] == "已支付")
    print(f"写出 {out_path.name}（窗口 {START} ~ {START + timedelta(days=DAYS-1)}，{DAYS} 天）")
    print(f"  订单 {len(orders)} 单（已支付 {pay_cnt} / 已退款 {sum(1 for o in orders if o[3]=='已退款')} / "
          f"已取消 {sum(1 for o in orders if o[3]=='已取消')}）")
    print(f"  明细 {len(items)} 行，销量合计（已支付）{sum(v for (d, p), v in sold.items())} 件")
    print(f"  库存快照 {len(snaps)} 行")
    print(f"  日历 {(date(2027,1,31)-date(2026,1,1)).days + 1} 天，窗口内节假日 "
          f"{len({d for d in holi if START <= d < START + timedelta(days=DAYS)})} 天")


if __name__ == "__main__":
    main()