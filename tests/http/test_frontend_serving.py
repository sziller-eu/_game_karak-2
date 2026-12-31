"""The browser application is served by the Python application itself."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from http_helpers import client_for, local_client, make_app

from karak2.routers.frontend import ASSETS_DIR, CONTENT_SECURITY_POLICY, INDEX_FILE, PREVIEW_FILE, STATIC_DIR


def test_the_entry_page_is_served_at_the_application_root():
    client = local_client()

    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Karak 2</title>" in response.text
    assert response.text == INDEX_FILE.read_text(encoding="utf-8")


class _Refusing:
    def authenticate(self, headers):
        from karak2.auth import AuthenticationRequired

        raise AuthenticationRequired()


def test_the_entry_page_needs_no_credentials_even_when_application_authentication_is_required():
    client = client_for(make_app(app_auth="required", authenticator=_Refusing()))

    # the page and its assets are public code; every API call behind them still needs authentication
    assert client.get("/").status_code == 200
    assert client.get("/assets/js/main.js").status_code == 200
    assert client.get("/api/games/joinable").status_code == 401


def test_head_works_on_the_entry_page():
    assert local_client().head("/").status_code == 200


def test_the_entry_page_forbids_every_external_resource_through_its_content_security_policy():
    response = local_client().get("/")
    policy = response.headers["content-security-policy"]

    assert policy == CONTENT_SECURITY_POLICY
    directives = {part.split()[0]: part.split()[1:] for part in policy.split("; ")}
    assert directives["default-src"] == ["'self'"]
    for name in ("script-src", "style-src", "connect-src"):
        assert directives[name] == ["'self'"], name
    assert directives["object-src"] == ["'none'"] and directives["frame-ancestors"] == ["'none'"]
    assert "'unsafe-inline'" not in policy and "'unsafe-eval'" not in policy
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_every_packaged_asset_is_served_with_a_correct_type():
    client = local_client()
    types = {".js": "text/javascript", ".css": "text/css"}

    files = [p for p in ASSETS_DIR.rglob("*") if p.is_file()]

    assert len(files) >= 12
    for path in files:
        url = "/assets/" + path.relative_to(ASSETS_DIR).as_posix()
        response = client.get(url)
        assert response.status_code == 200, url
        assert response.content == path.read_bytes()
        assert response.headers["content-type"].split(";")[0] == types[path.suffix], url


@pytest.mark.parametrize("path", ["/assets/js/missing.js", "/assets/css/nope.css", "/assets/%2e%2e/index.html", "/assets/js/%2e%2e/%2e%2e/index.html", "/assets/..%2findex.html"])
def test_unknown_assets_and_traversal_attempts_get_the_standard_error_envelope(path):
    response = local_client().get(path)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert "<!doctype" not in response.text.lower()


@pytest.mark.parametrize("path", ["/assets/js/../../index.html", "/assets/../index.html"])
def test_a_client_that_normalises_the_path_cannot_reach_files_outside_assets_either(path):
    # httpx resolves the dots before sending, so this requests "/index.html", which is not a route.
    response = local_client().get(path)

    assert response.status_code == 404 and "<!doctype" not in response.text.lower()


def test_the_api_takes_precedence_over_the_frontend_and_unknown_api_paths_stay_json_404s():
    client = local_client()

    assert client.get("/api/health").json()["status"] == "ok"
    missing = client.get("/api/nothing")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


def test_the_frontend_adds_no_routes_to_the_documented_api():
    paths = local_client().app.openapi()["paths"]

    assert "/" not in paths and not any(p.startswith("/assets") for p in paths)


def test_the_page_refers_to_its_assets_with_relative_urls_so_it_works_under_a_prefix():
    html = INDEX_FILE.read_text(encoding="utf-8")

    references = re.findall(r'(?:src|href)="([^"]+)"', html)

    assert references, "the page refers to nothing?"
    for reference in references:
        if reference == "data:,":  # the empty inline icon: stops browsers requesting /favicon.ico
            continue
        assert not reference.startswith(("/", "http:", "https:", "//")), reference
        assert reference.startswith("assets/"), reference


def test_the_page_has_no_inline_script_or_style_which_the_security_policy_would_block():
    html = INDEX_FILE.read_text(encoding="utf-8")

    assert not re.search(r"<script(?![^>]*\bsrc=)", html)
    assert "<style" not in html and " style=" not in html and " onclick=" not in html


# -- the board preview ---------------------------------------------------------------------------


def test_the_preview_page_is_served_with_the_same_protections_as_the_entry_page():
    client = local_client()

    response = client.get("/preview")

    assert response.status_code == 200 and client.head("/preview").status_code == 200
    assert response.text == PREVIEW_FILE.read_text(encoding="utf-8")
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert response.headers["x-content-type-options"] == "nosniff"
    assert not re.search(r"<script(?![^>]*\bsrc=)", response.text) and " style=" not in response.text
    for reference in re.findall(r'(?:src|href)="([^"]+)"', response.text):
        assert reference == "data:," or reference.startswith("assets/"), reference


def test_the_preview_cannot_reach_any_game_code():
    """Every module the preview loads, transitively: no API, store, session or polling."""

    imports = re.compile(r"""^import\s+(?:[^'";]*?\s+from\s+)?['"]([^'"]+)['"]""", re.MULTILINE)
    pending, loaded = [ASSETS_DIR / "js" / "preview.js"], set()
    while pending:
        path = pending.pop()
        if path in loaded:
            continue
        loaded.add(path)
        text = path.read_text(encoding="utf-8")
        for forbidden in ("/api", "sessionStorage", "localStorage", "import("):
            assert forbidden not in text, f"{path.name}: {forbidden}"
        if path.name == "artwork-source.js":
            # The one permitted request: read-only, to the artwork routes, by one function.
            assert text.count("fetch(") == 1 and 'fetch(resolve("artwork/manifest.json"), { method: "GET"' in text
        else:
            assert "fetch(" not in text, path.name
        pending.extend((path.parent / target).resolve() for target in imports.findall(text))

    names = {path.name for path in loaded}
    assert {"preview.js", "game-room.js", "board.js", "hex.js"} <= names
    assert not names & {"api.js", "store.js", "session.js", "poller.js", "controller.js", "main.js"}


def test_the_tile_demonstrator_is_reachable_from_the_preview_only():
    imports = re.compile(r"""^import\s+(?:[^'";]*?\s+from\s+)?['"]([^'"]+)['"]""", re.MULTILINE)

    def loaded_by(entry):
        pending, loaded = [ASSETS_DIR / "js" / entry], set()
        while pending:
            path = pending.pop()
            if path not in loaded:
                loaded.add(path)
                pending.extend((path.parent / target).resolve() for target in imports.findall(path.read_text(encoding="utf-8")))
        return {path.name for path in loaded}

    assert {"tiles.js", "tile-editor.js"} <= loaded_by("preview.js")
    # The game draws the server's board and loads none of the demonstrator's own rules. It
    # shares only the way a picture is addressed and laid on a position.
    assert not loaded_by("main.js") & {"tiles.js", "tile-editor.js"}
    assert {"artwork.js", "artwork-source.js", "artwork-library.js"} <= loaded_by("main.js")
    assert {"server-board.js", "server-model.js", "tile-drawing.js", "tokens.js"} <= loaded_by("main.js")


def test_the_preview_does_not_open_the_game_api():
    client = client_for(make_app(app_auth="required", authenticator=_Refusing()))

    assert client.get("/preview").status_code == 200
    assert client.get("/api/games/joinable").status_code == 401


# -- no external resource dependencies ---------------------------------------------------------


def _static_files():
    return [p for p in STATIC_DIR.rglob("*") if p.is_file()]


# The one permitted URL: the XML namespace that creates SVG elements. It is an identifier and
# is never fetched. Only this exact quoted string, only in the DOM helper.
SVG_HELPER = ASSETS_DIR / "js" / "views" / "dom.js"
SVG_NAMESPACE_LITERAL = '"http://www.w3.org/2000/svg"'


def test_the_svg_namespace_exception_is_used_exactly_once():
    assert SVG_HELPER.read_text(encoding="utf-8").count(SVG_NAMESPACE_LITERAL) == 1


def test_no_packaged_frontend_file_mentions_another_host():
    pattern = re.compile(r"(?i)(?:https?:)?//[a-z0-9][a-z0-9.-]*\.[a-z]{2,}|@import\s+url\(\s*['\"]?(?:https?:)?//|url\(\s*['\"]?(?:https?:)?//")

    for path in _static_files():
        text = path.read_text(encoding="utf-8")
        if path == SVG_HELPER:
            text = text.replace(SVG_NAMESPACE_LITERAL, "")
        assert not pattern.search(text), f"{path.relative_to(STATIC_DIR)} refers to an external host"
        assert "http://" not in text and "https://" not in text, path.name


def test_the_frontend_uses_no_third_party_scripts_fonts_or_services():
    for path in _static_files():
        text = path.read_text(encoding="utf-8")
        for forbidden in ("cdn.", "googleapis", "gstatic", "unpkg", "jsdelivr", "cloudflare", "fonts.", "analytics", "XMLHttpRequest", "WebSocket(", "navigator.sendBeacon"):
            assert forbidden not in text, f"{path.name}: {forbidden}"


def test_the_frontend_has_no_import_outside_the_package():
    imports = re.compile(r"""^import\s+(?:[^'";]*?\s+from\s+)?['"]([^'"]+)['"]""", re.MULTILINE)

    for path in STATIC_DIR.rglob("*.js"):
        for target in imports.findall(path.read_text(encoding="utf-8")):
            assert target.startswith("./") or target.startswith("../"), f"{path.name} imports {target}"
            assert (path.parent / target).resolve().is_file(), f"{path.name}: {target} does not exist"
            assert STATIC_DIR in (path.parent / target).resolve().parents


def test_the_frontend_needs_no_build_step():
    names = {p.name for p in STATIC_DIR.parent.parent.parent.rglob("*") if p.name in {"package.json", "webpack.config.js", "vite.config.js", "tsconfig.json", "rollup.config.js"}}

    assert names == set()
    assert not any(p.suffix in {".ts", ".tsx", ".jsx", ".scss", ".less", ".map"} for p in _static_files())


def test_static_files_are_text_and_free_of_machine_specific_values():
    for path in _static_files():
        text = path.read_text(encoding="utf-8")
        assert "/home/" not in text and "C:\\" not in text, path.name
        assert not re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text), f"{path.name} contains an IP address"
        assert isinstance(path, Path)
