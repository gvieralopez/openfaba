import argparse
import csv
import io
import re
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, fields, replace
from difflib import SequenceMatcher
from html import unescape
from pathlib import Path

import requests
from bs4 import BeautifulSoup, Tag

DATA = Path(__file__).parents[1] / "data"
SEEN_PAGES = Path(__file__).parent / ".seen_pages.txt"
TAGS_URL = "https://raw.githubusercontent.com/wansors/myfaba-hacks/main/TAGS.md"
USER_AGENT = "Mozilla/5.0 (compatible; figures-updater)"
# The crawl delay that the stores' robots.txt asks of bots.
SECONDS_BETWEEN_PAGES = 10
FETCH_ATTEMPTS = 3
MIN_SHARE_STILL_LISTED = 0.8
SUGGESTION_THRESHOLD = 0.7

# A product listed in several categories gets the type of the last one.
STORES = {
    "it": {
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/personaggi-sonori/": "Figure",
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/dischi-sonori/": "Disc",
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/libri-con-audiolibro/": "Book",
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/peluche-sonori/": "Plush",
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/giochi/": "Game",
        "https://www.myfaba.it/storie-a-bivi/": "Game",
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/kit-creativi/": "Kit",
        "https://www.myfaba.it/prodotti-sonori/acquista-per-tipologia/contenuti-digitali/": "Digital",
    },
    "es": {
        "https://www.myfaba.es/productos-sonoros/compra-por-tipologia/personajes-sonoros/": "Figure",
        "https://www.myfaba.es/productos-sonoros/compra-por-tipologia/discos-sonoros/": "Disc",
        "https://www.myfaba.es/productos-sonoros/compra-por-tipologia/libros-con-audiolibro/": "Book",
        "https://www.myfaba.es/productos-sonoros/compra-por-tipologia/peluches-sonoros/": "Plush",
        "https://www.myfaba.es/productos-sonoros/compra-por-tipologia/juegos/": "Game",
        "https://www.myfaba.es/contenidos-digitales/": "Digital",
    },
    "fr": {
        "https://www.myfaba.fr/produits-sonores/achetez-par-typologie/personnages-sonores/": "Figure",
        "https://www.myfaba.fr/produits-sonores/achetez-par-typologie/livres-avec-livre-audio/": "Book",
        "https://www.myfaba.fr/produits-sonores/achetez-par-typologie/peluches-sonores/": "Plush",
        "https://www.myfaba.fr/produits-sonores/achetez-par-typologie/jeux/": "Game",
        "https://www.myfaba.fr/produits-sonores/achetez-par-typologie/kits-creatifs/": "Kit",
        "https://www.myfaba.fr/produits-sonores/achetez-par-typologie/contenus-numeriques/": "Digital",
    },
}

BUNDLE_SKU_PREFIX = "BD"
DIGITAL_SKU_PREFIX = "CD"
# The third letter of a SKU is the market it is made for.
HOME_STORES = {"R": "it", "I": "it", "E": "es", "L": "es", "F": "fr"}
MARKET_LANGUAGES = {
    "R": {"Italian", "Italian/English", "English", "Neutral"},
    "I": {"Italian", "Italian/English", "English", "Neutral"},
    "E": {"Spanish", "Catalan", "Basque", "English", "Neutral"},
    "L": {"Spanish", "Latam", "English", "Neutral"},
    "F": {"French", "English", "Neutral"},
    "N": {"Dutch", "English", "Neutral"},
}

TRANSLATIONS = {
    "Italiano": "Italian",
    "Italien": "Italian",
    "Español": "Spanish",
    "Spagnolo": "Spanish",
    "Espagnol": "Spanish",
    "Français": "French",
    "Francés": "French",
    "Francese": "French",
    "Inglés": "English",
    "Inglès": "English",
    "Inglese": "English",
    "Anglais": "English",
    "Catalán": "Catalan",
    "Catalano": "Catalan",
    "Catalan": "Catalan",
    "Olandese": "Dutch",
    "Néerlandais": "Dutch",
    "Euskera": "Basque",
    "Storie e fiabe sonore": "Audio Stories",
    "Historias y cuentos sonoros": "Audio Stories",
    "Cuentos e historias sonoras": "Audio Stories",
    "Contes de fées et histoires sonores": "Audio Stories",
    "Musiche, canzoni e suoni": "Music & Sounds",
    "Música, canciones y sonidos": "Music & Sounds",
    "Musiques, chansons et sons": "Music & Sounds",
    "Filastrocche": "Nursery Rhymes",
    "Attività": "Activities",
    "Actividades": "Activities",
    "Activités": "Activities",
    "Giochi": "Games",
    "Storie a bivi": "Interactive Stories",
    "Faba•Me": "Faba•Me",
}


@dataclass(frozen=True, slots=True)
class Figure:
    figure_id: str = ""
    sku: str = ""
    name: str = ""
    community_name: str = ""
    language: str = ""
    type: str = ""
    content: str = ""
    age_range: str = ""
    duration_minutes: str = ""
    track_count: str = ""
    link_source: str = ""
    brand: str = ""
    author: str = ""
    stores: str = ""
    url_it: str = ""
    url_es: str = ""
    url_fr: str = ""
    image_url: str = ""


ALL_COLUMNS = [f.name for f in fields(Figure)]
TAG_COLUMNS = {"figure_id", "community_name", "track_count", "link_source"}
COLUMNS = {
    "figures.csv": ALL_COLUMNS,
    "games.csv": ALL_COLUMNS,
    "digital.csv": [c for c in ALL_COLUMNS if c not in TAG_COLUMNS | {"type"}],
    "unverified.csv": ["figure_id", "name", "language", "type"],
}


def main() -> None:
    args = parse_args()
    before = read_figures(DATA)
    tags = parse_tags(fetch(TAGS_URL))
    pages = {store: fetch_sitemap(store) for store in STORES}
    listings = {store: fetch_listing(store) for store in STORES}
    if not args.allow_shrink:
        check_listings(before, listings)

    after = update_figures(before, tags, listings, pages)
    write_figures(DATA, after)
    report(before, after)
    report_new_pages(after, pages, SEEN_PAGES)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Update the lists in data/ from their public sources"
    )
    parser.add_argument(
        "--allow-shrink",
        action="store_true",
        help="accept a store that lists far fewer products than before",
    )
    return parser.parse_args()


def update_figures(
    figures: list[Figure],
    tags: list[Figure],
    listings: dict[str, dict[str, Figure]],
    pages: dict[str, set[str]],
) -> list[Figure]:
    figures = merge_manual_links(figures)
    figures = add_tags(figures, tags)
    figures = add_products(figures, merge_listings(listings))
    figures = link_by_name(figures)
    figures = merge_manual_links(figures)
    figures = [_set_stores(_set_link_source(f), listings, pages) for f in figures]
    return sorted(figures, key=lambda f: (not f.figure_id, f.figure_id, f.sku, f.community_name))


def add_tags(figures: list[Figure], tags: list[Figure]) -> list[Figure]:
    result = list(figures)
    claimed: set[int] = set()
    pending = list(tags)
    for is_same in (_same_tag_name, _unnamed_tag, _same_tag_sku):
        unmatched = []
        for tag in pending:
            index = next(
                (i for i, f in enumerate(result) if i not in claimed and is_same(f, tag)), None
            )
            if index is None:
                unmatched.append(tag)
                continue
            claimed.add(index)
            result[index] = _apply_tag(result[index], tag)
        pending = unmatched

    for tag in pending:
        same_id = [
            i for i, f in enumerate(result) if i not in claimed and f.figure_id == tag.figure_id
        ]
        renamed = [i for i in same_id if result[i].language == tag.language] or same_id
        if len(renamed) == 1:
            claimed.add(renamed[0])
            result[renamed[0]] = _apply_tag(result[renamed[0]], tag)
        else:
            claimed.add(len(result))
            result.append(_apply_tag(Figure(), tag))
    return result


def add_products(figures: list[Figure], products: dict[str, Figure]) -> list[Figure]:
    known = {f.sku for f in figures}
    updated = [_overlay(f, products[f.sku]) if f.sku in products else f for f in figures]
    return updated + [product for sku, product in products.items() if sku not in known]


def link_by_name(figures: list[Figure]) -> list[Figure]:
    linked_skus = {f.sku for f in figures if f.figure_id}
    products = [
        f for f in figures if not f.figure_id and f.sku not in linked_skus and f.type != "Digital"
    ]
    tags = [f for f in figures if f.figure_id and not f.sku]
    matches = {
        product: [tag for tag in tags if _same_market(product, tag) and _same_name(product, tag)]
        for product in products
    }
    claims = Counter(tag for candidates in matches.values() for tag in candidates)
    links = {
        candidates[0]: replace(product, link_source="name")
        for product, candidates in matches.items()
        if len(candidates) == 1 and claims[candidates[0]] == 1
    }
    return [_overlay(f, links[f]) if f in links else f for f in figures]


def merge_manual_links(figures: list[Figure]) -> list[Figure]:
    result = list(figures)
    for product in figures:
        if not product.sku or product.community_name:
            continue
        if product.figure_id:
            same_id = [f for f in result if f.figure_id == product.figure_id and not f.sku]
            same_market = [f for f in same_id if _same_market(product, f)]
            tags = same_id if len(same_id) == 1 else same_market
            tags = tags if len(tags) == 1 else []
        else:
            tags = [f for f in result if f.figure_id and f.sku == product.sku]
        if tags:
            result.remove(product)
            result = [_overlay(f, product) if f in tags else f for f in result]
    return result


def merge_listings(listings: dict[str, dict[str, Figure]]) -> dict[str, Figure]:
    by_sku: dict[str, dict[str, Figure]] = defaultdict(dict)
    for store, listing in listings.items():
        for sku, product in listing.items():
            by_sku[sku][store] = product

    merged = {}
    for sku, versions in by_sku.items():
        product = Figure()
        home = HOME_STORES.get(sku[2:3])
        for store in sorted(versions, key=lambda s: (s == home, s == "it", s)):
            product = _overlay(product, versions[store])
        merged[sku] = product
    return merged


def check_listings(figures: list[Figure], listings: dict[str, dict[str, Figure]]) -> None:
    for store, listing in listings.items():
        previous = {f.sku for f in figures if store in f.stores.split(",")}
        if len(previous & listing.keys()) < MIN_SHARE_STILL_LISTED * len(previous):
            raise SystemExit(
                f"myfaba.{store} lists only {len(previous & listing.keys())} of the "
                f"{len(previous)} products it had. Nothing was written; "
                "if that is right, run again with --allow-shrink."
            )


def suggest_links(figures: list[Figure]) -> list[tuple[Figure, Figure]]:
    tags = [f for f in figures if f.figure_id and not f.sku and f.name]
    suggestions = []
    for product in figures:
        if product.figure_id or product.type == "Digital":
            continue
        candidates = [tag for tag in tags if _same_market(product, tag)]
        best = max(candidates, key=lambda tag: _similarity(product, tag), default=None)
        if best and _similarity(product, best) >= SUGGESTION_THRESHOLD:
            suggestions.append((product, best))
    return suggestions


def report(before: list[Figure], after: list[Figure]) -> None:
    for product, tag in suggest_links(after):
        print(f"Maybe {product.sku} '{product.name}' is {tag.figure_id} '{tag.name}'")
    for name in COLUMNS:
        rows = [sum(_file_name(f) == name for f in figures) for figures in (before, after)]
        print(f"{name}: {rows[0]} rows before, {rows[1]} now")


def report_new_pages(figures: list[Figure], pages: dict[str, set[str]], seen_path: Path) -> None:
    seen = set(seen_path.read_text(encoding="utf-8").split()) if seen_path.exists() else set()
    listed = {_slug(url) for f in figures for url in (f.url_it, f.url_es, f.url_fr)}
    new = {url for urls in pages.values() for url in urls if _slug(url) not in listed} - seen
    for url in sorted(new):
        print(f"Not in any list: {url}")
    seen_path.write_text("\n".join(sorted(seen | new)), encoding="utf-8")


def fetch_sitemap(store: str) -> set[str]:
    index = parse_sitemap(fetch(f"https://www.myfaba.{store}/xmlsitemap.php"))
    pages: set[str] = set()
    for url in sorted(url for url in index if "type=products" in url):
        time.sleep(SECONDS_BETWEEN_PAGES)
        pages |= parse_sitemap(fetch(url))
    if not pages:
        raise SystemExit(f"The sitemap of myfaba.{store} has no products. Nothing was written.")
    return pages


def fetch_listing(store: str) -> dict[str, Figure]:
    listing: dict[str, Figure] = {}
    for category, product_type in STORES[store].items():
        url: str | None = category
        while url:
            print(f"Reading {url}")
            html = fetch(url)
            products = parse_products(html, store, product_type)
            if not products:
                raise SystemExit(f"No products found in {url}. Nothing was written.")
            listing |= products
            url = parse_next_page(html)
            time.sleep(SECONDS_BETWEEN_PAGES)
    return listing


def fetch(url: str) -> str:
    for _ in range(FETCH_ATTEMPTS - 1):
        try:
            return _fetch_once(url)
        except (requests.ConnectionError, requests.Timeout) as error:
            print(f"Retrying after: {error}")
            time.sleep(SECONDS_BETWEEN_PAGES)
    return _fetch_once(url)


def _fetch_once(url: str) -> str:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response.text


def parse_sitemap(xml: str) -> set[str]:
    return {unescape(url) for url in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml)}


def parse_tags(markdown: str) -> list[Figure]:
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in markdown.splitlines()
        if line.startswith("|")
    ]
    header = next((row for row in rows if row[0].lower() == "id"), None)
    if header is None or not {"Language", "Figure Name", "SKU"} <= set(header):
        raise SystemExit(f"The table in {TAGS_URL} has changed. Nothing was written.")
    records = [dict(zip(header, row, strict=False)) for row in rows if row[0].isdigit()]
    return [
        Figure(
            figure_id=record[header[0]],
            sku="" if record["SKU"].startswith(DIGITAL_SKU_PREFIX) else record["SKU"],
            community_name=record["Figure Name"],
            language=record["Language"],
        )
        for record in records
    ]


def parse_products(html: str, store: str, product_type: str) -> dict[str, Figure]:
    soup = BeautifulSoup(html, "html.parser")
    products = [
        _parse_product(item, store, product_type) for item in soup.select("li.product-gtm-item")
    ]
    return {p.sku: p for p in products if p.sku and not p.sku.startswith(BUNDLE_SKU_PREFIX)}


def parse_next_page(html: str) -> str | None:
    link = BeautifulSoup(html, "html.parser").select_one('link[rel="next"]')
    return _attribute(link, "href") or None


def read_figures(folder: Path) -> list[Figure]:
    figures = []
    for name in COLUMNS:
        path = folder / name
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        for row in csv.DictReader(io.StringIO(text)):
            figure = Figure(**row)
            if name == "digital.csv":
                figure = replace(figure, type="Digital")
            if name == "unverified.csv":
                figure = replace(figure, community_name=figure.name)
            figures.append(figure)
    return figures


def write_figures(folder: Path, figures: list[Figure]) -> None:
    for name, columns in COLUMNS.items():
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(asdict(f) for f in figures if _file_name(f) == name)
        (folder / name).write_text(buffer.getvalue(), encoding="utf-8", newline="\n")


def _file_name(figure: Figure) -> str:
    if figure.type == "Digital":
        return "digital.csv"
    if figure.type == "Game":
        return "games.csv"
    is_physical = figure.type or figure.sku or figure.track_count
    return "figures.csv" if is_physical else "unverified.csv"


def _set_link_source(figure: Figure) -> Figure:
    if figure.figure_id and figure.sku and not figure.link_source:
        return replace(figure, link_source="reviewed")
    return figure


def _set_stores(
    figure: Figure, listings: dict[str, dict[str, Figure]], pages: dict[str, set[str]]
) -> Figure:
    urls = {"it": figure.url_it, "es": figure.url_es, "fr": figure.url_fr}
    stores = [
        store
        for store, url in urls.items()
        if figure.sku in listings.get(store, {}) or url in pages.get(store, set())
    ]
    return replace(figure, stores=",".join(sorted(stores)))


def _slug(url: str) -> str:
    return url.rstrip("/").rsplit("/", maxsplit=1)[-1]


def _parse_product(item: Tag, store: str, product_type: str) -> Figure:
    def value(field: str) -> str:
        return _attribute(item.select_one(f"input.product-{field}-gtm"), "value")

    images = item.select("div.card-img-container img")
    image = images[-1] if images else None
    sku = value("sku")
    product = Figure(
        sku=sku,
        name=value("name"),
        language=_translate(value("language")),
        type="Digital" if sku.startswith(DIGITAL_SKU_PREFIX) else product_type,
        content=_translate(value("content-add")),
        age_range=_first_match(r"\d+(?:-\d+|\+)", value("age")),
        duration_minutes=_first_match(r"\d+", value("duration")),
        brand=value("brand"),
        author=value("author"),
        image_url=_attribute(image, "src") or _attribute(image, "data-src"),
    )
    url = _attribute(item.select_one("a.card-figure__link"), "href")
    return _overlay(product, Figure(**{f"url_{store}": url}))


def _attribute(tag: Tag | None, name: str) -> str:
    return str(tag.get(name) or "").strip() if tag else ""


def _translate(text: str) -> str:
    if text and text not in TRANSLATIONS:
        print(f"No translation for '{text}'; add it to TRANSLATIONS")
    return TRANSLATIONS.get(text, text)


def _first_match(pattern: str, text: str) -> str:
    match = re.search(pattern, text)
    return match.group() if match else ""


def _overlay(base: Figure, top: Figure) -> Figure:
    return Figure(**(asdict(base) | {k: v for k, v in asdict(top).items() if v}))


def _apply_tag(figure: Figure, tag: Figure) -> Figure:
    if figure.sku and tag.sku and figure.sku != tag.sku:
        print(
            f"{tag.figure_id} is {figure.sku} here but {tag.sku} in TAGS.md; keeping {figure.sku}"
        )
    in_a_store = figure.url_it or figure.url_es or figure.url_fr
    return replace(
        figure,
        figure_id=tag.figure_id,
        sku=figure.sku or tag.sku,
        name=figure.name if in_a_store else tag.community_name,
        community_name=tag.community_name,
        language=(figure.language if in_a_store else "") or tag.language,
        link_source="registry" if tag.sku and figure.sku in ("", tag.sku) else figure.link_source,
    )


def _same_tag_name(figure: Figure, tag: Figure) -> bool:
    return (figure.figure_id, figure.community_name) == (tag.figure_id, tag.community_name)


def _same_tag_sku(figure: Figure, tag: Figure) -> bool:
    return bool(tag.sku) and figure.sku == tag.sku and figure.figure_id in ("", tag.figure_id)


def _unnamed_tag(figure: Figure, tag: Figure) -> bool:
    same_product = not figure.sku or tag.sku in ("", figure.sku)
    return figure.figure_id == tag.figure_id and not figure.community_name and same_product


def _same_market(product: Figure, tag: Figure) -> bool:
    return tag.language in MARKET_LANGUAGES.get(product.sku[2:3], set())


def _same_name(product: Figure, tag: Figure) -> bool:
    return _normalize(product.name) == _normalize(tag.name)


def _similarity(product: Figure, tag: Figure) -> float:
    return SequenceMatcher(None, _normalize(product.name), _normalize(tag.name)).ratio()


def _normalize(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if c.isalnum())


if __name__ == "__main__":
    main()
