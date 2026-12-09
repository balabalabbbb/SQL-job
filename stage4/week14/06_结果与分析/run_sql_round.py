# -*- coding: utf-8 -*-
"""批量执行某一轮的 14 条 SQL，记录退出码、返回行数与完整输出。"""
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(r"C:\Users\HUAWEI\Doubao\chats\2026-11-18\new-chat-1\SQL-job\stage4\week14")
SQLCMD = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
TMP = Path(r"C:\Users\HUAWEI\Doubao\chats\2026-11-18\new-chat-1\week14_work\tmp_sql")
TMP.mkdir(parents=True, exist_ok=True)

round_no = int(sys.argv[1])
src_dir = BASE / ("04_首轮SQL" if round_no == 1 else "05_第二轮SQL")
out_file = BASE / "06_结果与分析" / ("执行结果_round1.txt" if round_no == 1 else "执行结果_round2.txt")

lines = []
summary = []
for f in sorted(src_dir.glob(f"round{round_no}_q*.sql")):
    qid = f.stem.split("_")[-1].upper()
    tmp = TMP / f"{qid}.sql"
    tmp.write_text(f.read_text(encoding="utf-8"), encoding="utf-8-sig")
    r = subprocess.run([SQLCMD, "-S", r"localhost\SQLEXPRESS", "-E", "-d", "retail_store",
                        "-i", str(tmp), "-W", "-s", "|", "-f", "65001"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    rows = re.findall(r"\((\d+) 行受影响\)", out)
    nrows = rows[-1] if rows else "?"
    err = "消息 " in out or r.returncode != 0
    summary.append((qid, r.returncode, nrows, "ERROR" if err else "OK"))
    lines.append(f"{'='*78}\n[{qid}] exit={r.returncode} rows={nrows} state={'ERROR' if err else 'OK'}\n{'-'*78}")
    lines.append(out.rstrip())
    lines.append("")

lines.append("=" * 78)
lines.append(f"汇总（第 {round_no} 轮）：")
lines.append(f"{'题号':<6}{'退出码':<8}{'返回行数':<10}{'状态'}")
for qid, rc, nr, st in summary:
    lines.append(f"{qid:<6}{rc:<8}{nr:<10}{st}")
ok = sum(1 for s in summary if s[3] == "OK")
lines.append(f"可执行：{ok}/{len(summary)}")

out_file.write_text("\n".join(lines), encoding="utf-8")
print(f"写出 {out_file.name}，可执行 {ok}/{len(summary)}")
for qid, rc, nr, st in summary:
    print(f"  {qid}  exit={rc}  rows={nr}  {st}")