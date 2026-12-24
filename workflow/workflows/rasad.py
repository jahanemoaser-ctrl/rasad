"""Rasad workflow: fetch -> dedupe -> translate -> publish to WordPress."""

import asyncio

import mistralai.workflows as workflows

from workflows.activities import (
    check_existing,
    fetch_source,
    publish_item,
    translate_item,
)
from workflows.models import RasadInput, RasadReport, RawItem, TranslatedItem
from workflows.select import select_new_items
from workflows.sources import SOURCES


@workflows.workflow.define(name="rasad-publish")
class RasadWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, input: RasadInput) -> RasadReport:
        errors: list[str] = []
        fetched_results = await asyncio.gather(
            *(fetch_source(source) for source in SOURCES),
            return_exceptions=True,
        )
        items: list[RawItem] = []
        for source, result in zip(SOURCES, fetched_results):
            if isinstance(result, Exception):
                errors.append(f"{source.name}: {result}")
            elif result.error:
                errors.append(f"{source.name}: {result.error}")
            else:
                items.extend(result.items)

        all_urls = [item.source_url for item in items]
        existing: set[str] = set()
        if all_urls:
            existing = set(await check_existing(all_urls))

        new_items = select_new_items(
            items,
            existing,
            max_per_site=input.max_per_site,
            max_total=input.max_total,
        )

        translated: list[TranslatedItem] = []
        for item in new_items:
            try:
                translated.append(await translate_item(item))
            except Exception as exc:
                errors.append(f"translate {item.source_url}: {exc}")

        published = 0
        if not input.dry_run:
            for item in translated:
                try:
                    result = await publish_item(item)
                    if result.status in ("published", "draft", "duplicate"):
                        published += 1
                except Exception as exc:
                    errors.append(f"publish {item.source_url}: {exc}")

        return RasadReport(
            sources=len(SOURCES),
            fetched=len(items),
            existing=len(existing),
            translated=len(translated),
            published=published,
            errors=errors,
        )
