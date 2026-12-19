# FigureSpec and evidence contract

The renderer executes an explicit `figure_spec.json`; it does not infer a scientific question from a filename. Create the specification after reading the actual case, data dictionary, materials and output contract. The JSON below is an **illustrative Iris example**, not an organizer answer.

```json
{
  "spec_version": "scientific-figure-spec/v1",
  "case_id": "example-iris-scatter",
  "sources": {
    "iris": {
      "type": "csv",
      "path": "bezdekIris.data",
      "source_url": "https://archive.ics.uci.edu/static/public/53/iris.zip",
      "has_header": false,
      "columns": ["sepal_length_cm", "sepal_width_cm", "petal_length_cm", "petal_width_cm", "class"],
      "delimiter": ",",
      "encoding": "utf-8",
      "missing_values": [""]
    }
  },
  "figures": [
    {
      "figure_id": "petal-length-width",
      "kind": "scatter",
      "source": "iris",
      "title": "Petal dimensions by Iris species",
      "x": {"column": "petal_length_cm", "label": "Petal length", "unit": "cm", "scale": "linear"},
      "y": {"column": "petal_width_cm", "label": "Petal width", "unit": "cm", "scale": "linear"},
      "group": {"column": "class", "label": "Species"},
      "caption": "Each point is one flower; species are distinguished by color and marker shape.",
      "export": {"formats": ["png", "svg", "pdf"], "width_in": 4.5, "height_in": 3.2, "dpi": 300, "min_font_pt": 7}
    }
  ]
}
```

## Read-only profile and plan

Before defining figures, a specification may contain only `spec_version`, `case_id` and `sources`. Run `python <skill-dir>/scripts/scientific_viz.py profile --case <case.json> --spec <figure_spec.json>` to print a deterministic JSON source profile. It reuses the real CSV/SQLite loaders and exposes source IDs, case-relative paths, SHA256, row/column counts, column missing/non-finite/distinct counts and numeric ranges. It does not infer scientific semantics, choose a chart, create an output directory or write `result.json`.

With complete `figures`, run `python <skill-dir>/scripts/scientific_viz.py plan --case <case.json> --spec <figure_spec.json>`. The command executes the same source preparation, figure calculations, contract normalization and deliverable selector as render, without creating files. Its stdout includes:

- `render_ready` and `completion_blockers`;
- each figure's ID, kind, source, filters, effective mapping and export defaults;
- `render_generated`, `audit_generated`, `agent_required`, `predicted_deliverables` and `required_not_enumerated`;
- `missing_result_values`, `result_value_errors` and checks deferred to render/audit/visual review.

`agent_required` lists original `required_files` that neither render nor audit can create; these require genuine case-specific content, not placeholders. Unknown required result values and additional required files are completion blockers but do not prevent an honest provisional render. `plan` does not execute real exports, hash them, validate the fully generated result, inspect fonts visually or establish scientific validity. Save redirected profile/plan JSON only under the work directory, outside the future output.

Referenced source columns are checked before chart parsing. A nonexistent x/y/group/category/value/filter/heatmap variable raises `MISSING_FIELD` with its figure, role and column; this is distinct from a real missing observation and does not change authorized exclusion rules.

## Sources

- `sources` is an object mapping stable source IDs to adapters.
- CSV/text adapter fields: `type="csv"`, `path`, `has_header`, optional `columns`, `delimiter`, `encoding`, `missing_values`. Paths resolve relative to the case file and must remain inside that directory tree. Never modify the source.
- SQLite adapter fields: `type="sqlite"`, `path`, `query`, optional `source_url`. The connection is read-only and query-only. Only one `SELECT` or `WITH ... SELECT` statement is accepted. Save the query in provenance.
- `source_url` is optional provenance, not permission to fetch during rendering. Rendering uses the actual local file.
- A figure may define `filters`: a list of `{column, op, value}` objects. Supported operators are `eq`, `ne`, `in`, `lt`, `lte`, `gt`, `gte`. `in` requires a JSON array and preserves that array in evidence; its members may include multiple values and explicit `null`. An empty `in` array selects no rows and therefore fails the figure's nonempty-data check rather than being broadened. Every filter is saved in the ledger and caption. No implicit top-N, sampling, deduplication or outlier deletion is performed.
- Missing or non-finite values required by a chart cause a failure by default. A case-authorized figure may set `allow_exclude_invalid=true`; excluded source row IDs and the reason must then appear in the ledger and caption.

## Shared figure fields

Every figure requires `figure_id`, `kind`, `source`, `title`, `caption` and `export`. Use lowercase ASCII letters, digits and hyphens in IDs. Output names are derived from the ID, not free paths.

`export` requires:

- `formats`: a nonempty subset of `png`, `svg`, `pdf`;
- `width_in`, `height_in`: final physical dimensions;
- `dpi`: at least 300 for PNG;
- `min_font_pt`: minimum intended font size, at least 7 by default;
- optional `placement_width_in`: the actual downstream display width. It defaults to `width_in`; the evidence records `placement_scale = placement_width_in / width_in` and `effective_min_font_pt = min_font_pt × placement_scale`. Explicitly declaring a placement with effective font below 7 pt raises `PLACEMENT_FONT_TOO_SMALL`. This arithmetic gate does not replace re-layout and visual inspection at the target width; do not label a wide figure as single-column-ready merely by increasing font sizes;
- optional `font_families`: a nonempty ordered fallback list of real Matplotlib font family names (default `["DejaVu Sans"]`). For example, `["DejaVu Sans", "Noto Sans SC"]` retains DejaVu for Latin and uses installed CJK coverage when available. Matplotlib missing-glyph warnings are blocking render/audit errors; declaring a font name is not itself proof of coverage.

The renderer uses an explicit non-interactive Matplotlib backend, fixed dimensions, constrained layout, a white background, editable SVG text with a fixed `svg.hashsalt`, and TrueType PDF fonts requested. Do not use tight bounding boxes when exact final dimensions matter. The audit reopens actual files and checks pixel size, PNG resolution metadata/nonblank content, SVG XML/editable text/physical size, and PDF page/MediaBox/xref/trailer/startxref/EOF structure. For the certified current-Matplotlib Type42 classic indirect-object output, it also resolves the Type0/CIDFontType2/FontDescriptor/FontFile2 resource chain and ToUnicode reference and records the actual BaseFont; damaged or dangling font resources fail with `PDF_FONT_RESOURCE`. It also calls the real `render_figure` again in a temporary directory and compares every requested PNG/SVG/PDF byte-for-byte. These checks do not parse every possible PDF object-stream dialect, decode every font program, prove correct substitution or Unicode coverage, replace representative-page visual inspection, or certify scientific correctness and journal acceptance.

## Chart-specific mappings

### `scatter`

Requires quantitative `x` and `y`. Optional `group={column,label}` creates a stable color and marker mapping. Every point writes its source row ID, raw x/y and plotted x/y to the ledger. Use marker shape as redundant encoding; color alone is insufficient. Log scales require `scale="log"` and strictly positive values unless authorized exclusions are explicit.

Scatter defaults to `alpha=0.60`, fixed marker area and no edge-based hiding of density. It never jitters, samples, deduplicates or changes coordinates. Structured statistics, plot data and the ledger record `unique_xy_count`, `coincident_extra_rows`, `coincident_rows_involved`, `max_coincident_n`, corresponding within-group counts, and cross-group shared-site/row/pair counts. Captions disclose the exact counts and limitation. `tables/statistics.json` writes scatter/line `groups` as ordered records with `category` and integer `n`, rather than an ambiguous name-to-count mapping. Every scatter displays total n; when exact coincidence exists, the subtitle also reports unique x–y sites and maximum rows per site. Grouped scatter/line legends are placed by measuring actual marker/line collisions for four corner candidates in display coordinates, then minimizing collision count, area and a fixed corner order; zero collision is not guaranteed for every possible dense dataset. Before export, actual visible text extents are checked against fixed figure bounds. A deterministic constrained-layout rectangle iteration may correct clipping without changing canvas dimensions; unrecoverable overflow raises `LAYOUT_CLIPPED` instead of exporting a clipped figure. Alpha can reveal density layering but cannot make coincident observations individually visible.

### `line`

Requires `x`, `y`, optional `group`. Line `x` **must explicitly declare** `type` as `numeric`, `temporal` or `category`; there is no inference or fallback between types. Examples are `{"column":"time","type":"temporal","label":"Time","scale":"linear"}` and `{"column":"dose","type":"numeric","label":"Dose","scale":"linear"}`. Temporal values are parsed row by row as ISO dates/datetimes (`Z` is accepted). A malformed/missing required x value fails by default; only `allow_exclude_invalid=true` permits excluding that row, with its source row ID and parse reason in the ledger/caption. Category x preserves first-observed category order. Log x is available only for positive numeric values. Sorting is explicit: set `sort_x=true` only when connecting the ordered observations is scientifically meaningful. Never connect across missing observations without disclosing it. Each point is ledgered. Groups receive distinct line styles and markers.

### `bar`

Requires `category={column,label}`, `value={column,stat,label,unit}` and `error`. Supported statistics are `mean` and `count`. For `mean`, `error` is one of:

```json
{"kind": "sd", "ddof": 1}
```

```json
{"kind": "se", "ddof": 1}
```

```json
{"kind": "none"}
```

Optional `show_n` is boolean and **defaults to true**. When true, every bar displays its exact integer sample size as `n=<integer>` outside the error range (above the upper end for a nonnegative bar and below the lower end for a negative bar); with `error.kind="none"`, the label is instead beyond the bar end. The axis range explicitly includes the error extents, annotation anchors and label clearance so negative bars and large errors are not clipped. The title has a short second line such as `Error bars: SD (ddof=1); n outside error range`, `Error bars: SE (ddof=1); n outside error range`, or `Error bars: None; n outside bar ends`. With `show_n=false`, no n labels are drawn and the second line truthfully says `n not shown on bars`. The complete error definition, exact n values and whether labels are actually drawn remain in the generated caption. `show_n`, the subtitle, annotation text/anchors and axis limits are also recomputed into plot data; `show_n` and each bar's label state enter statistics and the public visual-ledger mapping/elements.

For example, a mean bar mapping with sample SD and visible sample sizes is:

```json
{
  "figure_id": "response-by-arm",
  "kind": "bar",
  "source": "measurements",
  "title": "Mean response by arm",
  "category": {"column": "arm", "label": "Arm"},
  "value": {"column": "response", "stat": "mean", "label": "Mean response"},
  "error": {"kind": "sd", "ddof": 1},
  "show_n": true,
  "caption": "Bars show arithmetic means; labels give exact group sample sizes.",
  "export": {"formats": ["png"], "width_in": 4.5, "height_in": 3.2, "dpi": 300, "min_font_pt": 7}
}
```

This fragment requires a real declared `measurements` source containing `arm` and numeric `response`; it does not invent those data. The ledger records group, n, aggregate, SD/SE and source row IDs. Bars use a zero baseline. No p-values or significance stars are invented. If the case supplies a tested statistical result, preserve its exact source and definition separately rather than recomputing it with an unstated method.

### `histogram`

Requires `value={column,label,unit}` and `bins` (a positive integer or an explicit ordered list of edges). Optional `group` is deliberately not used for overlapping bars; create separate figures or panels when group distributions are required. The ledger stores every bin edge, count and contributing source row IDs. Density is off unless `density=true` is explicitly requested; the caption must state the choice. A generated subtitle reports verified total n, bin count, equal- or variable-width edges, and counts versus density.

### `boxplot`

Requires `value={column,label,unit}` and optional `group={column,label}`. The ledger stores n, quartiles, median, whisker limits and outlier row IDs using the declared percentile method. At least one valid observation and one drawable box/visual element are mandatory; authorized exclusion of every value is a `NO_DATA` failure, not a successful empty chart. A generated subtitle states the 1.5×IQR observed-extrema whisker rule and exact group n; the full definition remains in the caption. A boxplot summarizes a distribution; it must not be described as an error bar or confidence interval.

### `heatmap`

Requires `variables`: a list of at least two numeric column names, plus `label` and optional `unit` metadata. It computes Pearson correlations with pairwise-complete observations and records the exact n for every cell. Each pair is divided by its max-absolute value before centering and dot products, avoiding overflow at scales such as `1e308`; all intermediates must remain finite, and only an overshoot within the documented floating-point rounding tolerance may be clamped to [-1, 1]. Set `show_n=true` to print n beside r. The color scale is fixed to [-1, 1], a generated subtitle defines Pearson r and pairwise-complete n, and the caption states pairwise completeness and any axis abbreviation key. For every cell, the renderer computes sRGB relative luminance from the actual coolwarm background, evaluates black and white annotation contrast, selects the higher-contrast color, and records both candidates and the chosen ratio in structured evidence. This check does not replace final-size visual inspection or certify every color-vision condition. Constant columns or fewer than two paired rows fail explicitly.

### Physical category budget for scatter/line/bar/boxplot

Every categorical encoding is checked separately: scatter/line/boxplot group labels, line categorical-x labels, and bar category labels. Let `W = width_in × 72` be final width in points and `F = min_font_pt`. The conservative limits are `floor(W / 24)` categories and `floor(W / (0.60 × F))` total Python characters across that encoding's labels. Exceeding either raises `CATEGORY_BUDGET`. The renderer never silently keeps a Top-N subset. These limits intentionally reject crowded encodings before export; use a wider final figure or a scientifically justified explicit filter/new figure instead. A normal three-species Iris encoding (`Iris-setosa`, `Iris-versicolor`, `Iris-virginica`) fits the illustrative 4.5-inch, 7-pt export.

## Output files

The renderer writes:

- each requested figure under `figures/`;
- `captions/<figure_id>.md` from verified structured values plus the supplied interpretation;
- `tables/plot-data.json` and `tables/statistics.json`;
- `evidence/provenance.json`, `evidence/environment.json`, `evidence/visual-ledger.json`, `evidence/run.log` and `evidence/accessibility.json`;
- `code/scientific_viz.py` and `code/reproduce.py`, both byte-exact copies of the renderer actually executing, plus `code/figure_spec.json`, a byte-exact copy of the current input specification rather than a normalized/reserialized substitute. `reproduce.py` is the unified rerun entrypoint and accepts exactly the same `profile`/`plan`/`render`/`audit` CLI; it is **not** permission for an Agent to substitute a separately written or visually different plotting implementation;
- `snapshots/<source_id>/<case-relative-path>` for **every** declared source, including a source not selected by a figure. Source IDs must be safe single path components, every destination remains below `output/snapshots`, and colliding/case-aliased destinations are blocking errors;
- `evidence/reproduction.json`, recording the original case/specification SHA256 values, byte-identical renderer/reproduce code paths and hashes, specification path, every source's case-relative path plus snapshot path/SHA256, relative-path render/audit argument arrays through `code/reproduce.py`, and the Python/NumPy/Matplotlib/Pillow/font prerequisites;
- `evidence/output-contract.json`, the normalized JSON copy of the inline or external contract;
- `evidence/manifest.json`, whose SHA256 entries cover every core evidence file, normalized contract, reproduction record, both byte-identical code entrypoints, copied specification, every source snapshot, caption and requested figure output. The manifest cannot hash itself and therefore is not one of its own entries;
- a provisional, contract-projected `result.json` with a nonterminal `partial`-equivalent status.

The public `result.json` is projected from internal evidence through the case's original `output_contract`; internal `figures`/`analysis`/`environment` fields are not imposed when the contract forbids them. With `additionalProperties:false`, only declared properties are emitted, recursively including nested figure/source/analysis objects. Audit checks public references only when their fields are actually permitted and present; complete internal provenance and evidence checks remain mandatory. `change_records` maps to internal changes, and `run_status` is an alias for status. If an otherwise unknown required property has no generated source, the case may supply its exact value explicitly at top-level `spec.result_values`; generated fields cannot be overridden and unknown values are never guessed.

When permitted by the schema and not bounded by `maxItems`, `deliverables` is the normalized, safety-checked, duplicate-free union of all generated artifacts (including `result.json`, both code entrypoints and the manifest itself) and every original `output_contract.required_files` entry. With `maxItems`, the public list is instead a deterministic priority projection that never exceeds the bound:

1. `result.json`;
2. each figure in FigureSpec order as one atomic bundle containing every declared format in its declared order followed by `captions/<figure_id>.md`;
3. `code/scientific_viz.py`, `code/reproduce.py`, `code/figure_spec.json`;
4. `tables/plot-data.json`, `tables/statistics.json`;
5. `evidence/provenance.json`, `evidence/reproduction.json`, `evidence/manifest.json`, `evidence/environment.json`, `evidence/visual-ledger.json`, `evidence/output-contract.json`, `evidence/run.log`, `evidence/accessibility.json`;
6. additional required-only paths in lexical order, then source snapshots in lexical order, then all remaining eligible non-figure paths in lexical order.

A figure bundle that cannot fit is omitted whole; a lower-priority phase may not reintroduce individual formats or its caption through `required_files`. Render and audit call the same selector and require identical results. The projection reaches `minItems` or raises an explicit `CONTRACT_FAIL`, including when the available unique safe paths cannot satisfy it; no placeholder is fabricated. The recursive schema validator still applies `items` and every other supported constraint to the selected array.

`maxItems` constrains only this public enumeration. It never removes actual generated evidence, reduces the manifest, or relaxes `required_files`: audit checks **all** original required files regardless of whether they appear in `deliverables`, and omission of lower-priority optional evidence from the public list is not itself a failure. An additional required file is not fabricated: it must really exist by audit. On a first audit only, a listed `validation.json` may be pending solely when that exact path is an original required file produced by the current audit; the successful or failed audit must really write it before returning. Every other listed deliverable must already be a real output-contained file.

A schema may be direct or wrapped by exactly one of `schema`, `result_schema`, `result`, `result.json`, `result_json`; repeated identical aliases are accepted, conflicting aliases or mixing wrappers with direct constraints fail. An external contract's case-relative path and source SHA256 enter provenance, and its normalized snapshot is rechecked on audit. The audit implements the documented JSON Schema subset (`type`, `required`, `properties`, `items`, `enum`, `const`, numeric/string/array bounds, `pattern`, and `additionalProperties`) plus `required_files`. Unsupported constraints are explicit failures, never silently ignored. Public figure/source lists, provenance figure IDs and output formats must be unique, complete and exactly match FigureSpec. The public deliverable list must be duplicate-free and exactly match the shared bounded selector; duplicates cannot substitute for missing entries or complete figure bundles.

## Reproduction inputs and environment

The validated runtime is Python 3.12.14, NumPy 2.5.3, Matplotlib 3.11.2 and Pillow 12.3.0, using the Agg backend and packages from their official Python distributions. Prefer platform-preinstalled packages identified by `environment/resources.yaml`; no installation or network access is needed during rendering. In a separate local environment that lacks them and permits installation, run `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`. Other versions are not certified for byte-identical exports.

Run the recorded `rerun.render_command` and then `rerun.audit_command` argument arrays from the original case directory. Replace `<original-output>` and `<new-empty-output>` with non-absolute paths as documented in the record; no machine-specific absolute path is embedded in the commands. The original byte-identical case file and case-relative source tree must be present. The copied specification remains bound to that case through `--case`.

Byte-for-byte rerender comparisons still require the **recorded Python, NumPy, Matplotlib and Pillow versions and the same font environment** (installed font files, family fallback/discovery configuration and Matplotlib font cache). Matching only a font-family name is insufficient. Byte identity is not promised across different operating systems, dependency versions or font environments. Source snapshots exist to bind exact input provenance and detect substitution; they are not scientific conclusions, do not independently validate the original source, and must never be cited as scientific findings.

## Audit and final status

Run:

```bash
python <skill-dir>/scripts/scientific_viz.py audit --case <actual-case.json> --spec <work-directory>/figure_spec.json --output <candidate-output>
```

The audit reloads the source, recomputes plot data/statistics/ledger/captions (including bar `show_n`, subtitles, n-label anchors and axis limits), exactly regenerates environment/accessibility/run-log evidence, and compares both `code/scientific_viz.py` and `code/reproduce.py` with the running renderer and each other, `code/figure_spec.json` with the current input specification, and every source snapshot with its actual current source **byte-for-byte**. It also regenerates the reproduction record, verifies renderer/reproduce identity and the complete evidence-manifest hash chain, checks result references and required files, performs real temporary rerenders/content comparisons, and validates the result contract before writing deterministic `validation.json`. If `required_files` lists `validation.json`, that one audit-generated file is deliberately satisfied by the final write rather than required to pre-exist; the first successful audit therefore succeeds and an identical repeat audit remains byte-identical. An audit failure also writes its real failure report. Every other required file must already exist. Success selects a contract-supported terminal value (`success` for a `success/partial/failed` enum, or `complete` for a `complete/partial` enum). Failure selects `failed` when supported, otherwise `partial`; it never leaves a success claim. Both `status` and `run_status` are transitioned only when present. A pre-existing different audit report is not overwritten. A nonzero exit is a blocking failure until fixed or honestly delivered with the contract-supported failure/partial state.

For an audit failure caused only by a missing additional required file or an editable contract-permitted content field, move the failed `validation.json` into an audit-history directory outside the output, add the genuine content, and rerun audit in the same output. Preserve the historical failure and do not enumerate it as a final deliverable. If case, spec, source or renderer changed, preserve the entire old candidate and render into a new empty directory because its hash-bound evidence is no longer valid. A different existing audit report is never overwritten or deleted to bypass this rule.

The report distinguishes `checked`, `failed` and `not_checked`. Rendering and palette heuristics do not prove causal claims, experimental validity, full accessibility or compliance with an unspecified journal.
