"""Small helpers for AWS tag lists like [{"Key": "Name", "Value": "web"}]."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

REQUIRED_TAGS = {"Environment", "Project", "Owner"}


# Mapping[str, object] also accepts boto3's TagTypeDef dicts.
Tags = Iterable[Mapping[str, object]] | None


def tag_value(tags: Tags, key: str, default: str = "MISSING") -> str:
    for tag in tags or []:
        if tag.get("Key") == key:
            return str(tag.get("Value", default))
    return default


def missing_tags(tags: Tags) -> list[str]:
    present = {str(t.get("Key")) for t in (tags or [])}
    return sorted(REQUIRED_TAGS - present)
