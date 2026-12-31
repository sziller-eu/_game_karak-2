"""Local artwork: off by default, loopback only, and nothing but the listed images."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from http_helpers import config as make_config, make_app
from karak2.app import create_app
from karak2.core.artwork import ArtworkError, load_artwork_library
from karak2.core.deployment import ConfigError, DeploymentMode
from synthetic_images import artwork_folder, marked_hexagon

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "/artwork/manifest.json"
IMAGE = "/artwork/images/test_marked"


def client(app, address="127.0.0.1", host="127.0.0.1:8002"):
    return TestClient(app, base_url=f"http://{host}", client=(address, 50000))


def app_for(folder, **settings):
    return make_app(artwork_dir=str(folder), **settings)


@pytest.fixture
def folder(tmp_path):
    return artwork_folder(tmp_path / "images")


def test_nothing_is_served_unless_a_folder_is_configured():
    plain = client(make_app())

    assert make_config().artwork_dir is None and make_config().to_safe_dict()["artwork"] == "disabled"
    # The catalogue says that there are no pictures; no picture is reachable.
    assert plain.get(MANIFEST).json() == {"version": 1, "artworks": []}
    assert plain.get(IMAGE).status_code == 404


def test_a_configured_folder_publishes_ids_and_images_but_no_paths(folder):
    served = client(app_for(folder))

    listed = served.get(MANIFEST)
    image = served.get(IMAGE)

    assert listed.json() == {
        "version": 1,
        "artworks": [
            {"artwork_id": "test_marked", "tile_id": "HEX_4A", "label": ""},
            {"artwork_id": "test_plain", "tile_id": "HEX_6A", "label": ""},
        ],
    }
    assert str(folder) not in listed.text and ".png" not in listed.text
    assert image.content == (folder / "test_marked.png").read_bytes()
    assert image.headers["content-type"] == "image/png" and image.headers["x-content-type-options"] == "nosniff"
    assert make_config(artwork_dir=str(folder)).to_safe_dict()["artwork"] == "configured"


@pytest.mark.parametrize(
    "path",
    [
        "/artwork/images/nothing",
        "/artwork/images/manifest.json",
        "/artwork/images/test_marked.png",
        "/artwork/images/..%2Fsecret",
        "/artwork/images/%2e%2e%2fsecret",
        "/artwork/images/..",
        "/artwork/test_marked.png",
        "/artwork/",
    ],
)
def test_only_a_listed_id_reaches_a_file(folder, path):
    (folder.parent / "secret").write_bytes(marked_hexagon())

    assert client(app_for(folder)).get(path).status_code == 404


def test_the_routes_only_read(folder):
    served = client(app_for(folder))

    for method in ("post", "put", "delete", "patch"):
        assert getattr(served, method)(IMAGE).status_code == 405
    assert not any(p.startswith("/artwork") for p in served.app.openapi()["paths"])


@pytest.mark.parametrize(
    ("address", "host", "headers"),
    [
        ("192.0.2.7", "127.0.0.1:8002", {}),
        ("127.0.0.1", "games.example.invalid", {}),
        ("127.0.0.1", "127.0.0.1:8002", {"X-Forwarded-For": "192.0.2.7"}),
        ("127.0.0.1", "127.0.0.1:8002", {"Forwarded": "for=192.0.2.7"}),
    ],
    ids=["another machine", "rebound or proxied host name", "forwarded", "forwarded header"],
)
def test_a_request_that_is_not_plainly_from_this_computer_gets_nothing(folder, address, host, headers):
    served = client(app_for(folder), address, host)

    assert served.get(MANIFEST, headers=headers).status_code == 404
    assert served.get(IMAGE, headers=headers).status_code == 404


@pytest.mark.parametrize("host", ["localhost:8002", "[::1]:8002"])
def test_the_usual_loopback_names_work(folder, host):
    assert client(app_for(folder), host=host).get(MANIFEST).status_code == 200


@pytest.mark.parametrize(
    "settings",
    [
        {"deployment_mode": "trusted_lan", "host": "0.0.0.0"},
        {"deployment_mode": "trusted_lan"},
        {"public_base_path": "/karak2"},
        {"advertised_origin": "https://games.example.invalid"},
    ],
)
def test_configuration_refuses_artwork_beyond_loopback(folder, settings):
    with pytest.raises(ConfigError, match="KARAK2_ARTWORK_DIR"):
        make_config(artwork_dir=str(folder), **settings)


@pytest.mark.parametrize(
    "changes",
    [
        {"host": "0.0.0.0"},
        {"host": "192.0.2.7"},
        {"mode": DeploymentMode.TRUSTED_LAN},
        {"mode": "standalone_local"},
        {"public_base_path": "/karak2"},
        {"advertised_origin": "https://games.example.invalid"},
        {"advertised_origin": "http://[::1"},
        {"artwork_dir": ""},
        {"artwork_dir": "  "},
    ],
)
def test_the_factory_refuses_a_hand_built_configuration_beyond_loopback(folder, changes):
    config = dataclasses.replace(make_config(), **{"artwork_dir": str(folder), **changes})

    with pytest.raises(ConfigError, match="KARAK2_ARTWORK_DIR"):
        create_app(config)


def test_the_factory_accepts_a_hand_built_loopback_configuration(folder):
    app = create_app(dataclasses.replace(make_config(), artwork_dir=str(folder)))

    assert client(app).get(MANIFEST).status_code == 200


def raw_status(app, path, *hosts: bytes) -> int:
    """One request with exactly these Host headers, which an HTTP client would tidy or refuse."""

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": path, "raw_path": path.encode(), "root_path": "", "query_string": b"",
        "headers": [(b"host", h) for h in hosts], "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8002),
    }
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app(scope, receive, send))
    return sent[0]["status"]


@pytest.mark.parametrize(
    "hosts",
    [
        (), (b"",), (b"[::1",), (b"::1]",), (b"[::1]x",), (b"[localhost]",), (b"127.0.0.1:",), (b"127.0.0.1:abc",),
        (b"127.0.0.1:99999",), (b"127.0.0.1:80:80",), (b"user@127.0.0.1",), (b"example.invalid@localhost",),
        (b"127.0.0.1/x",), (b"127.0.0.1?x",), (b"127.0.0.1#x",), (b" localhost",), (b"localhost, example.invalid",),
        (b"127.0.0.1", b"example.invalid"), (b"127.0.0.1", b"127.0.0.1"),
    ],
)
def test_a_malformed_or_repeated_host_header_gets_nothing(folder, hosts):
    app = app_for(folder)

    assert raw_status(app, MANIFEST, *hosts) == 404 and raw_status(app, IMAGE, *hosts) == 404
    assert raw_status(app, MANIFEST, b"127.0.0.1:8002") == 200


def write_manifest(folder, document):
    (folder / "manifest.json").write_text(document if isinstance(document, str) else json.dumps(document))


def entry(**changes):
    return {"artwork_id": "a", "tile_id": "HEX_6A", "file": "test_plain.png", **changes}


@pytest.mark.parametrize(
    "document",
    [
        "not json",
        [],
        {"version": 2, "artworks": []},
        {"version": True, "artworks": []},
        {"version": 1, "artworks": {}},
        {"version": 1, "artworks": [], "extra": 1},
        {"version": 1, "artworks": [entry(), entry()]},
        {"version": 1, "artworks": [entry(artwork_id="A b")]},
        {"version": 1, "artworks": [entry(tile_id="../x")]},
        {"version": 1, "artworks": [entry(file="../secret.png")]},
        {"version": 1, "artworks": [entry(file="/etc/hostname")]},
        {"version": 1, "artworks": [entry(file="manifest.json")]},
        {"version": 1, "artworks": [entry(file="picture.svg")]},
        {"version": 1, "artworks": [entry(extra="x")]},
        {"version": 1, "artworks": [entry(label=3)]},
    ],
)
def test_a_faulty_manifest_stops_start_up(folder, document):
    write_manifest(folder, document)

    with pytest.raises(ArtworkError):
        app_for(folder)


def test_a_folder_or_manifest_that_is_not_there_stops_start_up(tmp_path):
    for folder in (tmp_path / "nowhere", tmp_path):
        with pytest.raises(ConfigError):
            app_for(folder)


@pytest.mark.parametrize("fault", ["link out", "link inside", "wrong content", "a directory", "a pipe", "too large"])
def test_a_file_that_is_not_a_plain_image_stops_start_up(folder, fault, monkeypatch):
    target = folder / "test_plain.png"
    outside = folder.parent / "outside.png"
    outside.write_bytes(marked_hexagon())
    if fault == "too large":
        monkeypatch.setattr("karak2.core.artwork.MAX_IMAGE_BYTES", 10)
    else:
        target.unlink()
    if fault == "link out":
        target.symlink_to(outside)
    elif fault == "link inside":
        target.symlink_to(folder / "test_marked.png")
    elif fault == "wrong content":
        target.write_text("<svg/>")
    elif fault == "a directory":
        target.mkdir()
    elif fault == "a pipe":
        os.mkfifo(target)

    with pytest.raises(ArtworkError):
        load_artwork_library(str(folder))


def test_a_file_swapped_for_a_link_after_start_up_is_not_served(folder):
    served = client(app_for(folder))
    outside = folder.parent / "outside.png"
    outside.write_bytes(marked_hexagon())
    (folder / "test_marked.png").unlink()
    (folder / "test_marked.png").symlink_to(outside)

    assert served.get(IMAGE).status_code == 404


def test_a_missing_image_is_listed_reported_and_not_served(folder, caplog):
    (folder / "test_marked.png").unlink()

    served = client(app_for(folder))

    assert "test_marked" in caplog.text
    assert served.get(IMAGE).status_code == 404 and served.get(MANIFEST).status_code == 200


def test_the_repository_and_the_package_hold_no_pictures():
    tracked = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    pictures = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".bmp", ".kra")

    assert [name for name in tracked if name.lower().endswith(pictures)] == []
    assert [p.name for p in (ROOT / "src").rglob("*") if p.suffix.lower() in pictures] == []
