#!/usr/bin/env python3
"""Deterministic SVG/config/PNG checks for a runtime series-style manifest.

The manifest is created from the CURRENT case, not shipped with this Skill.
Standard library only. Visual and scientific inspection remain mandatory; a PASS
here proves only the explicit structural checks recorded in the JSON report.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import unquote, unquote_to_bytes, urlsplit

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


def inside_root(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


CSS_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE | re.DOTALL)
CSS_IMPORT = re.compile(r"@import\s+(?!url\()\s*(['\"])(.*?)\1", re.IGNORECASE | re.DOTALL)
URL_PRESENTATION_ATTRIBUTES = {
    "clip-path", "color-profile", "cursor", "fill", "filter", "marker",
    "marker-end", "marker-mid", "marker-start", "mask", "stroke",
}


def strip_css_comments(text: str) -> str:
    """Remove CSS comments without treating comment markers inside strings as comments."""
    output: list[str] = []
    index = 0
    quote: str | None = None
    while index < len(text):
        char = text[index]
        if quote is not None:
            output.append(char)
            if char == "\\" and index + 1 < len(text):
                index += 1
                output.append(text[index])
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
            output.append(char)
            index += 1
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            index = len(text) if end < 0 else end + 2
            output.append(" ")
            continue
        output.append(char)
        index += 1
    return "".join(output)


def absolute_file_reference(raw: str) -> bool:
    """Reject machine-specific absolute paths even when they currently exist."""
    return (
        raw.startswith(("/", "\\"))
        or re.match(r"^[A-Za-z]:[\\/]", raw) is not None
        or Path(raw).is_absolute()
    )


def output_reference_audit(root: ET.Element, svg_path: Path, output_root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Audit SVG and CSS render dependencies, excluding ordinary hyperlinks."""
    references: list[dict[str, Any]] = []
    issues: list[str] = []
    output_root = output_root.resolve()
    svg_path = svg_path.resolve()
    source_ids = {
        element.get("id")
        for element in root.iter()
        if element.get("id")
    }
    visited_css: set[Path] = set()
    if not inside_root(svg_path, output_root):
        issues.append(f"output SVG is outside output_root: {svg_path}")
    if not output_root.is_dir():
        issues.append(f"output_root is not a directory: {output_root}")

    def fail(identifier: str, kind: str, raw: str, message: str) -> None:
        issues.append(f"{identifier}: {message}")
        references.append({"id": identifier, "kind": kind, "href": raw, "pass": False})

    def audit(raw_value: str | None, identifier: str, base_dir: Path) -> tuple[tuple[Any, ...] | None, Path | None]:
        if raw_value is None or not raw_value.strip():
            fail(identifier, "missing", "", "missing or empty resource reference")
            return None, None
        raw = raw_value.strip()
        if raw.startswith("#"):
            target = unquote(raw[1:])
            valid = bool(target) and target in source_ids
            references.append({
                "id": identifier, "kind": "internal", "href": raw,
                "target_exists": valid, "pass": valid,
            })
            if not valid:
                issues.append(f"{identifier}: missing internal fragment target: {raw}")
            return ("fragment", str(svg_path), target) if valid else None, None
        if raw.lower().startswith("data:"):
            try:
                data_main = raw.split("#", 1)[0]
                metadata, payload = data_main[5:].split(",", 1)
                encoded = unquote_to_bytes(payload)
                if "base64" in metadata.lower().split(";"):
                    encoded = re.sub(rb"\s+", b"", encoded)
                    decoded = base64.b64decode(encoded, validate=True)
                else:
                    decoded = encoded
                if not decoded:
                    raise ValueError("empty decoded payload")
            except (ValueError, binascii.Error) as exc:
                fail(identifier, "embedded", raw, f"invalid embedded data URI: {exc}")
                return None, None
            digest = hashlib.sha256(decoded).hexdigest()
            references.append({
                "id": identifier, "kind": "embedded", "href": raw,
                "decoded_bytes": len(decoded), "decoded_sha256": digest, "pass": True,
            })
            return ("embedded", digest), None

        windows_drive = re.match(r"^[A-Za-z]:[\\/]", raw) is not None
        parsed = urlsplit(raw)
        if not windows_drive and (parsed.scheme or raw.startswith("//")):
            fail(identifier, "external-uri", raw, f"external URI is not output-local: {raw}")
            return None, None
        raw_path = raw if windows_drive else unquote(parsed.path)
        if not raw_path:
            fail(identifier, "missing", raw, "resource path is empty")
            return None, None
        if absolute_file_reference(raw_path):
            fail(identifier, "absolute-file", raw, f"absolute file references are not relocatable: {raw}")
            return None, None

        resolved = (base_dir / raw_path).resolve()
        local = inside_root(resolved, output_root)
        exists = local and resolved.is_file() and resolved.stat().st_size > 0
        fragment = unquote(parsed.fragment)
        fragment_valid = True
        if exists and fragment:
            try:
                target_root = ET.parse(resolved).getroot()
                target_count = sum(1 for element in target_root.iter() if element.get("id") == fragment)
                fragment_valid = target_count == 1
            except (OSError, ET.ParseError):
                fragment_valid = False
        valid = exists and fragment_valid
        references.append({
            "id": identifier, "kind": "file", "href": raw,
            "resolved": str(resolved), "inside_output_root": local,
            "nonempty_file": exists, "fragment": fragment or None,
            "fragment_target_valid": fragment_valid, "pass": valid,
        })
        if not local:
            issues.append(f"{identifier}: reference escapes output_root: {raw}")
        elif not exists:
            issues.append(f"{identifier}: missing or empty output-local reference: {raw}")
        elif not fragment_valid:
            issues.append(f"{identifier}: missing or duplicate fragment target in referenced document: {raw}")
        if valid and fragment and resolved == svg_path:
            signature: tuple[Any, ...] = ("fragment", str(svg_path), fragment)
        else:
            signature = ("file", str(resolved), fragment)
        return (signature if valid else None), resolved if exists else None

    def audit_css(text: str, identifier: str, base_dir: Path) -> None:
        active_text = strip_css_comments(text)
        matches: list[tuple[int, str, bool]] = []
        for match in CSS_URL.finditer(active_text):
            is_import = active_text[:match.start()].rstrip().lower().endswith("@import")
            matches.append((match.start(), match.group(2), is_import))
        matches.extend((match.start(), match.group(2), True) for match in CSS_IMPORT.finditer(active_text))
        for _, raw, is_import in sorted(matches):
            _, resolved = audit(raw, identifier, base_dir)
            if not is_import or resolved is None or resolved in visited_css:
                continue
            visited_css.add(resolved)
            try:
                nested = resolved.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                fail(identifier, "css", str(resolved), f"cannot read output-local stylesheet: {exc}")
                continue
            audit_css(nested, f"{identifier}@{resolved.name}", resolved.parent)

    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        identifier = element.get("id", f"<{tag}:no-id>")
        if tag in {"image", "use", "feimage"}:
            modern_href = element.get("href")
            legacy_href = element.get("{http://www.w3.org/1999/xlink}href")
            modern_signature, _ = audit(modern_href, identifier, svg_path.parent) if modern_href is not None else (None, None)
            legacy_signature, _ = audit(legacy_href, identifier, svg_path.parent) if legacy_href is not None else (None, None)
            if modern_href is None and legacy_href is None:
                audit(None, identifier, svg_path.parent)
            elif (modern_href is not None and legacy_href is not None
                    and modern_signature != legacy_signature):
                issues.append(f"{identifier}: href and xlink:href resolve to different or invalid resources")
                references.append({"id": identifier, "kind": "mismatched-dual-href", "pass": False})
        if element.get("style"):
            audit_css(element.get("style", ""), f"{identifier}:style-attribute", svg_path.parent)
        for attribute, value in element.attrib.items():
            attribute_name = attribute.rsplit("}", 1)[-1].lower()
            if attribute_name in URL_PRESENTATION_ATTRIBUTES:
                audit_css(value, f"{identifier}:@{attribute_name}", svg_path.parent)
        if tag == "style":
            audit_css("".join(element.itertext()), f"{identifier}:style-element", svg_path.parent)
    return references, issues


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

            if figure.get("require_output_local_assets", False):
                output_root_value = figure.get("output_root", spec.get("output_root"))
                if not isinstance(output_root_value, str) or not output_root_value.strip():
                    check(f"{prefix}: output-local render dependencies", False,
                          "set top-level or per-figure output_root when this check is enabled")
                else:
                    output_root = resolve(base, output_root_value).resolve()
                    references, issues = output_reference_audit(root, output_svg, output_root)
                    check(f"{prefix}: output-local render dependencies", not issues,
                          {"output_root": str(output_root), "references": references, "issues": issues})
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
