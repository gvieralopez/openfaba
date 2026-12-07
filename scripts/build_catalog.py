import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import requests

from update_figures import DATA, USER_AGENT, Figure, file_name, read_figures

TEMPLATE = Path(__file__).parent / "catalog_template.html"
CATALOG = Path(__file__).parents[1] / "catalog"
DATA_PLACEHOLDER = "__CATALOG_DATA__"
PARALLEL_DOWNLOADS = 4


def main() -> None:
    figures = read_figures(DATA)
    images = download_images({f.image_url for f in figures if f.image_url}, CATALOG / "images")
    page = CATALOG / "index.html"
    page.write_text(render(figures, images, TEMPLATE.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"{len(figures)} products and {len(images)} pictures. Open {page.as_uri()}")


def render(figures: list[Figure], images: dict[str, str], template: str) -> str:
    items = [
        {key: value for key, value in asdict(f).items() if value and key != "image_url"}
        | {"list": file_name(f).removesuffix(".csv"), "image": images.get(f.image_url, "")}
        for f in figures
    ]
    data = json.dumps(items, ensure_ascii=False, indent=2).replace("<", "\\u003c")
    return template.replace(DATA_PLACEHOLDER, data)


def download_images(urls: set[str], folder: Path) -> dict[str, str]:
    folder.mkdir(parents=True, exist_ok=True)
    ordered = sorted(urls)
    with ThreadPoolExecutor(PARALLEL_DOWNLOADS) as pool:
        paths = pool.map(lambda url: download_image(url, folder), ordered)
        return {
            url: f"{folder.name}/{path.name}"
            for url, path in zip(ordered, paths, strict=True)
            if path
        }


def download_image(url: str, folder: Path) -> Path | None:
    suffix = PurePosixPath(urlsplit(url).path).suffix
    path = folder / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}{suffix}"
    if path.exists():
        return path
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
        response.raise_for_status()
    except requests.RequestException as error:
        print(f"No picture from {url}: {error}")
        return None
    path.write_bytes(response.content)
    return path


if __name__ == "__main__":
    main()
