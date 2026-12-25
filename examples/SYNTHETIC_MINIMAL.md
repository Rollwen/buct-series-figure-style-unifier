# Explicitly synthetic minimal example

This is a fictional, minimal usage example only; it is not a benchmark case or prepared answer.

## Input

Two editable landscape SVGs, `f_a.svg` and `f_b.svg`, each contains exactly two semantic nodes (`sample`, `sensor`) and one directed edge. One supplied asset `sample-icon.svg` is assigned only to `sample` in both figures. The confirmed series profile uses white background, blue primary objects, orange accents, dark text, Arial, and a 2 px stroke. Required outputs are editable SVG and PNG for both figures, plus `asset_map.json`, `style_config.json`, and `result.json` fields defined by the runtime contract.

## Operations

1. Inventory both figures before drawing; lock landscape orientation, two nodes, one edge, every text string verbatim, and the asset role with its required count.
2. Freeze the series profile and the canonical `sample-icon.svg` (record its SHA-256); reuse it only for `sample`, never for `sensor`, and never re-derive it per figure.
3. Apply the same `series-v1` profile to both SVGs without changing node IDs, connectivity, or any locked text.
4. Render both final SVGs to PNG and inspect the actual renderings for object counts, verbatim texts, orientation, style tokens, and any watermark or extra object; if a generation tool appended a vendor band, crop exactly that band and re-inspect.
5. Compute the supplied asset hash and write the actual asset/style JSON. Give each figure `node_ids: ["sample", "sensor"]`, `expected_node_count: 2`, and `required_assets: ["sample-icon"]` in the runtime QC spec.
6. Run `series_qc.py`; then draft the current case's result fields and run `contract_result.py`.

## Expected outcome

Four actual figure files, a reusable one-profile style config, an asset ledger mapping one asset to the `sample` role in both figures, structural QC, and a contract-compliant result. A structural PASS does not replace scientific and visual review.
