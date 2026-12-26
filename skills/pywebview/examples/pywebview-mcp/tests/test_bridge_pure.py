from pathlib import Path

from pywebview_mcp.bridge import _ready_from, _screenshot_meta, reset_for_tests
import pywebview_mcp.bridge as bridge_mod


def test_bridge_source_does_not_import_httpx_or_websocket():
    src = Path(bridge_mod.__file__).read_text(encoding="utf-8")
    assert "httpx" not in src
    assert "websocket" not in src


def test_screenshot_meta_requires_cdp_port():
    reset_for_tests()
    try:
        _screenshot_meta(None)
    except RuntimeError as exc:
        assert "CDP" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_screenshot_meta_returns_cdp_fields_not_image():
    reset_for_tests()
    bridge_mod._cdp_port = 9222
    meta = _screenshot_meta(None)
    assert meta["cdp_port"] == 9222
    assert meta["clip"] is None
    assert "image" not in meta


def test_ready_from_requires_all_conditions():
    assert _ready_from(True, True, True, 600, 500) is True


def test_ready_from_false_when_not_idle():
    assert _ready_from(True, True, True, 200, 500) is False


def test_ready_from_false_when_dom_not_ready():
    assert _ready_from(False, True, True, 600, 500) is False


def test_ready_from_false_when_no_pywebview():
    assert _ready_from(True, True, False, 600, 500) is False


def test_ready_from_false_when_empty_page():
    assert _ready_from(True, False, True, 600, 500) is False
