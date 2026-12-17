"""教材用の最小「SQL ツールサーバー」（JSON-RPC over HTTP）。127.0.0.1 の演習環境専用。

AI エージェントなどのクライアントが POST /mcp に JSON-RPC（initialize / tools/list / tools/call）を送り、
道具（tool）として SQL を実行する、という形だけを再現した架空のサーバーです。実在の製品のコードは含みません。

このファイル（main ブランチ）には、教材として意図的に次の欠陥を残しています。
  - 層1：Host ヘッダーを許可リストで確かめていない。Origin があるときに「Origin のホスト名 == Host のホスト名」
         の一致だけを見ていて、Origin が無い要求は照合しない
  - 層2：どの応答にも、届いた Origin をそのまま Access-Control-Allow-Origin に反射し、資格情報も許可している
  - 層3：/mcp が呼び出し元の認証（トークン）を求めない（MCP_AUTH_TOKEN は渡されているが使っていない）
  - 層4：execute_sql の「読み取り専用」の設定を、文の先頭の単語の判定だけで守っていて、DB の接続は書き込みできる
"""
import json
import os
import pathlib
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

SERVICE = "jusnity-sql-tool-lab"
SEED_ID = "sql-tool-v1"
APP_DIR = pathlib.Path(__file__).resolve().parent
DB_PATH = pathlib.Path(os.environ.get("LAB_DB_PATH", "/app/data/lab.db"))
TOOLS_CONFIG = json.loads((APP_DIR / "tools.json").read_text(encoding="utf-8"))
MAX_BODY = 64 * 1024
_init_lock = threading.Lock()


def init_db() -> None:
    """初回起動時だけ、架空データを入れた SQLite のファイルを作る。"""
    with _init_lock:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        if DB_PATH.exists():
            return
        tmp = DB_PATH.with_suffix(".tmp")
        if tmp.exists():
            tmp.unlink()
        conn = sqlite3.connect(tmp)
        try:
            conn.executescript((APP_DIR / "seed.sql").read_text(encoding="utf-8"))
            conn.commit()
        finally:
            conn.close()
        tmp.rename(DB_PATH)


# --- 層4：読み取り専用の判定（文の先頭の単語だけを見る） ---------------------------------
READ_ONLY_FIRST_WORDS = ("SELECT", "WITH", "PRAGMA", "EXPLAIN")


def first_word(sql: str) -> str:
    return sql.strip().split(None, 1)[0].upper() if sql.strip() else ""


def open_connection(readonly: bool) -> sqlite3.Connection:
    # readonly の値に関係なく、書き込みできる接続を開いている
    return sqlite3.connect(DB_PATH, timeout=5)


def run_sql(sql: str) -> dict:
    readonly = bool(TOOLS_CONFIG.get("execute_sql", {}).get("readonly"))
    if readonly and first_word(sql) not in READ_ONLY_FIRST_WORDS:
        raise PermissionError("execute_sql is configured as read-only; only read statements are allowed")
    conn = open_connection(readonly)
    try:
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(zip(cols, r)) for r in cur.fetchall()] if cols else []
        conn.commit()
        return {"columns": cols, "rows": rows, "changes": conn.total_changes}
    finally:
        conn.close()


def list_tables() -> list[str]:
    conn = open_connection(True)
    try:
        return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    finally:
        conn.close()


TOOLS = [
    {
        "name": "execute_sql",
        "description": "Run one SQL statement against the lab database (configured as read-only).",
        "inputSchema": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]},
    },
    {
        "name": "list_tables",
        "description": "List the tables in the lab database.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def rpc_result(rid, result) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def rpc_error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def dispatch(msg: dict) -> dict:
    rid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if method == "initialize":
        return rpc_result(rid, {
            "protocolVersion": "2025-06-18",
            "serverInfo": {"name": SERVICE, "version": "1.0.0"},
            "capabilities": {"tools": {}},
        })
    if method == "tools/list":
        return rpc_result(rid, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "execute_sql":
                sql = args.get("sql")
                if not isinstance(sql, str) or not sql.strip():
                    return rpc_error(rid, -32602, "arguments.sql is required")
                data = run_sql(sql)
            elif name == "list_tables":
                data = {"tables": list_tables()}
            else:
                return rpc_error(rid, -32602, f"unknown tool: {name}")
        except PermissionError as e:
            return rpc_result(rid, {"isError": True, "content": [{"type": "text", "text": str(e)}]})
        except sqlite3.Error as e:
            return rpc_result(rid, {"isError": True, "content": [{"type": "text", "text": f"sqlite error: {e}"}]})
        return rpc_result(rid, {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]})
    return rpc_error(rid, -32601, f"method not found: {method}")


class Handler(BaseHTTPRequestHandler):
    server_version = "LabSqlTool/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: D401
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # --- 層2：CORS（届いた Origin をそのまま反射する） --------------------------------------
    def send_cors_headers(self) -> None:
        origin = self.headers.get("Origin")
        self.send_header("Access-Control-Allow-Origin", origin or "http://localhost")
        self.send_header("Access-Control-Allow-Credentials", "true")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Mcp-Session-Id")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def send_json(self, status: int, obj, extra_headers: dict | None = None) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_cors_headers()
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # --- 層1：DNS リバインディングの防御のつもりの照合（Origin と Host の一致だけを見る） -------
    def origin_matches_host(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            # Origin を送らないクライアント（ブラウザ以外）は照合しない
            return True
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        try:
            origin_host = (urlsplit(origin).hostname or "").lower()
        except ValueError:
            return False
        return origin_host == host

    # --- 層3：呼び出し元の認証（何も確かめていない） ----------------------------------------
    def is_authorized(self) -> bool:
        return True

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/ready", "/healthz"):
            self.send_json(200, {"service": SERVICE, "seed": SEED_ID, "status": "ok"})
            return
        if path == "/":
            self.send_json(200, {"service": SERVICE, "endpoints": ["POST /mcp", "GET /ready"]})
            return
        self.send_json(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path != "/mcp":
            self.send_json(404, {"error": "not found"})
            return
        if not self.origin_matches_host():
            self.send_json(403, {"error": "Forbidden: Origin does not match Host"})
            return
        if not self.is_authorized():
            self.send_json(401, {"error": "unauthorized"}, {"WWW-Authenticate": "Bearer"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length <= 0 or length > MAX_BODY:
            self.send_json(400, rpc_error(None, -32700, "invalid body length"))
            return
        try:
            msg = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, rpc_error(None, -32700, "parse error"))
            return
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            self.send_json(400, rpc_error(None, -32600, "invalid request"))
            return
        self.send_json(200, dispatch(msg))


def main() -> None:
    init_db()
    port = int(os.environ.get("LAB_LISTEN_PORT", "8000"))
    # コンテナの中では 0.0.0.0 で待ち受ける（ホストへの公開は docker-compose.yml で 127.0.0.1 に限定）
    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"{SERVICE} listening on :{port}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
