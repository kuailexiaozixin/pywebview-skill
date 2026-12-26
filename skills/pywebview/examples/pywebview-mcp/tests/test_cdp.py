from pywebview_mcp.cdp import pick_cdp_page_target


def test_pick_cdp_page_prefers_url_hint():
    targets = [
        {"type": "page", "url": "https://other.example/", "id": "a"},
        {"type": "page", "url": "file:///app/ui/index.html", "id": "b"},
        {"type": "iframe", "url": "file:///app/ui/index.html", "id": "c"},
    ]
    picked = pick_cdp_page_target(targets, url_hint="file:///app/ui/index.html")
    assert picked is not None
    assert picked["id"] == "b"


def test_pick_cdp_page_falls_back_to_first_page():
    targets = [
        {"type": "browser", "url": ""},
        {"type": "page", "url": "file:///a.html", "id": "only"},
    ]
    picked = pick_cdp_page_target(targets, url_hint=None)
    assert picked is not None
    assert picked["id"] == "only"


def test_pick_cdp_page_none_when_empty():
    assert pick_cdp_page_target([], url_hint="x") is None
