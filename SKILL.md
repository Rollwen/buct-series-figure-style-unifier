---
name: series-figure-style-unifier
description: Reuse confirmed scientific-figure assets and unify object rendering, icons, color, and typography across an existing, added, or replaced figure series while preserving scientific content, orientation, node counts, and case-specific asset mappings. Use for runtime delivery of editable SVG, PNG previews when requested, reusable asset/style JSON, QC, and result.json under the case output_contract.
---

# Series figure asset/style unifier

## 1. Read the actual case and lock invariants

Read `/input/case.json`, the runtime `task.md`, and `environment/resources.yaml` when present. Work in `/app/work`; deliver to `/app/output`. Treat the case's `output_contract` as the only authority for required filenames, fields, formats, and figure count. Do not assume a hidden case has the same schema as the synthetic example.

Create `/app/work/inventory.json` before drawing. For every figure record:

- case figure ID, source path, required output SVG/PNG paths, dimensions and **landscape/portrait/square orientation**;
- exact scientific text, equations, units, legends, node/object IDs, edge/arrow relations, and the case-declared node count;
- objects that must use a supplied asset, the asset ID/path, allowed count, and target object/stage;
- the confirmed reference figure/style and explicit style requirements;
- elements allowed to change and elements locked.

Inventory supplied assets by content, not filename alone. Hash each source asset. If the case gives an explicit mapping or count, it overrides visual similarity. Never swap assets between semantic roles, duplicate an asset to satisfy a missing object, invent scientific content, rotate a figure to fit, or add/remove/merge/split nodes. A style reference controls appearance only, not topology or scientific wording.

## 2. Produce real files, not advice

Every required figure must result from an actual runtime file edit/write or image generate/edit call. Never return only prompts, a style guide, or suggested code.

Choose the least destructive route:

### A. Editable SVG/vector source (preferred for fidelity)

Use direct SVG/text edits and explicit SVG groups with stable semantic IDs. Reuse supplied vector/raster assets by their mapped object IDs. Change only presentation attributes and allowed geometry. Keep scientific labels as real Unicode `<text>`/`<tspan>` content. Keep the original viewBox aspect/orientation and all locked nodes and edges.

Write the actual output SVG. When PNG is required, render **that same SVG** with an available environment renderer, then inspect the PNG. Do not install dependencies. Supplied raster assets may remain `<image>` elements, but an image-only wrapper is not an editable reconstruction of the figure's scientific objects.

### B. Raster source, missing drawable asset, or explicitly requested model rendering

Call the environment's actual image generate/edit tool (for example `generate_image`) for each required figure or canonical asset. On an edit, pass the source figure and every allowed reference needed in `reference_images`; on generation, pass the confirmed style reference and canonical assets supported by the tool. Respect the tool's reference limit by prioritizing source, style, then mapped assets rather than dropping a required asset.

The complete runtime prompt must state:

1. the exact figure ID, output aspect/orientation and scientific scene;
2. exact locked labels/symbols/units and node/edge counts;
3. each asset's semantic role and required occurrence count;
4. confirmed palette, typography, stroke, icon and background rules;
5. “preserve all non-target scientific content and relations; do not add, remove, rotate, merge, or infer objects.”

For a replacement/addition, generate or draw it against the **already confirmed canonical assets and style**, then freeze those choices for subsequent figures. Do not rely on a seed or prose alone for identity: include the canonical reference in each applicable generate/edit call. If exact text cannot be preserved by the image model, generate only the non-text artwork and add the exact labels through direct SVG editing.

Save actual tool outputs into `/app/work`, then write/copy the required deliverables into `/app/output`. If editable SVG is also required, create a genuine vector/text SVG corresponding to the PNG; do not claim that merely embedding a generated PNG makes all science editable.

**Make every delivered SVG renderable from the output deliverables alone.** For each required raster/vector image, font, or other render dependency, either embed its actual bytes as a data URI or copy the same bytes into an output-local path allowed by the case (for example `/app/output/assets/canonical-reactor.png`) and rewrite every applicable `href`, `xlink:href`, and CSS resource reference. Prefer one shared output-local copy over repeated embedding when the contract permits auxiliary files. A delivered SVG must not depend at view time on `/app/work`, an absolute machine-specific path, an original input location, or a remote URL unless the case explicitly requires that external mechanism. Keep provenance separate from delivery: retain the actual source path/hash in the asset ledger and, when the case schema permits, add an output-relative `delivery_path` whose bytes have the same hash.

## 3. Establish one reusable style and asset ledger

Write `/app/output/style_config.json` using the case-requested location/name if different:

```json
{
  "schema_version": "1.0",
  "series_id": "CURRENT_CASE_SERIES",
  "profile_id": "series-v1",
  "palette": {"background": "#FFFFFF", "primary": "#3568B8", "accent": "#D97941", "text": "#17212B"},
  "typography": {"font_family": "Arial, sans-serif", "label_size": 16, "title_size": 20},
  "stroke": {"width": 2, "linecap": "round", "linejoin": "round"},
  "icon_rules": {"geometry": "same canonical geometry for the same semantic role"},
  "figures": [{"id": "CURRENT_FIGURE", "profile_id": "series-v1", "orientation": "landscape"}]
}
```

Replace every illustrative value with current-case values. Use role-based hex colors, one declared font stack, consistent stroke/icon rules, and one `profile_id` shared by all series figures. Preserve per-figure orientation and case-specified exceptions explicitly instead of silently overriding them.

Write `/app/output/asset_map.json`:

```json
{
  "schema_version": "1.0",
  "assets": [{
    "asset_id": "CURRENT_ASSET_ID",
    "source_path": "RELATIVE_OR_ABSOLUTE_RUNTIME_SOURCE",
    "sha256": "COMPUTED_LOWERCASE_SHA256",
    "object_id": "CURRENT_SEMANTIC_OBJECT_ID",
    "used_as": "CURRENT_STAGE_OR_ROLE",
    "figures": ["CURRENT_FIGURE"],
    "count": 1
  }]
}
```

Reuse this ledger for additions/replacements. If a canonical asset was generated at runtime, record its actual output path and hash and identify its source as generated; never imply it was supplied. Do not place source binaries in the Skill package.

## 4. Inspect, correct, and validate the actual outputs

For each figure, read the output SVG source and inspect the actual PNG/render with the image-reading tool. Check side by side against source and reference:

- scientific meaning, exact labels/symbols/units, all locked annotations and legends;
- orientation, dimensions, node count, connectivity, arrow direction and object identity;
- required asset-to-object mapping and occurrence count;
- cross-series object geometry, icon vocabulary, palette roles, font stack, sizes and stroke treatment;
- clipping, overlap, blank output, malformed glyphs and unintended extra objects;
- output-only portability: every render dependency is embedded or inside `/app/output`, with no broken-image placeholder or missing resource.

If a check fails, edit/regenerate the actual figure and inspect it again. Do not mark a prompt as proof that the generated image complies. Do not claim visual inspection if no rendered output was opened.

Before finalizing, copy only the declared `/app/output` deliverables into a fresh isolated directory or container. The original `/app/work`, `/input`, and `/app/output` locations must be unavailable to the isolated renderer, and network access must be disabled; merely copying files while leaving those locations readable is not sufficient. Render every SVG there and open the isolated renders. Where PNG is required, compare them with the delivered PNGs; otherwise compare against the original render/source. Scientific content and appearance must remain unchanged. A successful render in the original `work`/`output` sibling layout, or one that can fall back to absolute paths or network resources, is not portability evidence. If isolation exposes a broken reference, copy or embed the same asset bytes, update only the resource references, rerender, and repeat the inspection.

Create `/app/work/series_qc_spec.json` from the **current** inventory. The validator supports per-figure `id`, `source_svg`, `output_svg`, optional `output_png`, `require_png`, `orientation`, `node_ids` or `expected_node_count` with `node_attribute`, `critical_ids`, `required_text`, `required_assets`, `preserve_node_count`, `preserve_all_source_text`, and `require_output_local_assets`. Set top-level `output_root` to the actual `/app/output` and set `require_output_local_assets: true` for each final SVG that must be output-local (normally every final SVG). The validator checks the SVG and `<image>`, `<use>`, `<feImage>`, inline CSS `url(...)`, and CSS `@import` dependencies: internal fragments need exactly one target, embedded data must have a nonempty decodable payload, and files must use nonempty output-relative paths inside the root. Absolute paths and remote URIs fail even if currently readable; local stylesheets are scanned recursively, and dual `href` declarations must resolve to the same resource. If the case explicitly requires an external mechanism, record that exception and use the contract's required check plus isolated rendering rather than forcing a contradictory validator failure. Other top-level keys are `case_id`, `figures`, `style_config`, and `asset_map`; set `synthetic` only for a synthetic test. This reference check supplements rather than replaces the network-disabled isolated render and visual inspection.

Run:

```sh
python /skills/weekly-skill/scripts/series_qc.py \
  --spec /app/work/series_qc_spec.json \
  --report /app/output/series_qc.json
```

If the Skill is mounted differently, resolve the script relative to the actual `SKILL.md`. Relative paths in the spec resolve from the spec directory. A validator PASS covers only declared structural/config checks, never scientific/visual correctness by itself. Any FAIL must be fixed or disclosed in the runtime audit and result status required by the case.

## 5. Write result.json last from the real contract

Draft `/app/work/result_draft.json` with the current `case_id` and **all** fields required by this case's `output_contract`, using actual delivered relative paths and truthful statuses. Do not reuse the synthetic example's fields. Validate and write:

```sh
python /skills/weekly-skill/scripts/contract_result.py \
  --case /input/case.json --draft /app/work/result_draft.json \
  --output-root /app/output --output /app/output/result.json --check-artifacts
```

Read the final JSON and confirm every referenced artifact exists and is nonempty. If the contract cannot be parsed by the provided subset validator, manually satisfy its exact schema and disclose that limitation; never invent fields to make a generic template pass.

## Boundaries

No scientific discovery, terminology invention, topology redesign, automatic translation, credential use, dependency installation, or fabricated checks. Model generation is appropriate for raster/artwork reconstruction, not as a substitute for exact SVG label editing or for verification.
