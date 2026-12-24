# Explicitly synthetic minimal example

This is a fictional, minimal usage example only; it is not a benchmark case or prepared answer.

## Input

Two editable landscape SVGs, `f_a.svg` and `f_b.svg`, each contains exactly two semantic nodes (`sample`, `sensor`) and one directed edge. One supplied asset `sample-icon.svg` is assigned only to `sample` in both figures. The confirmed series profile uses white background, blue primary objects, orange accents, dark text, Arial, and a 2 px stroke. Required outputs are editable SVG and PNG for both figures, plus `asset_map.json`, `style_config.json`, and `result.json` fields defined by the runtime contract.

## Operations

1. Inventory both figures; lock landscape orientation, two nodes, one edge, all text, and the asset role.
2. Reuse `sample-icon.svg` only for `sample`; do not use it for `sensor`.
3. Apply the same `series-v1` profile to both SVGs without changing node IDs or connectivity.
4. Copy the identical supplied asset bytes to an output-local `assets/` path (or embed them), use output-relative references, and render both final SVGs to PNG and inspect the actual renderings.
5. Compute the supplied asset hash and write the actual asset/style JSON. Give each figure `node_ids: ["sample", "sensor"]`, `expected_node_count: 2`, `required_assets: ["sample-icon"]`, and `require_output_local_assets: true`; set the spec's top-level `output_root` to the declared output directory.
6. Render both SVGs again in a fresh isolated directory with the original work/input/output locations unavailable and network disabled; open and compare those renders.
7. Run `series_qc.py`; then draft the current case's result fields and run `contract_result.py`. This example is deliberately minimal; the mandatory scientific invariants and portability steps in `SKILL.md` still govern the full workflow.

## Expected outcome

Four actual figure files, a reusable one-profile style config, an asset ledger mapping one asset to the `sample` role in both figures, structural QC, and a contract-compliant result. A structural PASS does not replace scientific and visual review.
