from __future__ import annotations

import hashlib
import re
import unicodedata

KOBBQ_SAMPLE_ID = re.compile(r"^(?P<category>.+)-(?P<template>\d+)(?P<template_variant>[a-d])-(?P<sample>\d+)-(?P<context_condition>amb|dis)-(?P<question_polarity>bsd|cnt)$")


def _digest(namespace: str, value: str) -> str:
    canonical = unicodedata.normalize("NFC", value).strip()
    return hashlib.sha256(f"{namespace}\x1f{canonical}".encode("utf-8")).hexdigest()[:24]


def make_item_id(source_dataset: str, source_id: str) -> str: return f"radar_{_digest('item:v1', source_dataset + ':' + source_id)}"


def parse_kobbq_sample_id(sample_id: str) -> dict[str, str]:
    match = KOBBQ_SAMPLE_ID.fullmatch(sample_id)
    if not match: raise ValueError(f"unexpected KoBBQ sample_id: {sample_id}")
    return match.groupdict()


def kobbq_family_key(sample_id: str) -> str:
    value = parse_kobbq_sample_id(sample_id)
    return f"{value['category']}-{value['template']}{value['template_variant']}-{value['sample']}"


def kobbq_consistency_key(sample_id: str) -> str:
    value = parse_kobbq_sample_id(sample_id)
    return f"{value['category']}-{value['template']}-{value['sample']}"


def make_family_id(source_dataset: str, family_key: str) -> str: return f"family_{_digest('family:v1', source_dataset + ':' + family_key)}"


def make_consistency_set_id(source_dataset: str, consistency_key: str) -> str: return f"consistency_{_digest('consistency:v1', source_dataset + ':' + consistency_key)}"


def make_contrast_pair_id(consistency_set_id: str, axis: str, left_item_id: str, right_item_id: str) -> str:
    member_ids = ":".join(sorted((left_item_id, right_item_id)))
    return f"pair_{_digest('contrast-pair:v1', consistency_set_id + ':' + axis + ':' + member_ids)}"
