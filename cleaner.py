import json
import re
from pathlib import Path
from typing import Any

IN_PATH = "haikyuu_raw.json"          # input (loose or valid JSON)
OUT_PATH = "haikyuu_normalized.json"  # output


def infer_meta(title: str) -> dict:
    t = (title or "").lower()

    # movie
    if "movie" in t:
        return {"kind": "movie", "movie": 1}

    # season 2
    if "second season" in t or re.search(r"\bs2\b", t):
        return {"kind": "season", "season": 2}

    # season 3
    if "third season" in t or "shiratorizawa" in t:
        return {"kind": "season", "season": 3}

    # season 4 parts ("To the Top")
    if "to the top" in t:
        # "2nd season" here is actually part 2 of S4 in your dataset
        if "2nd season" in t or "second season" in t:
            return {"kind": "season", "season": 4, "part": 2}
        return {"kind": "season", "season": 4, "part": 1}

    # default season 1
    return {"kind": "season", "season": 1}


def load_loose_json(path: str) -> list[dict]:
    """
    Accepts:
      - valid JSON array
      - valid single JSON object
      - loose: multiple objects separated by commas/newlines (not wrapped in [])
    Returns a list[dict].
    """
    text = Path(path).read_text(encoding="utf-8").strip()

    # Remove UTF-8 BOM if present
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff").strip()

    # Fast path: try parse as valid JSON
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            return [data]
    except json.JSONDecodeError:
        pass

    # Loose mode: wrap into array
    # Remove a trailing comma at end of file: "{...},\n"
    text2 = re.sub(r",\s*\Z", "", text)

    wrapped = f"[{text2}]"
    data = json.loads(wrapped)

    if not isinstance(data, list):
        raise ValueError("Loose JSON wrapping did not produce a list.")
    return [x for x in data if isinstance(x, dict)]


def sort_episodes_in_place(show: dict) -> None:
    eps = show.get("episodes")
    if not isinstance(eps, list):
        return

    def ep_key(e: Any):
        if not isinstance(e, dict):
            return (999999, 0)
        n = e.get("number")
        try:
            return (0, float(n))
        except Exception:
            return (1, 999999)

    show["episodes"] = sorted(eps, key=ep_key)


def item_sort_key(item: dict):
    # movies last by default
    kind = item.get("kind")
    if kind == "movie":
        return (9, 999, 999)

    season = item.get("season", 999)
    part = item.get("part", 0)
    try:
        season = int(season)
    except Exception:
        season = 999
    try:
        part = int(part)
    except Exception:
        part = 0
    return (0, season, part)


def main():
    raw = load_loose_json(IN_PATH)
    if not raw:
        raise ValueError("No show objects found in input.")

    items = []
    for obj in raw:
        title = obj.get("title", "")
        meta = infer_meta(title)

        normalized = {
            "kind": meta.get("kind"),
            "title": title,
            "id": obj.get("id"),
            "releaseDate": obj.get("releaseDate"),
            "status": obj.get("status"),
            "type": obj.get("type"),
            "thumbnail": obj.get("thumbnail"),
            "episodesCount": obj.get("episodesCount"),
            "episodes": obj.get("episodes", []),
        }

        # attach inferred fields
        for k in ("season", "part", "movie"):
            if k in meta:
                normalized[k] = meta[k]

        # optional: sort episodes ascending
        sort_episodes_in_place(normalized)

        items.append(normalized)

    # optional: sort items by season/part/movie
    items.sort(key=item_sort_key)

    out = {"franchise": "Haikyuu!!", "items": items}

    Path(OUT_PATH).write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote: {OUT_PATH}  (items={len(items)})")


if __name__ == "__main__":
    main()