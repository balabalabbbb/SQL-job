# -*- coding: utf-8 -*-
"""批量执行某一轮的 14 条 SQL，记录退出码、返回行数与完整输出。

用法（在任意目录执行都可以，路径由脚本自身位置推导）：
    python run_sql_round.py 1
    python run_sql_round.py 2

脚本位置约定：本文件放在 <第14周目录>/06_结果与分析/ 或 <自然语言查询结果>/03_调用脚本/，
两种布局都能自动找到 04_首轮SQL / 05_第二轮SQL / 06_结果与分析。
可用 --base 显式指定第 14 周（或“自然语言查询结果”）目录。
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SQLCMD_DEFAULT = r"C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"


def resolve_base(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    here = Path(__file__).resolve().parent
    for cand in (here.parent, here.parent.parent):
        if (cand / "04_首轮SQL").is_dir():
            return cand
    raise SystemExit("找不到 04_首轮SQL 目录，请用 --base 指定第14周目录")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("round", type=int, choices=[1, 2])
    ap.add_argument("--base", default=None, help="第14周目录（含 04_首轮SQL / 05_第二轮SQL）")
    ap.add_argument("--out", default=None, help="输出文件路径；默认 06_结果与分析/执行结果_roundN.txt")
    ap.add_argument("--overwrite", action="store_true",
                    help="覆盖已存在的证据文件；默认另存为 *_重跑.txt，保护第14周留存结果")
    args = ap.parse_args()
    round_no = args.round

    base = resolve_base(args.base)
    sqlcmd = shutil.which("sqlcmd") or SQLCMD_DEFAULT
    if not Path(sqlcmd).exists():
        raise SystemExit("找不到 sqlcmd，请把 SQLCMD.EXE 加入 PATH 或用 -S/-i 手工执行")
    tmp_dir = Path(tempfile.mkdtemp(prefix="week14_sql_"))
    src_dir = base / ("04_首轮SQL" if round_no == 1 else "05_第二轮SQL")
    out_dir = base / "06_结果与分析"
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.out:
        out_file = Path(args.out)
    else:
        out_file = out_dir / f"执行结果_round{round_no}.txt"
        if out_file.exists() and not args.overwrite:
            out_file = out_dir / f"执行结果_round{round_no}_重跑.txt"
            print(f"[提示] {out_dir.name}/执行结果_round{round_no}.txt 已存在（第14周证据），"
                  f"本次另存为 {out_file.name}；如需覆盖请加 --overwrite")
    if not src_dir.is_dir():
        raise SystemExit(f"缺少目录：{src_dir}")

    lines, summary = [], []
    for f in sorted(src_dir.glob(f"round{round_no}_q*.sql")):
        qid = f.stem.split("_")[-1].upper()
        tmp = tmp_dir / f"{qid}.sql"
        # sqlcmd 对 UTF-8 BOM 更稳，输出仍按 UTF-8 读回
        tmp.write_text(f.read_text(encoding="utf-8"), encoding="utf-8-sig")
        r = subprocess.run([sqlcmd, "-S", r"localhost\SQLEXPRESS", "-E", "-d", "retail_store",
                            "-i", str(tmp), "-W", "-s", "|", "-f", "65001"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        rows = re.findall(r"\((\d+) (?:行受影响|rows affected)\)", out)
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
    print(f"写出 {out_file}，可执行 {ok}/{len(summary)}")
    for qid, rc, nr, st in summary:
        print(f"  {qid}  exit={rc}  rows={nr}  {st}")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())