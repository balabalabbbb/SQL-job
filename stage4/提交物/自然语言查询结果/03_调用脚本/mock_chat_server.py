#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
mock_chat_server.py —— 本地 OpenAI 兼容桩服务（第 14 周 api 通道验证用）

为什么需要它
  nl2sql.py 的 api 通道要真正跑一遍，需要一台“兼容 /chat/completions 的服务 + 密钥”。
  本机没有外部大模型凭据，因此起一台只监听 127.0.0.1 的桩服务：它按 OpenAI 协议
  收请求、校验 Bearer 头、把 _model_out/roundN/qNN.txt 里已存好的模型回答拼成
  一条完整回答返回。这样验证的是**真实 HTTP 往返**——请求体构造、鉴权头、响应解析、
  QNN 切分、SQL 抽取、日志记账，全都走真链路；只有“生成文字的大脑”换成了回放。

  换成真服务只需把 base_url 指过去并设 NL2SQL_API_KEY，脚本一行不用改。

用法
  set MOCK_ROUND=1
  python mock_chat_server.py --port 8791
  # 另一个终端
  python nl2sql.py --round 1 --provider api --template v1 \
         --base-url http://127.0.0.1:8791/v1 --model mock-replay

环境变量
  MOCK_ROUND   1|2     从哪个回填目录取回答（默认 1）
  MOCK_STATUS  数字    强制返回该 HTTP 状态码（用于验证失败路径）
  MOCK_PORT    端口     命令行 --port 优先
  MOCK_LOG     日志文件 每个请求追加一行 json
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent          # stage4/week14
CACHE = BASE / "_model_out"
QID = re.compile(r"Q(\d{2})")


def log_line(obj: dict) -> None:
    p = os.environ.get("MOCK_LOG")
    if not p:
        return
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n).decode("utf-8") if n else ""
        try:
            req = json.loads(raw)
        except json.JSONDecodeError:
            self._send(400, {"error": {"message": "请求体不是合法 JSON"}})
            return

        round_no = int(os.environ.get("MOCK_ROUND", "1"))
        force = os.environ.get("MOCK_STATUS")
        prompt = "".join(m.get("content", "") for m in req.get("messages", []))
        ids = sorted(set(QID.findall(prompt)))
        auth = self.headers.get("Authorization", "")

        log_line({
            "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
            "path": self.path, "model": req.get("model"),
            "prompt_chars": len(prompt), "qid_count": len(ids),
            "auth_bearer_present": auth.startswith("Bearer ") and len(auth) > 7,
            "forced_status": force,
        })

        if force:
            self._send(int(force), {"error": {"message": f"mock 强制返回 {force}"}})
            return
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self._send(404, {"error": {"message": "未知路径 " + self.path}})
            return

        parts = []
        for i in ids:
            p = CACHE / f"round{round_no}" / f"Q{i}.txt"
            if p.exists():
                parts.append(f"Q{i}：\n{p.read_text(encoding='utf-8').strip()}")
        if not parts:
            self._send(500, {"error": {"message": "回填目录里没有对应回答"}})
            return

        self._send(200, {
            "id": "chatcmpl-mock", "object": "chat.completion",
            "created": int(datetime.now().timestamp()),
            "model": req.get("model") or "mock-replay",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "\n\n".join(parts)}}],
            "usage": {"prompt_tokens": len(prompt), "completion_tokens": sum(len(x) for x in parts)},
        })

    def log_message(self, fmt, *a):  # 静音默认访问日志
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("MOCK_PORT", "8791")))
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"[mock] listening http://{args.host}:{args.port}/v1/chat/completions "
          f"round={os.environ.get('MOCK_ROUND', '1')}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())