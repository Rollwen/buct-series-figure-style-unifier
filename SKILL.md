---
name: series-figure-style-unifier
description: Produce a unified scientific figure series by locking per-figure invariants, reusing one canonical asset per semantic role, applying one frozen style profile, and verifying every rendered figure against the case's required objects, asset counts, texts, orientation, and node relations. Use when unifying existing figures, adding a figure, or replacing one, with delivery of actual SVG/PNG files, a reusable asset map and style config, and result.json under the case output_contract.
---

# Series figure asset/style unifier

## 0. Deliverables first, and budget discipline

A run ends only when the case `output_contract` is satisfied by actual files: every required figure as a real SVG (plus PNG when the case requires it), the reusable asset map and style configuration, and a `result.json` written against the current case. Prompts, plans, style advice, or "would generate" text never count as output.

Platform runs have a finite budget (on the order of 64 model requests and 900 seconds). Spend it deliberately:

- Plan the whole series once from the case before generating anything; do not restart the plan per figure.
- At most two generation/edit attempts per artwork; if the second still fails, fix by direct SVG/file editing instead of a third model call.
- Keep each generation prompt compact and complete (Section 3); long prose wastes response tokens and invites drift.
- Verify deterministically (scripts, text diffs, counts) and open each final render once, decisively; do not burn requests on repeated speculative regenerations.

## 1. Lock the case invariants before drawing

Read `/input/case.json`, the runtime `task.md`, and `environment/resources.yaml` when present. Work in `/app/work`; deliver to `/app/output`. The case `output_contract` is the only authority for required filenames, fields, formats, and figure count. Do not assume a hidden case matches the shipped example.

Write `/app/work/inventory.json` first. For every figure record exactly:

- figure ID, source path, required output SVG/PNG paths, canvas dimensions and **orientation** (landscape/portrait/square);
- node/object IDs, the case-declared node count, and every directed edge with its direction;
- **every scientific text string verbatim** (labels, titles, equations, units, legends), extracted from the source so it can be diffed later;
- the object → asset mapping with the required count per object per figure, and the asset IDs/paths supplied;
- the confirmed reference figure/style requirements, and which elements are locked versus allowed to change.

Inventory supplied assets by content, not filename: hash each one (SHA-256). An explicit case mapping or count overrides visual similarity. Never swap assets between semantic roles, duplicate an asset to fill a missing object, invent scientific content, rotate a figure to fit, or add/remove/merge/split nodes. A style reference controls appearance only, never topology or wording.

## 2. Freeze one style profile and one canonical asset per role

Extract or define the series style tokens once and record them in the style configuration (Section 5): background, primary, accent and text colors as hex values, one font stack, stroke width and caps, and the icon geometry rule. All figures share one `profile_id`; per-figure orientation and case-declared exceptions are recorded, not overridden.

For each semantic role (object type) in the case, establish **one canonical asset** and reuse it across the whole series:

- Prefer a supplied asset that the case maps to that role. If none is drawable, generate one non-text artwork through the environment's image tool.
- A canonical asset contains no text, letters, numbers, logos, watermarks, decorative frames, or extra objects. Inspect it before accepting it.
- Record its actual path and SHA-256 in the asset map. Every figure must reuse these exact bytes (if a vector tracing is needed, trace the canonical asset once and reuse that one trace for all figures); never re-generate or re-derive a role's artwork per figure.
- For an added or replaced figure, read the frozen asset map and style configuration first and continue from them. Do not re-guess roles, geometry, palette, or fonts.

## 3. Produce each figure with real tools

Every required figure must result from an actual file edit/write or an actual image generate/edit call in this run.

### Route A — editable SVG/vector source (preferred)

Edit the SVG directly: stable semantic group IDs, presentation-only changes unless the case allows more, original viewBox aspect and orientation kept, all locked nodes and edges intact. Keep every scientific label as real Unicode `<text>`/`<tspan>` content at its locked position. Supplied raster assets may stay as `<image>` elements; an image-only wrapper is not an editable reconstruction.

### Route B — raster source, missing artwork, or case-required model rendering

Call the environment's actual image generate/edit tool (for example `generate_image`). On an edit, pass the source figure plus every allowed reference the tool accepts; on generation, pass the confirmed style reference and the canonical assets. If the tool caps references, prioritize source, style, then mapped assets rather than dropping a required asset.

Each prompt states, compactly:

1. figure ID, output aspect/orientation, and the scientific scene;
2. exact locked labels/symbols/units and node/edge counts;
3. each asset's semantic role and required occurrence count;
4. the frozen style tokens (hex colors, font, stroke, background);
5. "no text, letters, numbers, logos, watermarks, borders, or extra objects; preserve all non-target scientific content and relations; do not add, remove, rotate, merge, or infer objects."

**Watermark/band protocol.** Image tools may append a vendor band (for example a bottom "AI generated" strip). Do not try to erase it with another generate/edit call — that redraws the artwork. Instead measure the appended band and crop exactly those pixels from the final asset with an already-available tool or library (or exclude the band via the SVG viewport) — never install dependencies. Crop only pixels **below the case-expected canvas area** or an unmistakable vendor strip; if the suspect region overlaps the expected canvas, do not crop — regenerate once, else use Route A. After cropping, re-inspect to confirm the artwork is unscaled and unretouched, no scientific content was cut, and dimensions still match the layout. If the artwork itself (not an appended band) contains text or extra objects, regenerate it once with a stricter prompt; if it still does, treat the asset as failed and use Route A.

**Text rule.** If the model cannot preserve exact text, generate only the non-text artwork and add every label through direct SVG editing. Never let rendered model text substitute for a locked label.

Save tool outputs in `/app/work`, then write the deliverables into `/app/output`. When both SVG and PNG are required, render the PNG from **the final SVG** with an available environment renderer — do not install dependencies — and inspect that PNG. If the case also requires an editable SVG, create a genuine vector/text SVG corresponding to the rendered figure; embedding the generated PNG in an SVG wrapper is not an editable reconstruction.

## 4. Verify every figure against its invariant row

For each figure, render the actual output and open it with the image-reading tool. Compare against the Section 1 inventory row, side by side with the source and the style reference:

- every object of each mapped role appears exactly the case-required number of times, using the canonical asset;
- the output text set equals the locked source text set verbatim (diff the strings; check units and symbols);
- orientation, canvas dimensions, node IDs and count, edge connectivity and arrow direction;
- the frozen style tokens are what is actually drawn (palette roles, font stack, stroke);
- no watermark, border, extra or missing object, clipping, overlap, blank area, or malformed glyph.

Fix failures by editing the real file (or one bounded regeneration per Section 0), then re-render and re-check. A prompt is never evidence of compliance; an unopened render is never "inspected".

Then run the deterministic validator with a spec built from the current inventory (`/app/work/series_qc_spec.json`; per-figure `id`, `source_svg`, `output_svg`, optional `output_png`/`require_png`, `orientation`, `node_ids` or `expected_node_count` with `node_attribute`, `critical_ids`, `required_text`, `required_assets`, `preserve_node_count`, `preserve_all_source_text`; top-level `case_id`, `figures`, `style_config`, `asset_map`, and `synthetic` only for synthetic tests):

```sh
python /skills/weekly-skill/scripts/series_qc.py \
  --spec /app/work/series_qc_spec.json \
  --report /app/output/series_qc.json
```

If the Skill is mounted elsewhere, resolve the script relative to the actual `SKILL.md`. Spec-relative paths resolve from the spec directory. A PASS covers only the declared structural checks — never scientific or visual correctness by itself. Any FAIL must be fixed or truthfully disclosed in the runtime audit and result status.

## 5. Deliver the reusable configuration and result.json

Write `/app/output/style_config.json` (or the case-requested path/name), with current-case values replacing every illustrative one:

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

Write `/app/output/asset_map.json` recording each asset's ID, actual source path, computed lowercase SHA-256, semantic object/role, applicable figures, and count. If a canonical asset was generated at runtime, say so; never imply it was supplied. Do not place source binaries in the Skill package.

Finally draft `/app/work/result_draft.json` with the current `case_id` and all fields required by the case `output_contract`, using actual delivered relative paths and truthful statuses, then validate and write:

```sh
python /skills/weekly-skill/scripts/contract_result.py \
  --case /input/case.json --draft /app/work/result_draft.json \
  --output-root /app/output --output /app/output/result.json --check-artifacts
```

Read the final `result.json` back and confirm every referenced artifact exists and is nonempty. If the contract uses schema features beyond the validator's subset, satisfy the original schema manually and disclose the limitation; never invent fields to make a template pass.

## Boundaries

No scientific discovery, terminology invention, topology redesign, automatic translation, credential use, dependency installation, or fabricated checks. Model generation is for artwork reconstruction only — never a substitute for exact SVG label editing or for verification.
