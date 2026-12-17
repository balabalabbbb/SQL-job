#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
nl2sql.py —— 自然语言问题转 T-SQL 的批量调用脚本（第 14 周实验）

功能
  1. 读取模式上下文（01_模式上下文/schema_context.md）与问题清单（02_问题与提示模板/questions.json）；
  2. 用指定版本的提示模板（prompt_v1.md / prompt_v2.md）逐题拼接完整 prompt；
  3. 通过 provider 拿到模型的原始回答（两种通道，见下）；
  4. 从回答里抽取 ```sql 代码块，按题号落盘为 04_首轮SQL/round1_qNN.sql（或 05_第二轮SQL/）；
  5. 全程写运行日志 run_log.jsonl（时间、模板版本+指纹、模型、参数、原始回答、SQL 指纹）。

两种 provider
  api   : 调用兼容 OpenAI Chat Completions 的服务（需要 base_url / model / api_key）。
  cache : 读取“人工回填”目录 _model_out/roundN/qNN.txt 中保存的模型原始回答。
          适用于本机没有外部 API 凭据时：把同一份 prompt 投给任意对话式大模型，
          把回答原样存成 qNN.txt，再让脚本按同一流程解析、落盘、记账。
          这样两轮生成的 prompt 与解析逻辑完全一致，可随时用 api 通道复跑校验。

用法
  python nl2sql.py --round 1 --provider cache --template v1
  python nl2sql.py --round 2 --provider cache --template v2
  python nl2sql.py --round 1 --provider api --template v1 --dry-run   # 只打印 prompt，不调用

作者：数据库小组  第 14 周
"""

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent          # stage4/week14
CTX_FILE = BASE / "01_模式上下文" / "schema_context.md"
Q_FILE = BASE / "02_问题与提示模板" / "questions.json"
TPL = {"v1": BASE / "02_问题与提示模板" / "prompt_v1.md", "v2": BASE / "02_问题与提示模板" / "prompt_v2.md"}
OUT_DIR = {1: BASE / "04_首轮SQL", 2: BASE / "05_第二轮SQL"}
CACHE_DIR = BASE / "_model_out"
LOG_FILE = BASE / "03_调用脚本" / "run_log.jsonl"
PROMPT_DIR = BASE / "03_调用脚本" / "rendered_prompts"


def load_template(version: str) -> str:
    text = TPL[version].read_text(encoding="utf-8")
    if "## Prompt 正文" in text:
        text = text.split("## Prompt 正文", 1)[1]
        text = text.lstrip("\n").lstrip("-").lstrip("\n")
    return text.strip()


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def build_prompt(template: str, questions) -> str:
    body = "\n".join(f"{q['id']}. {q['question']}" for q in questions)
    if "{{QUESTIONS}}" in template:
        return template.replace("{{QUESTIONS}}", body)
    return template + "\n\n【问题】\n\n" + body


def extract_sql(answer: str) -> str:
    m = re.findall(r"```sql\s*(.*?)```", answer, flags=re.S | re.I)
    if m:
        return m[0].strip()
    m = re.findall(r"```\s*(.*?)```", answer, flags=re.S)
    if m:
        return m[0].strip()
    return answer.strip()


def split_answers(raw_text: str, ids):
    """把一次整包回答按 Q01…Q14 切分；若切不出来则要求逐题回填。"""
    parts = {}
    pattern = re.compile(r"(?:^|\n)\s*(?:#+\s*)?(Q\d{2})[\s\.、:：]", re.I)
    hits = list(pattern.finditer(raw_text))
    if len(hits) < len(ids):
        return None
    for i, h in enumerate(hits):
        qid = h.group(1).upper()
        start = h.end()
        end = hits[i + 1].start() if i + 1 < len(hits) else len(raw_text)
        parts[qid] = raw_text[start:end].strip()
    return parts


def call_api(prompt: str, cfg: dict) -> str:
    import urllib.error
    import urllib.request

    base = cfg["base_url"].rstrip("/")
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": cfg.get("temperature", 0.2),
        "max_tokens": cfg.get("max_tokens", 4096),
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["api_key"]},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=cfg.get("timeout", 120)) as r:
            raw = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {e.code} {e.reason} | 响应体：{body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"无法连接 {base}（{e.reason}）") from e
    except TimeoutError as e:
        raise RuntimeError(f"请求超时（{cfg.get('timeout', 120)}s）") from e
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"响应不是合法 JSON，前 200 字：{raw[:200]}") from e
    return data["choices"][0]["message"]["content"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, choices=[1, 2], required=True)
    ap.add_argument("--provider", choices=["cache", "api"], default="cache")
    ap.add_argument("--template", choices=["v1", "v2"], default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--base-url", default=None,
                    help="覆盖 run_config.json 的 api.base_url，便于指向本地 OpenAI 兼容服务（如 http://127.0.0.1:8791/v1）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out-dir", default=None,
                    help="把生成的 SQL 写到指定目录（如 _replay），避免覆盖第14周留存的证据文件；文件名与默认一致")
    ap.add_argument("--log-path", default=None,
                    help="运行日志落盘位置，默认 03_调用脚本/run_log.jsonl；试跑时指到临时目录可不污染正式日志")
    ap.add_argument("--prompt-dir", default=None,
                    help="渲染后 prompt 的落盘位置，默认 03_调用脚本/rendered_prompts")
    args = ap.parse_args()

    template_name = args.template or ("v1" if args.round == 1 else "v2")
    template = load_template(template_name)
    questions = json.loads(Q_FILE.read_text(encoding="utf-8"))["questions"]

    out_dir = Path(args.out_dir) if args.out_dir else OUT_DIR[args.round]
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt_dir = Path(args.prompt_dir) if args.prompt_dir else PROMPT_DIR
    log_file = Path(args.log_path) if args.log_path else LOG_FILE
    prompt_dir.mkdir(parents=True, exist_ok=True)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    ping = build_prompt(template, questions)
    print(f"[nl2sql] round={args.round} template={template_name} sha={sha(template)} "
          f"questions={len(questions)} prompt_chars={len(ping)}")

    if args.dry_run:
        print("-" * 60)
        print(ping)
        return 0

    cfg = {}
    if args.provider == "api":
        cfg = json.loads((BASE / "03_调用脚本" / "run_config.json").read_text(encoding="utf-8"))["api"]
        if args.base_url:
            cfg["base_url"] = args.base_url
        if args.model:
            cfg["model"] = args.model
        cfg["api_key"] = os.environ.get("NL2SQL_API_KEY", cfg.get("api_key", ""))
        if not cfg["api_key"]:
            print("[nl2sql] 未提供 NL2SQL_API_KEY，api 通道不可用", file=sys.stderr)
            return 2
        if not cfg.get("model"):
            print("[nl2sql] api.model 为空，请在 run_config.json 或用 --model 指定模型名", file=sys.stderr)
            return 2
    model_name = args.model or cfg.get("model") or "local-chat-model(人工回填通道)"

    # 取模型原始回答
    if args.provider == "api":
        try:
            answer_all = call_api(ping, cfg)
        except RuntimeError as e:
            print(f"[nl2sql] 调用失败：{e}", file=sys.stderr)
            print("[nl2sql] 退出码 4；不写入任何 SQL 文件，证据目录保持干净", file=sys.stderr)
            return 4
        answers = split_answers(answer_all, [q["id"] for q in questions]) or {}
        if not answers:
            print("[nl2sql] 回答未能按 QNN 切分，退出码 5", file=sys.stderr)
            return 5
    else:
        answer_all = ""
        answers = {}
        round_dir = CACHE_DIR / f"round{args.round}"
        for q in questions:
            p = round_dir / f"{q['id']}.txt"
            if p.exists():
                answers[q["id"]] = p.read_text(encoding="utf-8")
        if not answers:
            print(f"[nl2sql] 回填目录为空：{round_dir}", file=sys.stderr)
            return 3

    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    written = 0
    with log_file.open("a", encoding="utf-8") as log:
        for q in questions:
            qid = q["id"]
            if qid not in answers:
                print(f"[nl2sql] 缺少 {qid} 的模型回答，跳过")
                continue
            raw = answers[qid]
            sql = extract_sql(raw)
            header = (
                f"-- 第14周 · 第{'一' if args.round == 1 else '二'}轮生成 | {qid} | {q['difficulty']} / {q['type']}\n"
                f"-- 问题：{q['question']}\n"
                f"-- 模板：{template_name}（sha256:{sha(template)}） 模型：{model_name} 生成时间：{stamp}\n"
                f"-- 说明：本文件由 nl2sql.py 自动落盘，未经人工改写；人工修改不覆盖本文件，另记于分析报告“人工修改”列。\n"
            )
            fname = out_dir / f"round{args.round}_{qid.lower()}.sql"
            fname.write_text(header + sql + "\n", encoding="utf-8")

            # 保存渲染后的 prompt，便于复现
            one = build_prompt(template, [q])
            (prompt_dir / f"round{args.round}_{qid.lower()}_prompt.md").write_text(one, encoding="utf-8")

            try:
                rel = str(fname.relative_to(BASE))
            except ValueError:                       # --out-dir 指到 BASE 之外时按绝对路径记
                rel = str(fname)

            log.write(json.dumps({
                "ts": stamp, "round": args.round, "qid": qid, "provider": args.provider,
                "model": model_name, "template": template_name, "template_sha": sha(template),
                "prompt_chars": len(one), "raw_chars": len(raw),
                "sql_sha": sha(sql), "file": rel,
                "has_sql_fence": "```" in raw.lower(),
            }, ensure_ascii=False) + "\n")
            written += 1

    print(f"[nl2sql] 完成：{written}/{len(questions)} 条 SQL 已写入 {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())