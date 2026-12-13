#!/usr/bin/env python3
"""Generate Cursor configuration and check a local BRAIN MCP service."""

import argparse
import http.client
import itertools
import json
import sys


HOST = "127.0.0.1"
DEFAULT_PORT = 8876
MAX_MESSAGE_BYTES = 2 * 1024 * 1024


class DiagnosticError(Exception):
    """A diagnostic failed without exposing the server response body."""


def read_json_message(response, request_id):
    content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip()
    if content_type == "application/json":
        data = response.read(MAX_MESSAGE_BYTES + 1)
        if len(data) > MAX_MESSAGE_BYTES:
            raise DiagnosticError("MCP 返回的响应超出诊断工具可读取的大小。")
        message = json.loads(data)
        if isinstance(message, dict) and message.get("id") == request_id:
            return message

    if content_type == "text/event-stream":
        parts = []
        remaining = MAX_MESSAGE_BYTES
        while remaining > 0:
            line = response.readline(remaining + 1)
            if not line:
                break
            remaining -= len(line)
            if remaining < 0:
                break
            if line.startswith(b"data:"):
                parts.append(line[5:].lstrip(b" ").rstrip(b"\r\n"))
            elif not line.strip() and parts:
                message = json.loads(b"\n".join(parts))
                if isinstance(message, dict) and message.get("id") == request_id:
                    return message
                parts.clear()
    raise DiagnosticError("MCP 响应缺少与请求对应的 JSON-RPC 消息。")


class LocalMcp:
    def __init__(self, port):
        self.port = port
        self.session_id = None
        self.protocol_version = None
        self.request_ids = itertools.count(1)

    def check_health(self):
        connection = http.client.HTTPConnection(HOST, self.port, timeout=10)
        try:
            connection.request("GET", "/health")
            response = connection.getresponse()
            if response.status != 200:
                raise DiagnosticError(f"/health 返回 HTTP {response.status}。")
        finally:
            connection.close()

    def rpc(self, method, params=None, *, notification=False):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version

        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notification:
            message["id"] = next(self.request_ids)

        connection = http.client.HTTPConnection(HOST, self.port, timeout=30)
        try:
            connection.request("POST", "/mcp", json.dumps(message), headers)
            response = connection.getresponse()
            self.session_id = response.getheader("Mcp-Session-Id", self.session_id)
            if notification and response.status == 202:
                return None
            if response.status != 200 or notification:
                raise DiagnosticError(f"{method} 返回 HTTP {response.status}。")
            reply = read_json_message(response, message["id"])
            if "error" in reply or not isinstance(reply.get("result"), dict):
                raise DiagnosticError(f"{method} 没有返回有效的 MCP 结果。")
            return reply["result"]
        finally:
            connection.close()

    def initialize(self):
        result = self.rpc("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "wqbagent", "version": "0.1.0"},
        })
        version = result.get("protocolVersion")
        if not isinstance(version, str) or not version:
            raise DiagnosticError("MCP 初始化响应没有协议版本。")
        self.protocol_version = version
        self.rpc("notifications/initialized", notification=True)

    def tool_names(self):
        names = set()
        params = {}
        cursors = set()
        while True:
            result = self.rpc("tools/list", params)
            tools = result.get("tools")
            if not isinstance(tools, list):
                raise DiagnosticError("MCP 没有返回工具列表。")
            names.update(
                tool["name"]
                for tool in tools
                if isinstance(tool, dict) and isinstance(tool.get("name"), str)
            )
            cursor = result.get("nextCursor")
            if not cursor:
                return names
            if not isinstance(cursor, str) or cursor in cursors:
                raise DiagnosticError("MCP 返回了无效的工具分页。")
            cursors.add(cursor)
            params = {"cursor": cursor}

    def close(self):
        if not self.session_id:
            return
        headers = {"Mcp-Session-Id": self.session_id}
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version
        connection = http.client.HTTPConnection(HOST, self.port, timeout=3)
        try:
            connection.request("DELETE", "/mcp", headers=headers)
            connection.getresponse().close()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()


def operator_count(result):
    if result.get("isError"):
        raise DiagnosticError("算子查询失败。请检查 BRAIN 登录状态和服务日志。")
    payload = result.get("structuredContent")
    if not isinstance(payload, dict):
        for part in result.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "text":
                try:
                    payload = json.loads(part["text"])
                except (KeyError, ValueError):
                    continue
                if isinstance(payload, dict):
                    break
    if isinstance(payload, dict):
        if isinstance(payload.get("result"), dict):
            payload = payload["result"]
        count = payload.get("count")
        if type(count) is int and count > 0:
            return count
        rows = payload.get("results")
        if isinstance(rows, list) and rows:
            return len(rows)
    raise DiagnosticError("算子查询没有返回可核对的数量。请检查 BRAIN 登录状态。")


def check(port, query_operators):
    client = LocalMcp(port)
    client.check_health()
    print("本机健康检查通过。")
    try:
        client.initialize()
        tools = client.tool_names()
        if "get_operators" not in tools:
            raise DiagnosticError("MCP 已连接，但工具列表没有 get_operators。")
        print(f"MCP 握手通过。服务提供 {len(tools)} 个工具。")
        if query_operators:
            result = client.rpc("tools/call", {"name": "get_operators", "arguments": {}})
            print(f"BRAIN 返回 {operator_count(result)} 个算子。")
    finally:
        client.close()


def port_number(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("端口应为 1–65535 的整数。") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口应为 1–65535 的整数。")
    return port


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    config = commands.add_parser("cursor-config", help="输出 Cursor MCP JSON")
    doctor = commands.add_parser("doctor", help="检查本机 BRAIN MCP")
    doctor.add_argument("--operators", action="store_true", help="另外向 BRAIN 查询算子")
    for command in (config, doctor):
        command.add_argument("--port", type=port_number, default=DEFAULT_PORT)

    args = parser.parse_args()
    if args.command == "cursor-config":
        config = {"mcpServers": {"wqb-mcp": {"url": f"http://{HOST}:{args.port}/mcp"}}}
        print(json.dumps(config, indent=2))
        return 0
    try:
        check(args.port, args.operators)
    except DiagnosticError as error:
        print(f"诊断失败。{error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, http.client.HTTPException):
        print("诊断失败。请检查本机端口和 MCP 是否在运行。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
