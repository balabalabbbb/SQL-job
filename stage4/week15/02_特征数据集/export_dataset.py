# -*- coding: utf-8 -*-
"""把 dbo.feature_dataset 导出成 CSV（完整数据集 + 训练集 + 测试集）

用法（在 02_特征数据集 目录下）：
    python export_dataset.py

产物写到 ../03_数据文件/：
    feature_dataset.csv   900 行（10 商品 × 90 天）
    train.csv             760 行（2026-09-11 ~ 2026-11-25，76 天）
    test.csv              140 行（2026-11-26 ~ 2026-12-09，14 天）

CSV 用 utf-8-sig（带 BOM），Excel 直接双击打开不乱码；空值写成空单元格，
不写 "NULL" 字样，避免被当成字符串。
"""
import argparse
import csv
import os
import subprocess
import sys
from pathlib import Path

SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
if not os.path.exists(SQLCMD):      # 非 Windows 或未装 ODBC 客户端时退回 PATH 里的 sqlcmd
    SQLCMD = "sqlcmd"
INSTANCE = r"localhost\SQLEXPRESS"
DB = "retail_ml"

HERE = Path(__file__).resolve().parent
_ap = argparse.ArgumentParser(description="导出 dbo.feature_dataset 为 CSV")
_ap.add_argument("--out-dir", default=str(HERE.parent / "03_数据文件"),
                 help="输出目录；默认 ../03_数据文件，v2 数据集可用 --out-dir ../03_数据文件/v2")
_args = _ap.parse_args()
OUT = Path(_args.out_dir)
OUT.mkdir(parents=True, exist_ok=True)

COLS = ["product_id", "product_name", "category_name", "sale_price", "cal_date", "day_index",
        "day_of_week", "dow_name", "is_weekend", "is_holiday", "holiday_name", "is_promo",
        "promo_name", "qty", "amount", "order_cnt", "end_qty", "min_threshold",
        "qty_lag1", "qty_lag7", "qty_ma7", "split_flag"]

QUERY = "SET NOCOUNT ON; SELECT " + ", ".join(COLS) + \
        " FROM dbo.feature_dataset ORDER BY product_id, cal_date;"


def fetch():
    r = subprocess.run([SQLCMD, "-S", INSTANCE, "-E", "-d", DB, "-W", "-s", "|", "-h", "-1",
                        "-f", "65001", "-Q", QUERY],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or "消息" in (r.stdout or "")[:200]:
        print(r.stdout)
        print(r.stderr)
        sys.exit("sqlcmd 执行失败")
    rows = []
    for line in (r.stdout or "").splitlines():
        line = line.rstrip("\r")
        if not line.strip() or set(line.strip()) <= {"-", " "}:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != len(COLS):
            print("列数不符，跳过：", line[:80])
            continue
        rows.append(dict(zip(COLS, parts)))
    return rows


def dump(rows, name):
    path = OUT / name
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if v == "NULL" else v) for k, v in r.items()})
    dates = sorted({r["cal_date"] for r in rows})
    print(f"  {name}: {len(rows)} 行, {len({r['product_id'] for r in rows})} 商品, "
          f"{len(dates)} 天 ({dates[0]} ~ {dates[-1]})")
    return path


def main():
    rows = fetch()
    print(f"从 {DB}.dbo.feature_dataset 读到 {len(rows)} 行")
    dump(rows, "feature_dataset.csv")
    dump([r for r in rows if r["split_flag"] == "train"], "train.csv")
    dump([r for r in rows if r["split_flag"] == "test"], "test.csv")


if __name__ == "__main__":
    main()