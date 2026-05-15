"""Minimal JSON-RPC 2.0 client for `onchainos mcp` over stdio."""
from __future__ import annotations

import json
import queue
import subprocess
import threading
from typing import Any


class MCPError(RuntimeError):
    pass


class MCPClient:
    def __init__(self, command: str = "onchainos", args: tuple[str, ...] = ("mcp",)):
        self._proc = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._next_id = 0
        self._stderr: "queue.Queue[str]" = queue.Queue()
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        self._initialize()

    def _drain_stderr(self) -> None:
        assert self._proc.stderr is not None
        for line in self._proc.stderr:
            self._stderr.put(line)

    def _send(self, payload: dict) -> None:
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()

    def _read(self) -> dict:
        assert self._proc.stdout is not None
        line = self._proc.stdout.readline()
        if not line:
            raise MCPError("MCP subprocess closed unexpectedly")
        return json.loads(line)

    def _request(self, method: str, params: dict | None = None) -> Any:
        self._next_id += 1
        rid = self._next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        resp = self._read()
        if "error" in resp:
            raise MCPError(f"{method} failed: {resp['error']}")
        return resp.get("result")

    def _notify(self, method: str, params: dict | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def _initialize(self) -> None:
        self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "defi-bench", "version": "0.1"},
            },
        )
        self._notify("notifications/initialized")

    def list_tools(self) -> list[dict]:
        return self._request("tools/list").get("tools", [])

    def call(self, name: str, arguments: dict) -> Any:
        return self._request("tools/call", {"name": name, "arguments": arguments})

    def close(self) -> None:
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()

    def __enter__(self) -> "MCPClient":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()
