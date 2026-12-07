from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import requests

import update_figures as updater
from update_figures import (
    Figure,
    check_listings,
    parse_next_page,
    parse_products,
    parse_sitemap,
    parse_tags,
    read_figures,
    report_new_pages,
    suggest_links,
    write_figures,
)

TAGS_MD = """# Registry

|  ID  | Language | Figure Name | SKU      | NFC Tag Data   |
| ---- | -------- | ----------- | -------- |----------------|
| 0018 | Italian  | Il re leone | FFR11902 | 02190530001800 |
| 0161 | Italian  | Il re leone |          | 02190530016100 |
"""

PRODUCT_HTML = """
<link rel="next" href="https://store/?page&#x3D;2">
<li class="product product-gtm-item">
  <input class="product-sku-gtm" value="{sku}">
  <input class="product-name-gtm" value="L&#x27;orso">
  <input class="product-language-gtm" value="Italiano">
  <input class="product-age-gtm" value="5-10 anni">
  <input class="product-duration-gtm" value="Circa 30 minuti">
  <div class="card-img-container"><img src="a.jpg"><img data-src="b.jpg"></div>
  <a class="card-figure__link" href="https://store/orso/"></a>
</li>
"""


def _update(
    figures: list[Figure], tags: list[Figure], listings: dict[str, dict[str, Figure]]
) -> list[Figure]:
    return updater.update_figures(figures, tags, listings, {})


LION_TAG = Figure(figure_id="0161", community_name="Il re leone", language="Italian")
LION_DISC = Figure(
    sku="DSR11902", name="Il Re Leone", language="Italian", type="Disc", url_it="https://it/lion"
)


def test_update_is_stable_when_sources_do_not_change() -> None:
    tags = [
        LION_TAG,
        Figure(figure_id="0015", sku="FFR30015", community_name="Ele", language="Italian"),
        Figure(figure_id="0150", sku="FFR30015", community_name="Ele", language="Italian"),
        Figure(figure_id="0191", community_name="Banana", language="Italian"),
        Figure(figure_id="0191", community_name="Plátano", language="Spanish"),
    ]
    listings = {"it": {"DSR11902": LION_DISC, "FFR30015": Figure(sku="FFR30015", name="Ele!")}}

    once = _update([], tags, listings)

    assert [f.figure_id for f in once] == ["0015", "0150", "0161", "0191", "0191"]
    assert [f.name for f in once[:2]] == ["Ele!", "Ele!"]
    assert _update(once, tags, listings) == once


def test_delisted_product_keeps_everything_but_its_stores() -> None:
    listed = _update([], [LION_TAG], {"it": {"DSR11902": LION_DISC}})

    delisted = _update(listed, [], {"it": {}})

    assert listed[0].stores == "it"
    assert delisted == [replace(listed[0], stores="")]


def test_figure_known_only_by_its_id_merges_into_its_tag() -> None:
    rows = [Figure(figure_id="0161", track_count="9"), LION_DISC]

    (figure,) = _update(rows, [replace(LION_TAG, sku="DSR11902")], {"it": {}})

    assert (figure.figure_id, figure.sku, figure.track_count) == ("0161", "DSR11902", "9")


def test_two_disc_pack_enriches_both_of_its_figures() -> None:
    pack = replace(LION_DISC, sku="DBR50001", name="Banana e pesca")
    tags = [
        Figure(figure_id="0191", community_name="Banana", language="Italian"),
        Figure(figure_id="0192", community_name="Pesca", language="Italian"),
    ]
    rows = [*(replace(tag, sku=pack.sku, name=tag.community_name) for tag in tags), pack]

    figures = _update(rows, tags, {"it": {}})

    assert [(f.figure_id, f.url_it) for f in figures] == [
        ("0191", pack.url_it),
        ("0192", pack.url_it),
    ]


def test_link_to_a_store_survives_when_only_another_store_lists_the_product() -> None:
    in_spain = replace(LION_DISC, url_it="", url_es="https://es/lion")
    figures = _update([], [], {"it": {"DSR11902": LION_DISC}, "es": {}})

    (figure,) = _update(figures, [], {"it": {}, "es": {"DSR11902": in_spain}})

    assert (figure.stores, figure.url_it, figure.url_es) == (
        "es",
        "https://it/lion",
        "https://es/lion",
    )


def test_home_store_wins_but_others_fill_its_gaps() -> None:
    home = Figure(sku="FFF10002", name="Les cochons", url_fr="fr")
    other = Figure(sku="FFF10002", name="I porcellini", author="Faba", url_it="it")

    (figure,) = _update([], [], {"it": {home.sku: other}, "fr": {home.sku: home}})

    assert (figure.name, figure.author, figure.stores) == ("Les cochons", "Faba", "fr,it")


@pytest.mark.parametrize(
    ("tags", "linked_id"),
    [
        ([LION_TAG], "0161"),
        ([LION_TAG, replace(LION_TAG, figure_id="0018", sku="FFR11902")], "0161"),
        ([LION_TAG, replace(LION_TAG, figure_id="0461", language="Spanish")], "0161"),
        ([replace(LION_TAG, language="Spanish")], ""),
        ([LION_TAG, replace(LION_TAG, figure_id="0162")], ""),
        ([replace(LION_TAG, community_name="Il re leone 2")], ""),
        ([replace(LION_TAG, community_name="Simba", sku="DSR11902")], "0161"),
    ],
)
def test_product_links_only_to_an_unambiguous_tag(tags: list[Figure], linked_id: str) -> None:
    figures = _update([], tags, {"it": {"DSR11902": LION_DISC}})

    assert [f.figure_id for f in figures if f.sku == "DSR11902"] == [linked_id]


def test_tag_wanted_by_two_products_is_not_linked() -> None:
    figure = replace(LION_DISC, sku="FFR99999", type="Figure")

    figures = _update([], [LION_TAG], {"it": {LION_DISC.sku: LION_DISC, figure.sku: figure}})

    assert not any(f.figure_id and f.sku for f in figures)


def test_digital_product_never_gets_a_figure_id() -> None:
    digital = replace(LION_DISC, sku="CDR11902", type="Digital")

    figures = _update([], [LION_TAG], {"it": {digital.sku: digital}})

    assert [(f.figure_id, f.sku) for f in figures] == [("0161", ""), ("", "CDR11902")]
    assert suggest_links(figures) == []


@pytest.mark.parametrize(
    ("rows", "tag_sku", "source"),
    [
        ([], "DSR11902", "registry"),
        ([], "", "name"),
        ([replace(LION_DISC, figure_id="0161")], "", "reviewed"),
    ],
)
def test_link_source(rows: list[Figure], tag_sku: str, source: str) -> None:
    tags = [replace(LION_TAG, sku=tag_sku)]

    (figure,) = _update(rows, tags, {"it": {"DSR11902": LION_DISC}})

    assert (figure.sku, figure.link_source) == ("DSR11902", source)


def test_product_outside_the_categories_is_sold_while_its_page_exists() -> None:
    row = replace(LION_DISC, stores="it", url_es="https://es/gone")

    (figure,) = updater.update_figures([row], [], {}, {"it": {LION_DISC.url_it}, "es": set()})

    assert (figure.stores, figure.url_es) == ("it", "https://es/gone")


@pytest.mark.parametrize("edited", [{"sku": "DSR11902"}, {"figure_id": "0161"}])
def test_manual_link_merges_both_rows(edited: dict[str, str]) -> None:
    tag = replace(LION_TAG, community_name="Simba", name="Simba")
    rows = [
        replace(tag, sku=edited.get("sku", "")),
        replace(LION_DISC, figure_id=edited.get("figure_id", "")),
    ]

    (figure,) = _update(rows, [replace(tag, name="")], {"it": {}})

    assert figure == replace(
        LION_DISC, figure_id="0161", community_name="Simba", link_source="reviewed"
    )


@pytest.mark.parametrize("language", ["Italian", "English"])
def test_renamed_tag_updates_its_row(language: str) -> None:
    disc = replace(LION_DISC, language=language)
    figures = _update([], [LION_TAG], {"it": {"DSR11902": disc}})

    (figure,) = _update(figures, [replace(LION_TAG, community_name="Simba")], {})

    assert (figure.sku, figure.name, figure.community_name) == ("DSR11902", "Il Re Leone", "Simba")


def test_community_never_replaces_a_known_sku() -> None:
    row = replace(LION_DISC, figure_id="0161", community_name="Il re leone")

    (figure,) = _update([row], [replace(LION_TAG, sku="FFR00000")], {})

    assert figure.sku == "DSR11902"


def test_similar_names_are_suggested() -> None:
    tag = replace(LION_TAG, name="Il re leone 2")

    assert suggest_links([tag, LION_DISC]) == [(LION_DISC, tag)]


def test_shrunken_store_aborts() -> None:
    with pytest.raises(SystemExit, match="lists only 0 of the 1"):
        check_listings([replace(LION_DISC, stores="es,it")], {"it": {}})


@pytest.mark.parametrize(("failures", "succeeds"), [(2, True), (3, False)])
def test_fetch_retries_network_errors(
    monkeypatch: pytest.MonkeyPatch, failures: int, succeeds: bool
) -> None:
    outcomes: Iterator[Exception | str] = iter(
        [*[requests.ConnectionError("timed out")] * failures, "page"]
    )

    def fetch_once(_: str) -> str:
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(updater, "_fetch_once", fetch_once)
    monkeypatch.setattr(updater, "SECONDS_BETWEEN_PAGES", 0)

    if succeeds:
        assert updater.fetch("url") == "page"
    else:
        with pytest.raises(requests.ConnectionError):
            updater.fetch("url")


def test_parse_tags() -> None:
    assert parse_tags(TAGS_MD) == [replace(LION_TAG, figure_id="0018", sku="FFR11902"), LION_TAG]


def test_parse_tags_rejects_an_unknown_table() -> None:
    with pytest.raises(SystemExit, match="has changed"):
        parse_tags(TAGS_MD.replace("Figure Name", "Title"))


def test_parse_products() -> None:
    html = PRODUCT_HTML.format(sku="BKI10002")

    assert parse_products(html, "it", "Book") == {
        "BKI10002": Figure(
            sku="BKI10002",
            name="L'orso",
            language="Italian",
            type="Book",
            age_range="5-10",
            duration_minutes="30",
            url_it="https://store/orso/",
            image_url="b.jpg",
        )
    }
    assert parse_next_page(html) == "https://store/?page=2"


def test_parse_products_skips_bundles() -> None:
    assert parse_products(PRODUCT_HTML.format(sku="BDIT05"), "it", "Figure") == {}


def test_parse_tags_ignores_skus_of_digital_products() -> None:
    assert parse_tags(TAGS_MD.replace("FFR11902", "CDR11902"))[0].sku == ""


def test_parse_sitemap() -> None:
    xml = "<url>\n<loc>https://store/?type=products&amp;page=1</loc></url>"

    assert parse_sitemap(xml) == {"https://store/?type=products&page=1"}


def test_new_pages_are_reported_once(capsys: pytest.CaptureFixture[str]) -> None:
    pages = {"it": {"https://it/lion/", "https://it/backpack/"}}
    with TemporaryDirectory() as directory:
        seen = Path(directory) / "seen.txt"
        report_new_pages([LION_DISC], pages, seen)
        first = capsys.readouterr().out
        report_new_pages([LION_DISC], pages, seen)

    assert first == "Not in any list: https://it/backpack/\n"
    assert capsys.readouterr().out == ""


def test_each_figure_goes_to_its_file_and_back() -> None:
    by_file = {
        "figures.csv": [
            replace(LION_DISC, figure_id="0161"),
            Figure(figure_id="0018", sku="FFR11902", name="Discontinued"),
            Figure(figure_id="0087", name="Only in the box", track_count="15"),
            Figure(figure_id="0719", name="Confirmed by hand", type="Figure"),
        ],
        "games.csv": [Figure(sku="PYI10001", name="Game", type="Game")],
        "digital.csv": [Figure(sku="CDR11902", name="Download", type="Digital")],
        "unverified.csv": [replace(LION_TAG, name=LION_TAG.community_name)],
    }
    figures = [figure for rows in by_file.values() for figure in rows]

    with TemporaryDirectory() as directory:
        folder = Path(directory)
        assert read_figures(folder) == []
        write_figures(folder, figures)
        line_counts = {name: len((folder / name).read_text().splitlines()) for name in by_file}
        digital_header = (folder / "digital.csv").read_text().splitlines()[0]
        assert read_figures(folder) == figures

    assert line_counts == {name: len(rows) + 1 for name, rows in by_file.items()}
    assert "figure_id" not in digital_header
