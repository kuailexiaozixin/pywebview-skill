"""CDP helpers used by the MCP server process — not injected into the target app."""
from __future__ import annotations

import base64
import json
from typing import Any

import httpx
from websocket import create_connection


def pick_cdp_page_target(
    targets: list[dict[str, Any]],
    url_hint: str | None = None,
) -> dict[str, Any] | None:
    target = None
    for item in targets:
        if item.get("type") != "page":
            continue
        page_url = item.get("url") or ""
        if url_hint and url_hint not in page_url and "http" in page_url:
            continue
        target = item
        if url_hint and url_hint in page_url:
            break
    if target is None:
        pages = [t for t in targets if t.get("type") == "page"]
        target = pages[0] if pages else None
    return target


def capture_screenshot(
    cdp_port: int,
    url_hint: str | None = None,
    clip: dict[str, Any] | None = None,
) -> bytes:
    targets = httpx.get(f"http://127.0.0.1:{cdp_port}/json", timeout=3).json()
    target = pick_cdp_page_target(targets, url_hint=url_hint)
    if target is None:
        raise RuntimeError(
            f"No CDP page target on port {cdp_port}. "
            "Ensure REMOTE_DEBUGGING_PORT is set (edgechromium/qt renderer)."
        )

    ws = create_connection(
        target["webSocketDebuggerUrl"],
        timeout=5,
        header=["Origin: http://127.0.0.1"],
    )
    try:
        msg_id = 1
        params: dict[str, Any] = {"format": "png"}
        if clip:
            params["clip"] = clip
        ws.send(json.dumps({"id": msg_id, "method": "Page.captureScreenshot", "params": params}))
        while True:
            raw = ws.recv()
            if not raw:
                continue
            resp = json.loads(raw)
            if resp.get("id") != msg_id:
                continue
            if "error" in resp:
                raise RuntimeError(resp["error"])
            return base64.b64decode(resp["result"]["data"])
    finally:
        ws.close()
