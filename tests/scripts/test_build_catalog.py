import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import requests

from build_catalog import TEMPLATE, download_images, render
from update_figures import Figure

URL = "https://cdn/lion.jpg?c=1"


class FakeResponse:
    content = b"picture"

    def raise_for_status(self) -> None: ...


def test_render_embeds_each_product() -> None:
    figures = [
        Figure(figure_id="0161", name="</script> & co", type="Disc", image_url=URL),
        Figure(sku="CDR11902", name="Download", type="Digital"),
    ]

    page = render(figures, {URL: "images/lion.jpg"}, "<script>__CATALOG_DATA__</script>")

    data = page.removeprefix("<script>").removesuffix("</script>")
    assert "</script>" not in data
    assert json.loads(data) == [
        {
            "figure_id": "0161",
            "name": "</script> & co",
            "type": "Disc",
            "list": "figures",
            "image": "images/lion.jpg",
        },
        {"sku": "CDR11902", "name": "Download", "type": "Digital", "list": "digital", "image": ""},
    ]


def test_template_has_one_place_for_the_data() -> None:
    assert TEMPLATE.read_text(encoding="utf-8").count("__CATALOG_DATA__") == 1


def test_pictures_are_downloaded_once(monkeypatch: pytest.MonkeyPatch) -> None:
    requested = []

    def get(url: str, **_: object) -> FakeResponse:
        requested.append(url)
        return FakeResponse()

    monkeypatch.setattr(requests, "get", get)
    with TemporaryDirectory() as directory:
        folder = Path(directory) / "images"
        first = download_images({URL}, folder)
        second = download_images({URL}, folder)
        assert (folder.parent / first[URL]).read_bytes() == b"picture"

    assert first == second
    assert first[URL].endswith(".jpg")
    assert requested == [URL]


def test_failed_picture_is_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    def get(url: str, **_: object) -> FakeResponse:
        raise requests.ConnectionError(url)

    monkeypatch.setattr(requests, "get", get)
    with TemporaryDirectory() as directory:
        assert download_images({URL}, Path(directory)) == {}
