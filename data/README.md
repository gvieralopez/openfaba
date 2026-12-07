# FABA figures

| List | What it has |
| --- | --- |
| [`figures.csv`](figures.csv) | Figures, discs, books, plush toys and kits, including those no longer sold |
| [`games.csv`](games.csv) | Games and interactive stories. The stores say that games only work with FABA+ |
| [`digital.csv`](digital.csv) | Audio sold as a download. It is not a physical product, so it has no figure ID |
| [`unverified.csv`](unverified.csv) | IDs of the community registry for which we found no physical product |

**Do you own something from `unverified.csv`?** Please open an issue with a picture, so that we can
move it to `figures.csv`. Some of these IDs may only be audio of the MyFaba app.

**Do you own a figure without `image_url`?** A photo taken by you is welcome too, in an issue.

## Columns

| Column | Meaning |
| --- | --- |
| `figure_id` | The 4 digits in the NFC tag and in the `K####` folder of the box. Empty if unknown |
| `sku` | Product code in the stores. Empty if unknown, or if it is only sold with a FABA box |
| `name`, `community_name` | Name in the stores, and name in the community registry |
| `language` | Language of the audio according to the stores, or else of the community registry |
| `type`, `content`, `age_range`, `duration_minutes`, `brand`, `author` | As given by the stores |
| `track_count` | Number of tracks in a FABA box |
| `link_source` | How we know that the figure ID and the SKU go together, see below |
| `stores` | Stores that had it in the last update. Empty if none did |
| `url_it`, `url_es`, `url_fr` | Last known link in each store. Kept when the product is withdrawn, so it may be dead. For some older products, it is an archived copy of the page |
| `image_url` | Last known picture, hosted by the store |

A figure ID can appear in several rows (regional versions), and so can a SKU (packs of two discs).

The stores do not publish figure IDs, so each `link_source` has a different certainty:

- `registry`: the community registry gives the SKU of that figure ID.
- `reviewed`: the names are similar, and a person checked other evidence.
- `name`: the product and the figure have the same name and market. Not checked one by one.

## Known errors

The stores give the wrong language for these products, and the lists copy it:

| Product | `language` says | Should be |
| --- | --- | --- |
| `0025` Africa in musica (`FFR30011`) | French | Italian, going by its SKU |
| Les chansons d'Élé l'éléphant (`FFF30023`) | Spanish | French |

## Sources

- Figure IDs, community names and some SKUs: the
  [tag registry](https://github.com/wansors/myfaba-hacks/blob/main/TAGS.md) of
  [myfaba-hacks](https://github.com/wansors/myfaba-hacks), by wansors and contributors (GPL-3.0).
  They are combined here with the other sources and updated by a script.
- Product details: the [Italian](https://www.myfaba.it), [Spanish](https://www.myfaba.es) and
  [French](https://www.myfaba.fr) MyFaba stores.
- Details of some older products: copies of the store pages in the
  [Wayback Machine](https://web.archive.org).
- Track counts: a FABA box, read once in February 2026. Newer figures have none.

This is an independent project, not affiliated with or endorsed by FABA. Product names, brands and
pictures belong to their owners; pictures are linked, not copied.

## License

The lists are licensed under the [GNU GPL v3.0](LICENSE), like the registry they build on. The
rest of the repository is MIT.
