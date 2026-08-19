from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


TEXT_DERIVATION_ROLES = {"seed_content"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json_record_info(path: Path) -> tuple[int | None, list[str]]:
    text = path.read_text(encoding="utf-8-sig")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        if "Extra data" not in str(error):
            return None, []
        count = 0
        fields: list[str] = []
        for line in text.splitlines():
            if not line.strip():
                continue
            parsed = json.loads(line)
            count += 1
            if not fields and isinstance(parsed, dict):
                fields = list(map(str, parsed.keys()))
        return count, fields
    if isinstance(value, list):
        fields = list(map(str, value[0].keys())) if value and isinstance(value[0], dict) else []
        return len(value), fields
    if isinstance(value, dict):
        for nested in value.values():
            if isinstance(nested, list):
                fields = list(map(str, nested[0].keys())) if nested and isinstance(nested[0], dict) else []
                return len(nested), fields
        return 1, list(map(str, value.keys()))
    return 1, []


def _jsonl_record_info(path: Path) -> tuple[int, list[str]]:
    count = 0
    fields: list[str] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.strip():
                continue
            parsed = json.loads(line)
            count += 1
            if not fields and isinstance(parsed, dict):
                fields = list(map(str, parsed.keys()))
    return count, fields


def _delimited_record_info(path: Path) -> tuple[int, list[str]]:
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle, delimiter=delimiter)
                count = sum(1 for _ in reader)
                return count, list(reader.fieldnames or [])
        except UnicodeDecodeError:
            continue
    return 0, []


def inspect_source_file(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        record_count, fields = _jsonl_record_info(path)
    elif suffix == ".json":
        record_count, fields = _json_record_info(path)
    elif suffix in {".csv", ".tsv"}:
        record_count, fields = _delimited_record_info(path)
    else:
        record_count, fields = None, []
    return {
        "format": suffix.removeprefix("."),
        "byte_size": path.stat().st_size,
        "sha256": _sha256_file(path),
        "record_count": record_count,
        "fields": fields,
    }


def load_source_registry(path: Path) -> dict[str, Any]:
    registry = json.loads(path.read_text(encoding="utf-8-sig"))
    if registry.get("registry_version") != "1.0.0":
        raise ValueError("지원하지 않는 원천 레지스트리 버전입니다.")
    source_ids = [source.get("source_id") for source in registry.get("sources", [])]
    if not source_ids or len(source_ids) != len(set(source_ids)):
        raise ValueError("source_id가 없거나 중복되었습니다.")
    return registry


def _matching_files(data_root: Path, pattern: str) -> Iterable[Path]:
    yield from sorted(path for path in data_root.glob(pattern) if path.is_file())


def build_source_inventory(registry: dict[str, Any], data_root: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    for source in registry["sources"]:
        source_file_count = 0
        source_record_count = 0
        missing_required_patterns: list[str] = []
        for file_rule in source.get("files", []):
            matches = list(_matching_files(data_root, file_rule["pattern"]))
            if not matches:
                missing_required_patterns.append(file_rule["pattern"])
            for path in matches:
                inspected = inspect_source_file(path)
                relative_path = path.relative_to(data_root).as_posix()
                eligible = bool(
                    source["status"] == "enabled"
                    and file_rule.get("allow_text_derivation", False)
                    and file_rule["role"] in TEXT_DERIVATION_ROLES
                )
                files.append(
                    {
                        "source_id": source["source_id"],
                        "dataset_name": source["dataset_name"],
                        "categories": source["categories"],
                        "source_status": source["status"],
                        "use_policy": source["use_policy"],
                        "license": source["license"],
                        "license_path": source.get("license_path"),
                        "role": file_rule["role"],
                        "eligible_for_text_derivation": eligible,
                        "relative_path": relative_path,
                        **inspected,
                    }
                )
                source_file_count += 1
                if inspected["record_count"] is not None:
                    source_record_count += int(inspected["record_count"])
        sources.append(
            {
                "source_id": source["source_id"],
                "dataset_name": source["dataset_name"],
                "categories": source["categories"],
                "status": source["status"],
                "use_policy": source["use_policy"],
                "license": source["license"],
                "file_count": source_file_count,
                "record_count": source_record_count,
                "missing_patterns": missing_required_patterns,
                "notes": source.get("notes", ""),
            }
        )
    registry_snapshot = json.dumps(registry, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return {
        "inventory_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_root": str(data_root),
        "registry_version": registry["registry_version"],
        "registry_snapshot_sha256": hashlib.sha256(registry_snapshot).hexdigest(),
        "summary": {
            "source_count": len(sources),
            "enabled_source_count": sum(source["status"] == "enabled" for source in sources),
            "blocked_source_count": sum(source["status"] == "blocked" for source in sources),
            "matched_file_count": len(files),
            "text_derivation_file_count": sum(file["eligible_for_text_derivation"] for file in files),
        },
        "sources": sources,
        "files": files,
    }


def write_inventory(path: Path, inventory: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RADAR 원천 자료 인벤토리를 생성합니다.")
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    registry = load_source_registry(args.registry)
    inventory = build_source_inventory(registry, args.data_root)
    write_inventory(args.output, inventory)
    print(json.dumps(inventory["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
