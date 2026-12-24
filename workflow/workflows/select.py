"""Pure selection logic: dedupe and cap new items before translation."""

from workflows.models import RawItem


def dedupe_items(items: list[RawItem]) -> list[RawItem]:
    seen: set[str] = set()
    result: list[RawItem] = []
    for item in items:
        if item.source_url in seen:
            continue
        seen.add(item.source_url)
        result.append(item)
    return result


def select_new_items(
    items: list[RawItem],
    existing: set[str],
    max_per_site: int,
    max_total: int,
) -> list[RawItem]:
    selected: list[RawItem] = []
    per_source: dict[str, int] = {}
    for item in dedupe_items(items):
        if item.source_url in existing:
            continue
        count = per_source.get(item.source_name, 0)
        if count >= max_per_site:
            continue
        if len(selected) >= max_total:
            break
        per_source[item.source_name] = count + 1
        selected.append(item)
    return selected
