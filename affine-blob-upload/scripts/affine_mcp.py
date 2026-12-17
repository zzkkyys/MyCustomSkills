#!/usr/bin/env python3
"""
Minimal MCP stdio client for driving the affine-mcp server from Python.

Why this exists
---------------
`upload_blob` takes file bytes as a base64 string in its tool arguments. When an
agent calls it directly, the agent must GENERATE that base64 as model output
tokens, which is both expensive and hard-capped: files above roughly 50-70 KB
exceed a single response and the call is truncated before it is ever sent.

Driving the same tool from Python moves the base64 into this process. The bytes
never enter the model's context, so a 700 KB file costs exactly as much as a
7 KB one.

Credentials
-----------
This module never reads, prints, or forwards credentials. `affine-mcp` loads its
own configuration from ~/.config/affine-mcp/config (mode 600). We only spawn it.
"""
from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SERVER_CMD = os.environ.get("AFFINE_MCP_CMD", "affine-mcp").split()
PROTOCOL_VERSION = "2025-06-18"
DEFAULT_TIMEOUT = 180.0

# mimetypes misses or mis-maps a few types that matter for note vaults.
EXTRA_MIME = {
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".avif": "image/avif",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".md": "text/markdown",
    ".canvas": "application/json",
}


def guess_mime(path: Path) -> str:
    """Best-effort MIME type from the file extension."""
    ext = path.suffix.lower()
    if ext in EXTRA_MIME:
        return EXTRA_MIME[ext]
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class MCPError(RuntimeError):
    pass


class AffineMCP:
    """Speaks JSON-RPC 2.0 over stdio to a locally spawned affine-mcp."""

    def __init__(self, cmd: list[str] | None = None, timeout: float = DEFAULT_TIMEOUT):
        self.timeout = timeout
        self._id = 0
        self.server_info: dict[str, Any] = {}
        self.proc = subprocess.Popen(
            cmd or SERVER_CMD,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=os.environ.copy(),
        )

    # -- plumbing ---------------------------------------------------------
    def _send(self, msg: dict) -> None:
        if self.proc.poll() is not None:
            raise MCPError("affine-mcp is not running.")
        self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _await(self, want_id: int) -> dict:
        """Read until the response with want_id arrives, skipping notifications."""
        deadline = time.monotonic() + self.timeout
        while True:
            if time.monotonic() > deadline:
                raise MCPError(f"timed out waiting for response id={want_id}")
            line = self.proc.stdout.readline()
            if not line:
                raise MCPError("affine-mcp closed the connection unexpectedly.")
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue  # stray log output is not fatal
            if msg.get("id") == want_id:
                return msg
            # anything else is a notification/unrelated response; ignore it

    def request(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        rid = self._id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        return self._await(rid)

    def notify(self, method: str, params: dict | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    # -- lifecycle --------------------------------------------------------
    def initialize(self) -> dict:
        r = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "affine-blob-upload", "version": "1.0.0"},
        })
        if "error" in r:
            raise MCPError(f"initialize failed: {r['error']}")
        self.notify("notifications/initialized")
        self.server_info = r["result"].get("serverInfo", {})
        return self.server_info

    def close(self) -> None:
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except Exception:
            pass
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def __enter__(self) -> "AffineMCP":
        self.initialize()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- tools ------------------------------------------------------------
    @staticmethod
    def _unwrap(msg: dict) -> tuple[dict | None, str | None]:
        """Return (payload, error) from an MCP tool result envelope."""
        if "error" in msg:
            return None, f"JSON-RPC error: {msg['error']}"
        res = msg.get("result", {})
        if res.get("structuredContent"):
            return res["structuredContent"], None
        for block in res.get("content", []):
            if block.get("type") == "text":
                try:
                    return json.loads(block["text"]), None
                except json.JSONDecodeError:
                    return None, block["text"][:400]
        return None, "tool result contained no parsable content"

    def call(self, name: str, args: dict, retries: int = 2) -> tuple[dict | None, str | None]:
        """Call a tool. Retries transient stdio hiccups, not tool-level errors."""
        last = "not attempted"
        for attempt in range(retries + 1):
            try:
                payload, err = self._unwrap(
                    self.request("tools/call", {"name": name, "arguments": args})
                )
            except MCPError as e:
                last = str(e)
                if attempt < retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                return None, last
            return payload, err
        return None, last

    # -- convenience ------------------------------------------------------
    def upload_file(self, workspace_id: str, path: Path) -> tuple[dict | None, str | None]:
        """Upload one local file. Base64 is produced and consumed here."""
        import base64
        raw = path.read_bytes()
        payload, err = self.call("upload_blob", {
            "workspaceId": workspace_id,
            "content": base64.b64encode(raw).decode("ascii"),
            "encoding": "base64",
            "filename": path.name,
            "contentType": guess_mime(path),
        })
        if payload is not None:
            payload.setdefault("_localSize", len(raw))
        return payload, err


def load_default_workspace() -> str | None:
    """Read AFFINE_WORKSPACE_ID from env or the affine-mcp config file."""
    if os.environ.get("AFFINE_WORKSPACE_ID"):
        return os.environ["AFFINE_WORKSPACE_ID"]
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "affine-mcp" / "config"
    if not cfg.is_file():
        return None
    for line in cfg.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("AFFINE_WORKSPACE_ID="):
            return line.split("=", 1)[1].strip() or None
    return None


def resolve_workspace(explicit: str | None) -> str:
    ws = explicit or load_default_workspace()
    if not ws:
        print("error: no workspace id. Pass --workspace or set AFFINE_WORKSPACE_ID.",
              file=sys.stderr)
        raise SystemExit(2)
    return ws
