#!/usr/bin/env python3
"""Deterministic SVG/config/PNG checks for a runtime series-style manifest.

The manifest is created from the CURRENT case, not shipped with this Skill.
Standard library only. Visual and scientific inspection remain mandatory; a PASS
here proves only the explicit structural checks recorded in the JSON report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?$")


def resolve(base: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else base / path


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def svg_info(path: Path) -> tuple[ET.Element, dict[str, int], list[str], tuple[float, float]]:
    root = ET.parse(path).getroot()
    ids: dict[str, int] = {}
    texts: list[str] = []
    for element in root.iter():
        identifier = element.get("id")
        if identifier:
            ids[identifier] = ids.get(identifier, 0) + 1
        if element.tag.rsplit("}", 1)[-1] == "text":
            texts.append("".join(element.itertext()))
    width = number(root.get("width"))
    height = number(root.get("height"))
    view_box = root.get("viewBox", "").replace(",", " ").split()
    if (width is None or height is None or width <= 0 or height <= 0) and len(view_box) == 4:
        width, height = float(view_box[2]), float(view_box[3])
    if width is None or height is None or width <= 0 or height <= 0:
        raise ValueError(f"{path}: missing usable width/height or viewBox")
    return root, ids, texts, (width, height)


def number(raw: str | None) -> float | None:
    if raw is None:
        return None
    match = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)", raw)
    return float(match.group(1)) if match else None


def orientation(size: tuple[float, float]) -> str:
    width, height = size
    if abs(width - height) <= max(width, height) * 0.01:
        return "square"
    return "landscape" if width > height else "portrait"


def normalized_orientation(raw: str) -> str:
    aliases = {"horizontal": "landscape", "vertical": "portrait"}
    return aliases.get(raw.lower(), raw.lower())


def png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"{path}: not a valid PNG with an IHDR header")
    return struct.unpack(">II", header[16:24])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True, help="Runtime series QC manifest")
    parser.add_argument("--report", type=Path, required=True, help="JSON report to write")
    args = parser.parse_args()
    base = args.spec.resolve().parent
    spec = load_json(args.spec)
    checks: list[dict[str, Any]] = []

    def check(name: str, passed: bool, detail: Any) -> None:
        checks.append({"name": name, "pass": bool(passed), "detail": detail})

    try:
        figures = spec["figures"]
        if not isinstance(figures, list) or not figures:
            raise ValueError("spec.figures must be a nonempty list")
    except (KeyError, TypeError, ValueError) as exc:
        check("manifest", False, str(exc))
        figures = []

    figure_ids: set[str] = set()
    output_sizes: dict[str, tuple[float, float]] = {}
    for index, figure in enumerate(figures):
        fid = figure.get("id", f"figure[{index}]") if isinstance(figure, dict) else f"figure[{index}]"
        prefix = f"figure {fid}"
        if not isinstance(figure, dict):
            check(prefix, False, "entry must be an object")
            continue
        figure_ids.add(fid)
        try:
            output_svg = resolve(base, figure["output_svg"])
            root, ids, texts, size = svg_info(output_svg)
            output_sizes[fid] = size
            check(f"{prefix}: SVG exists and parses", True, str(output_svg))
            check(f"{prefix}: SVG has editable objects", any(
                element.tag.rsplit("}", 1)[-1] in {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text"}
                for element in root.iter()
            ), "at least one vector or text element")
            expected_orientation = normalized_orientation(figure["orientation"])
            actual_orientation = orientation(size)
            check(f"{prefix}: orientation", actual_orientation == expected_orientation,
                  {"expected": expected_orientation, "actual": actual_orientation, "size": size})
            check(f"{prefix}: unique IDs", all(count == 1 for count in ids.values()),
                  {key: value for key, value in ids.items() if value != 1})

            node_ids = figure.get("node_ids", [])
            if node_ids:
                missing = [node for node in node_ids if ids.get(node) != 1]
                check(f"{prefix}: declared nodes", not missing,
                      {"expected": len(node_ids), "missing_or_duplicate": missing})
                if "expected_node_count" in figure:
                    check(f"{prefix}: declared node count", len(node_ids) == figure["expected_node_count"],
                          {"expected": figure["expected_node_count"], "declared": len(node_ids)})
            if "expected_node_count" in figure and ("node_attribute" in figure or not node_ids):
                attribute = figure.get("node_attribute", "data-node")
                actual = sum(1 for element in root.iter() if element.get(attribute) is not None)
                check(f"{prefix}: counted SVG nodes", actual == figure["expected_node_count"],
                      {"expected": figure["expected_node_count"], "actual": actual, "attribute": attribute})

            for required_id in figure.get("critical_ids", []):
                check(f"{prefix}: critical ID {required_id}", ids.get(required_id) == 1,
                      "exactly one output element with this ID")
            visible = "\n".join(texts)
            for required_text in figure.get("required_text", []):
                check(f"{prefix}: required text {required_text!r}", required_text in visible,
                      "exact substring in SVG text")

            if figure.get("source_svg"):
                source_svg = resolve(base, figure["source_svg"])
                _, source_ids, source_texts, source_size = svg_info(source_svg)
                check(f"{prefix}: source/output orientation", orientation(source_size) == actual_orientation,
                      {"source": orientation(source_size), "output": actual_orientation})
                changed = [node for node in figure.get("critical_ids", []) if source_ids.get(node) != 1 or ids.get(node) != 1]
                check(f"{prefix}: critical IDs preserved", not changed, changed)
                if figure.get("preserve_node_count", False):
                    attribute = figure.get("node_attribute", "data-node")
                    source_root = ET.parse(source_svg).getroot()
                    source_count = sum(1 for element in source_root.iter() if element.get(attribute) is not None)
                    output_count = sum(1 for element in root.iter() if element.get(attribute) is not None)
                    check(f"{prefix}: source/output node count", source_count == output_count,
                          {"source": source_count, "output": output_count, "attribute": attribute})
                if figure.get("preserve_all_source_text", False):
                    missing_text = [text for text in source_texts if text not in texts]
                    check(f"{prefix}: source text preserved", not missing_text, missing_text)

            output_png = figure.get("output_png")
            if figure.get("require_png", False) and not output_png:
                check(f"{prefix}: PNG required", False, "output_png is absent")
            if output_png:
                png_path = resolve(base, output_png)
                dimensions = png_size(png_path)
                check(f"{prefix}: PNG exists and has IHDR", dimensions[0] > 0 and dimensions[1] > 0,
                      {"path": str(png_path), "dimensions": dimensions})
                check(f"{prefix}: PNG orientation", orientation(dimensions) == actual_orientation,
                      {"svg": actual_orientation, "png": orientation(dimensions)})
        except (KeyError, OSError, ValueError, ET.ParseError) as exc:
            check(prefix, False, str(exc))

    style_path_value = spec.get("style_config")
    if style_path_value:
        try:
            style_path = resolve(base, style_path_value)
            style = load_json(style_path)
            profile_id = style["profile_id"]
            if not isinstance(profile_id, str) or not profile_id:
                raise ValueError("style profile_id must be nonempty")
            palette = style["palette"]
            typography = style["typography"]
            bad_colors = {key: value for key, value in palette.items()
                          if not isinstance(value, str) or not HEX_COLOR.match(value)}
            check("style: palette colors", not bad_colors, bad_colors)
            check("style: font family", isinstance(typography.get("font_family"), str)
                  and bool(typography["font_family"].strip()), typography.get("font_family"))
            entries = {entry.get("id"): entry for entry in style["figures"]}
            check("style: one entry per figure", set(entries) == figure_ids and len(entries) == len(figures),
                  {"expected": sorted(figure_ids), "actual": sorted(entries)})
            for fid, entry in entries.items():
                check(f"style: {fid} profile", entry.get("profile_id") == profile_id, entry.get("profile_id"))
                if fid in output_sizes:
                    expected = normalized_orientation(entry.get("orientation", ""))
                    check(f"style: {fid} orientation", expected == orientation(output_sizes[fid]), expected)
        except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
            check("style config", False, str(exc))

    asset_path_value = spec.get("asset_map")
    if asset_path_value:
        try:
            asset_map = load_json(resolve(base, asset_path_value))
            assets = asset_map["assets"]
            asset_ids: set[str] = set()
            for asset in assets:
                aid = asset["asset_id"]
                check(f"asset {aid}: unique ID", aid not in asset_ids, aid)
                asset_ids.add(aid)
                source = resolve(base, asset["source_path"])
                actual_hash = sha256(source)
                check(f"asset {aid}: source hash", actual_hash == asset["sha256"].lower(),
                      {"expected": asset["sha256"], "actual": actual_hash})
                check(f"asset {aid}: positive count", isinstance(asset.get("count"), int)
                      and asset["count"] > 0, asset.get("count"))
                unknown = sorted(set(asset["figures"]) - figure_ids)
                check(f"asset {aid}: known figures", not unknown, unknown)
            for figure in figures:
                required = set(figure.get("required_assets", []))
                mapped = {asset["asset_id"] for asset in assets if figure["id"] in asset["figures"]}
                check(f"figure {figure['id']}: required assets", required <= mapped,
                      sorted(required - mapped))
        except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
            check("asset map", False, str(exc))

    report = {
        "schema_version": "1.0",
        "case_id": spec.get("case_id"),
        "synthetic": bool(spec.get("synthetic", False)),
        "pass": bool(checks) and all(item["pass"] for item in checks),
        "scope": "Declared structural/config checks only; not a substitute for visual/scientific review.",
        "checks": checks,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"{'PASS' if report['pass'] else 'FAIL'}: {args.report} ({len(checks)} checks)")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
