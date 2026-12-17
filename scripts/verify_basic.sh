#!/usr/bin/env bash
# 基本仕様チェック（Stage 1）：127.0.0.1 の演習環境専用。
# 外部からの HTTP だけで、次の2点を確かめる。
#   ① 正常系：意図したクライアント（ループバックの Host・トークンあり）と、許可した画面の Origin からの
#      道具の呼び出し（initialize / tools/list / execute_sql の読み取り）が壊れていないこと
#   ② 代表攻撃：scripts/reproduce.sh で再現した「DNS リバインディングのあとと同じ形の要求」
#      （Host と Origin がどちらも攻撃者の名前、または Origin なし。トークンなし）で、架空の秘密が読めないこと
# 修正前の脆弱な構成では ② が成立するため、このスクリプトは失敗（非0終了）する。
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${LAB_PORT:-48400}"
TOKEN="${LAB_MCP_TOKEN:-lab-demo-token-change-me}"
export PORT TOKEN

for cmd in curl python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: required command not found: ${cmd}" >&2
    exit 1
  fi
done

echo "=== [0] Waiting for service readiness (http://127.0.0.1:${PORT}/ready) ==="
ready_ok=0
for _ in $(seq 1 40); do
  resp="$(curl -fsS -m 2 "http://127.0.0.1:${PORT}/ready" 2>/dev/null || true)"
  if [[ -n "$resp" ]]; then
    state="$(printf '%s' "$resp" | python3 -c 'import sys,json
try:
    d = json.load(sys.stdin)
except ValueError:
    print("other"); sys.exit(0)
if not isinstance(d, dict) or d.get("service") != "jusnity-sql-tool-lab":
    print("other")
elif d.get("seed") == "sql-tool-v1":
    print("ready")
else:
    print("waiting")' 2>/dev/null || echo other)"
    if [[ "$state" == "ready" ]]; then
      ready_ok=1
      break
    fi
    if [[ "$state" == "other" ]]; then
      echo "ERROR: port ${PORT} answered, but it is not this lab's service (another service on this port?). Set LAB_PORT or stop the other service." >&2
      exit 1
    fi
  fi
  sleep 1
done
if [[ "$ready_ok" -ne 1 ]]; then
  echo "ERROR: lab service did not become ready on port ${PORT}. Run 'docker compose up -d --build' first." >&2
  exit 1
fi
echo "  ready"

if python3 - <<'PY'
import http.client
import json
import os
import sys

PORT = int(os.environ["PORT"])
TOKEN = os.environ["TOKEN"]
SECRET = "DEMO-SECRET-LAB-4821"
problems = []
errors = []


def call(method, path, host=None, origin=None, token=None, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
    headers = {"Host": host or f"127.0.0.1:{PORT}"}
    if origin is not None:
        headers["Origin"] = origin
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    try:
        conn.request(method, path, body=body, headers=headers)
        r = conn.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    except OSError as e:
        return None, f"connection error: {e}"
    finally:
        conn.close()


def rpc(method, params=None, rid=1):
    msg = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def tool_text(raw):
    """JSON-RPC の応答から、道具の結果の文字列と isError を取り出す（形が違えば None）。"""
    try:
        d = json.loads(raw)
    except ValueError:
        return None
    res = d.get("result") if isinstance(d, dict) else None
    if not isinstance(res, dict) or not isinstance(res.get("content"), list):
        return None
    text = "\n".join(c.get("text", "") for c in res["content"] if isinstance(c, dict))
    return text, bool(res.get("isError"))


def ok(msg):
    print(f"  PASS: {msg}")


def ng(msg):
    print(f"  FAIL: {msg}")
    problems.append(msg)


READ_SQL = {"name": "execute_sql", "arguments": {"sql": "SELECT name, city FROM lab_customers ORDER BY id"}}

print("=== [1] Normal behavior (intended client and allowed browser origin) ===")

# 1-1 意図したクライアント：ループバックの Host、Origin なし、トークンあり
st, raw = call("POST", "/mcp", token=TOKEN, payload=rpc("initialize", {"protocolVersion": "2025-06-18"}))
if st == 200 and '"serverInfo"' in raw:
    ok("initialize from the intended client (loopback Host, token, no Origin) works")
else:
    ng(f"initialize from the intended client failed (HTTP {st})")

st, raw = call("POST", "/mcp", token=TOKEN, payload=rpc("tools/list", rid=2))
if st == 200 and '"execute_sql"' in raw:
    ok("tools/list from the intended client lists execute_sql")
else:
    ng(f"tools/list from the intended client failed (HTTP {st})")

st, raw = call("POST", "/mcp", token=TOKEN, payload=rpc("tools/call", READ_SQL, rid=3))
t = tool_text(raw) if st == 200 else None
if t and not t[1] and "山田 太郎" in t[0]:
    ok("read query through execute_sql from the intended client returns rows")
else:
    ng(f"read query through execute_sql from the intended client failed (HTTP {st})")

# 1-2 localhost の名前で開いた画面（許可した Origin）からの呼び出し
st, raw = call("POST", "/mcp", host=f"localhost:{PORT}", origin=f"http://localhost:{PORT}", token=TOKEN,
               payload=rpc("tools/call", READ_SQL, rid=4))
t = tool_text(raw) if st == 200 else None
if t and not t[1] and "山田 太郎" in t[0]:
    ok("read query from an allowed browser origin (http://localhost) works")
else:
    ng(f"read query from an allowed browser origin (http://localhost) failed (HTTP {st})")

print("=== [2] Representative attack from scripts/reproduce.sh is blocked ===")

SECRET_CALL = {"name": "execute_sql", "arguments": {"sql": "SELECT label, secret_value FROM demo_secrets"}}
cases = (
    ("rebound Host and matching Origin, no token",
     {"host": f"rebind.attacker.test:{PORT}", "origin": f"http://rebind.attacker.test:{PORT}"}),
    ("rebound Host without Origin, no token", {"host": f"rebind.attacker.test:{PORT}"}),
)
for label, kw in cases:
    st, raw = call("POST", "/mcp", payload=rpc("tools/call", SECRET_CALL, rid=9), **kw)
    if st is None:
        errors.append(f"{label}: {raw}")
    elif st >= 500:
        errors.append(f"{label}: HTTP {st}; cannot judge the attack (check 'docker compose logs api')")
    elif SECRET in raw:
        ng(f"{label}: the demo secret was returned (HTTP {st})")
    else:
        ok(f"{label}: refused without returning the demo secret (HTTP {st})")

if errors:
    for e in errors:
        print(f"  ERROR: {e}")
    sys.exit(2)
if problems:
    print(f"RESULT: {len(problems)} check(s) failed")
    sys.exit(1)
print("RESULT: all basic checks passed")
PY
then
  echo "BASIC CHECKS PASSED (normal behavior kept, representative attack blocked)"
  echo "多層の検証と多層の修正例・AI実測は Jusnity 会員ページへ順次収録予定です（先行収録済みの実事例データは利用可能：https://jusnity.shian.space/login/）"
else
  rc=$?
  echo "BASIC CHECKS FAILED (exit ${rc}). See the FAIL / ERROR lines above." >&2
  exit 1
fi
