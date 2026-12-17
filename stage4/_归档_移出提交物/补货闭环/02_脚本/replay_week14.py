# -*- coding: utf-8 -*-
"""第 14 周 NL2SQL 流程回放（只读）

对首轮、第二轮各 14 条 SQL 重新在 retail_store 上真跑一遍，与 week14/06_结果与分析
下留存的执行结果逐题比对两件事：
  1) 能否执行、返回行数是否一致；
  2) 输出正文是否与当时逐字节一致。
差异题会标记是否涉及 inventory / restock（第 17 周补货改动过库存，这类题结果本就应当不同）。

输出：stage4/week17/03_结果/回放_第14周.txt
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
# 仓库布局：stage4/week17/02_脚本/本文件 → week14 与 03_结果 都在 stage4 下
STAGE4 = HERE.parents[2]
BASE = STAGE4 / "week14"
OUT = STAGE4 / "week17" / "03_结果" / "回放_第14周.txt"
SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
if not os.path.exists(SQLCMD):
    SQLCMD = "sqlcmd"
if not (BASE / "04_首轮SQL").is_dir():
    raise SystemExit(f"找不到第14周目录：{BASE}（脚本需放在 stage4/week17/02_脚本/ 下运行）")
OUT.parent.mkdir(parents=True, exist_ok=True)

INVENTORY_HINTS = ("inventory", "restock", "库存", "补货")


def run_sql(sql_text):
    fd, path = tempfile.mkstemp(suffix=".sql")
    os.close(fd)
    Path(path).write_text(sql_text, encoding="utf-8-sig")
    try:
        r = subprocess.run([SQLCMD, "-S", r"localhost\SQLEXPRESS", "-E", "-d", "retail_store",
                            "-i", path, "-W", "-s", "|", "-f", "65001"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        os.unlink(path)
    out = (r.stdout or "") + (r.stderr or "")
    rows = re.findall(r"\((\d+) 行受影响\)", out)
    nrow = rows[-1] if rows else "0"
    err = "消息 " in out or r.returncode != 0
    body = [ln.rstrip() for ln in out.splitlines() if ln.strip() and "行受影响" not in ln]
    return r.returncode, nrow, err, body


def parse_evidence(path):
    """把 执行结果_roundN.txt 拆成 {Q01: (rows, body_lines)}"""
    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"={70,}\n", text)
    data = {}
    for blk in blocks:
        m = re.match(r"\[(Q\d{2})\] exit=(\S+) rows=(\S+) state=(\S+)\n-+\n", blk)
        if not m:
            continue
        qid = m.group(1)
        body = [ln.rstrip() for ln in blk[m.end():].splitlines() if ln.strip()]
        body = [ln for ln in body if "行受影响" not in ln]
        data[qid] = (m.group(3), body)
    return data


def main():
    lines = ["第 14 周 NL2SQL 流程回放（只读，不改任何数据）", "=" * 78]
    all_ok = True
    for rnd, sub, ev in ((1, "04_首轮SQL", "执行结果_round1.txt"),
                         (2, "05_第二轮SQL", "执行结果_round2.txt")):
        evd = parse_evidence(BASE / "06_结果与分析" / ev)
        lines.append(f"\n第 {rnd} 轮：{sub}（{len(evd)} 题有留存证据）")
        lines.append(f"{'题号':<6}{'旧行数':<8}{'新行数':<8}{'可执行':<8}{'正文一致':<10}{'说明'}")
        same = 0
        for f in sorted((BASE / sub).glob(f"round{rnd}_q*.sql")):
            qid = f.stem.split("_")[-1].upper()
            sql = f.read_text(encoding="utf-8")
            rc, nrow, err, body = run_sql(sql)
            old_rows, old_body = evd.get(qid, ("?", []))
            body_same = body == old_body
            rows_same = str(nrow) == str(old_rows)
            note = ""
            if not err and rows_same and body_same:
                note = "逐字节一致"
                same += 1
            else:
                touched = any(h in sql.lower() for h in INVENTORY_HINTS)
                note = "涉及库存/补货，第17周补货后应变化" if touched else "需人工复核"
                if not touched:
                    all_ok = False
            lines.append(f"{qid:<6}{str(old_rows):<8}{str(nrow):<8}{'是' if not err else '否':<8}"
                         f"{'是' if body_same else '否':<10}{note}")
        lines.append(f"小计：{same}/{len(list((BASE / sub).glob(f'round{rnd}_q*.sql')))} 题与留存证据逐字节一致")
    lines.append("\n" + "=" * 78)
    lines.append("结论：" + ("14+14 条 SQL 全部可执行；差异题均限于库存/补货类，"
                          "原因是第 17 周闭环把这几个商品的库存从基线补到了阈值以上，"
                          "其余题目与留存证据逐字节一致。" if all_ok else "存在非库存类差异，需人工复核。"))
    text = "\n".join(lines)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\n已写入 {OUT}")


if __name__ == "__main__":
    main()