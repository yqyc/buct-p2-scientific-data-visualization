# FigureSpec, task acceptance and evidence contract

The renderer executes an explicit `figure_spec.json`; it does not infer a scientific question from a filename or automatically understand arbitrary natural language. Create the specification after reading the actual case, task, data dictionary, materials and output contract. The JSON below is an **illustrative Iris example**, not an organizer answer. Its acceptance quotes refer to the illustrative task statement “Plot petal length against petal width by species, and show the axis labels Petal length (cm) and Petal width (cm).”

This reference describes the current **V5 development candidate**. Statements assigned to V3 below identify historical introductions or experiments; they are not claims of complete V5 regression, an official score or official improvement, or universally successful layout.

A complete spec with `figures` must also contain top-level `acceptance`. The sources-only `profile` exception is described below.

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
  ],
  "acceptance": {
    "version": "scientific-viz-acceptance/v1",
    "requirements": [
      {
        "id": "petal-scatter-mapping",
        "source": {
          "document": "illustrative-task.md",
          "quote": "Plot petal length against petal width by species"
        },
        "kind": "json_schema",
        "path": "code/figure_spec.json",
        "pointer": "/figures",
        "schema": {
          "type": "array",
          "minItems": 1,
          "maxItems": 1,
          "prefixItems": [
            {
              "type": "object",
              "required": ["figure_id", "kind", "x", "y", "group"],
              "properties": {
                "figure_id": {"const": "petal-length-width"},
                "kind": {"const": "scatter"},
                "x": {"type": "object", "required": ["column"], "properties": {"column": {"const": "petal_length_cm"}}},
                "y": {"type": "object", "required": ["column"], "properties": {"column": {"const": "petal_width_cm"}}},
                "group": {"type": "object", "required": ["column"], "properties": {"column": {"const": "class"}}}
              }
            }
          ]
        }
      },
      {
        "id": "petal-axis-text",
        "source": {
          "document": "illustrative-task.md",
          "quote": "show the axis labels Petal length (cm) and Petal width (cm)"
        },
        "kind": "svg_text",
        "path": "figures/petal-length-width.svg",
        "contains": ["Petal length (cm)", "Petal width (cm)"]
      }
    ]
  }
}
```

The illustrative task does not request a species display sequence, so this example deliberately omits `group.order`; the optional-order contract below is used only when an explicit order is scientifically or task justified.

## Read-only profile and plan

Before defining figures, a specification may contain only `spec_version`, `case_id` and `sources`. Run:

```bash
python <skill-dir>/scripts/scientific_viz.py profile --case <case.json> --spec <figure_spec.json>
```

This **sources-only profile exception** requires neither `figures` nor `acceptance`. It reuses the real CSV/SQLite loaders and prints deterministic JSON containing source IDs, case-relative paths, SHA256, row/column counts, column missing/non-finite/distinct counts and numeric ranges. It does not infer scientific semantics, choose a chart, create an output directory or write `result.json`.

For numeric profile extrema, V5 recognizes Python/NumPy integers and signed decimal integer strings without a binary-float round trip, **subject to the runtime Python integer-string digit limit**. An integer minimum/maximum remains a JSON integer when conversion to a finite float would overflow or change its value; an exactly representable integer extremum retains the historical float representation. Other numeric parsing and the distinct/missing counts are unchanged. A decimal string beyond the active limit (for example, `sys.int_max_str_digits` on affected runtimes) preserves the established non-finite profile accounting instead of aborting the whole source load; operations that require an exact integer retain their explicit rejection/error behavior. Successful Python `int` arithmetic is arbitrary precision, but input parsing is not an unlimited-digit promise.

With complete `figures` and `acceptance`, run:

```bash
python <skill-dir>/scripts/scientific_viz.py plan --case <case.json> --spec <figure_spec.json>
```

A legacy complete spec with figures but no acceptance fails `plan`, `render` and `audit` with `REQUIREMENTS_MISSING`; do not treat the sources-only exception as backward compatibility for complete specs.

`plan` executes the same source preparation, figure calculations, contract normalization, effective-required-file projection and deliverable selector as render, without creating output files. Its stdout includes:

- `render_ready` and `completion_blockers`;
- each figure's ID, kind, source, filters, effective mapping and export defaults;
- `render_generated`, `audit_generated`, `agent_required`, `predicted_deliverables` and `required_not_enumerated`;
- `missing_result_values`, `result_value_errors` and checks deferred to render/audit/visual review;
- `acceptance.status`, `acceptance.summary` and itemized `acceptance.results`.

Plan evaluates requirements against available in-memory documents produced by real source preparation: `code/figure_spec.json`, `tables/plot-data.json`, `tables/statistics.json`, `evidence/visual-ledger.json` and `evidence/accessibility.json`. Real SVG, final `result.json`, provenance and Agent-supplied files are not yet trustworthy targets and are marked `not_checked/deferred`. An evaluable failed requirement makes `render_ready=false`, adds a completion blocker and exits nonzero after printing the plan; fix it before export. Other completion blockers and deferred items can remain in a render-ready plan, but they are not passes and still block final success.

`agent_required` lists effective required files that neither render nor audit can create; these require genuine case-specific content, not placeholders. Unknown required result values and additional required files are completion blockers but do not prevent an honest provisional render. `plan` does not execute real exports, hash them, validate the fully generated result, inspect fonts visually or establish scientific validity. Save redirected profile/plan JSON only under the work directory, outside the future output.

Referenced source columns are checked before chart parsing. A nonexistent x/y/group/category/value/filter/heatmap variable raises `MISSING_FIELD` with its figure, role and column; this is distinct from a real missing observation and does not change authorized exclusion rules.

## Mandatory task acceptance

### Transcription responsibility and common fields

Set `acceptance.version` exactly to `scientific-viz-acceptance/v1`; `requirements` must be a nonempty array. Transcribe each assertion from the actual task and supporting case materials, not from values observed in current renderer output. Do not convert placeholders into expected values or use output-derived `const` values to make a check pass. If the original requirement is ambiguous or cannot be represented, report that limitation and obtain clarification rather than inventing meaning.

Every requirement contains:

- `id`: a unique lowercase ASCII ID using letters, digits and interior hyphens;
- `source`: exactly `{document, quote}`, both nonempty strings, locating the human task source and its relevant verbatim quote;
- `kind`: exactly `json_schema` or `svg_text`;
- `path`: one safe output-relative POSIX target path, without absolute paths, backslashes, empty/`.`/`..` components or escape; `validation.json` is forbidden as a target.

Unknown requirement or acceptance fields are rejected. There is no optional/skip flag: every requirement is mandatory. `source.document/quote` is for human review only; it does not drive calculations, demonstrate complete transcription or natural-language understanding, and does not automatically add the quoted task document to the provenance/hash chain. Changing acceptance changes the hash-bound FigureSpec and therefore requires a preserved old candidate and a new empty render directory.

Each `acceptance.path` joins the effective required-file union described under **Output files**. The renderer does not invent an acceptance-only Agent file, and naming such a file does not add it to the renderer-generated core-evidence manifest.

### `json_schema`

The exact fields are `id/source/kind/path/pointer/schema`; `path` must end in `.json`. The evaluator resolves `pointer` against the JSON document and applies `schema` to the selected value. A missing document or pointer target is not skipped.

Pointers use RFC 6901:

- the empty string `""` selects the whole document; a nonempty pointer starts with `/`;
- `~0` decodes to `~` and `~1` decodes to `/`; other `~` escapes are invalid;
- on an object, a numeric token is an object key; on an array, it is an index;
- array indices allow `0` or a nonzero digit followed by digits, but forbid leading zeros, negative values and `-`;
- a missing key/index or traversal through a scalar produces `REQUIREMENT_TARGET_MISSING` at execution.

Prefer stable keys. If using an array index such as `/figures/0`, include a `figure_id` assertion in that same figure parent-object schema so reordering cannot silently change the asserted identity.

Acceptance and `output_contract` share the same non-resolving JSON Schema checker. Supported constraining keys are `type`, `required`, `properties`, `items`, `prefixItems`, `enum`, `const`, `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `minLength`, `maxLength`, `minItems`, `maxItems`, `pattern` and `additionalProperties`; `title`, `description`, `$schema`, `$id`, `examples` and `default` are accepted as non-constraining annotations. `additionalProperties` may be boolean or a schema. Unknown constraints fail rather than being ignored; in acceptance their code is `REQUIREMENTS_UNSUPPORTED`.

For an array, each present position covered by `prefixItems` is checked against its corresponding schema. Only tail elements beyond the prefix use `items`; without `items`, that tail is not automatically constrained. Use `minItems`/`maxItems` when exact length matters. Without `prefixItems`, `items` applies to every element as in the legacy subset.

There is no remote resolution, `$ref`, combinational schema (`oneOf`/`anyOf`/`allOf`/`not`), expression evaluation, floating-point tolerance or unordered keyed-set comparison. Ordered `prefixItems`, explicit lengths and scalar/object schemas must express the requirement within this boundary.

For a task-specified category sequence, transcribe it into `group.order` (scatter/line/boxplot) or `category.order` (bar) and assert that declaration with `const` in `code/figure_spec.json`. When ordered statistics are also required, assert the corresponding `tables/statistics.json` `groups` array with exact `minItems`/`maxItems` and `prefixItems`, fixing each position's category/group identity and required values rather than accepting an unordered set. These checks do not prove rendered order: `svg_text.contains` has no node-order semantics, so use independent SVG structure/order inspection and final-size PNG review for legend/tick order. Never derive the expected order from the renderer's current output or add an order assertion to a task that states none.

### `svg_text`

The exact fields are `id/source/kind/path/contains`; `path` must be a `.svg` export declared by the corresponding FigureSpec figure. `contains` is a nonempty array of unique, nonempty, case-sensitive strings. Every string must occur in at least one individual editable `<text>` node.

The check joins only that node's own `itertext()`, so text inside its `tspan` children is included. It does **not** concatenate across separate text nodes, collapse whitespace, perform Unicode normalization, use OCR or inspect rasterized pixels. It does not prove that matched text is visible, unclipped, collision-free or correctly rendered in PNG/PDF. Those questions still require layout gates, format audit and final-size visual inspection.

For potentially wrapped categorical ticks, never force the full original name into one `svg_text` assertion. Declare task/source-derived full category identity and any required order in JSON (`category.order`/`group.order`, plus exact ordered statistics schemas when needed). Independently parse each `xtick_N` group after rendering, inspect every visible line, and reconstruct that tick's text nodes in document order to verify ordered lossless recovery of its original full name; never concatenate across different ticks. Global per-line `contains` matches alone do not establish category identity or order. Use task-declared line strings as per-line requirements only when the task actually declares them—never reverse-engineer expected line breaks from current renderer output. If the task strictly requires the continuous full name within one `<text>` while multiline wrapping is permitted or necessary, that strict requirement cannot be certified by this matcher/export combination; report the limitation rather than silently substituting weaker matches.

### Acceptance status and error codes

Acceptance reports use `checked`, `failed` and `not_checked`; only `checked` is a pass. Summary status is `failed` if any item failed, otherwise `not_checked` if any item remains deferred, otherwise `checked`.

| Code | Meaning |
|---|---|
| `REQUIREMENTS_MISSING` | A complete figures spec omitted mandatory acceptance. |
| `REQUIREMENTS_INVALID` | Acceptance structure, version, fields, IDs, source, path, pointer escapes or schema shape is invalid. |
| `REQUIREMENTS_UNSUPPORTED` | The assertion kind or a recursive schema keyword is outside the supported subset. |
| `REQUIREMENT_TARGET_MISSING` | An actual required target file or selected JSON Pointer value is missing. |
| `REQUIREMENT_TARGET_INVALID` | An actual JSON/SVG target cannot be read/parsed as the required document type. |
| `REQUIREMENT_FAILED` | The target exists but its schema or SVG-text assertion failed. |

### Render and audit terminal gates

Render first runs the same available in-memory acceptance preflight as plan. It exports into a staging directory, re-reads actual staged JSON/SVG targets and evaluates them again; final `result.json` semantics and Agent-supplied targets remain deferred. Any executed failure aborts the render, cleans staging and does not commit output. A committed render is still provisional and `partial`: it does not mean every acceptance item passed.

Audit performs `task_requirements` only after source reload and recomputation, public references, effective required files, real export inspection, fresh byte-for-byte rerender, manifest verification and success-candidate output-contract validation. It evaluates against verified actual documents, real SVGs and the success-candidate result with no deferral allowed. Failure writes itemized acceptance evidence in `validation.json` and transitions the public result to a contract-supported failed/partial value. Identical repeated success or failure reports are byte-deterministic; a different existing report is never overwritten.

These assertions and the renderer's source-recomputing self-audit do not replace independent task-coverage review, independent statistical reimplementation, scientific/causal review or final visual inspection. The stable audit check ID `independent_recomputation` denotes that same-renderer source-recomputing self-audit; it is not evidence of an independent implementation or external reviewer.

When the original task/contract or an effectiveness claim relies on an independent checker, the corresponding evidence delivery must contain the real checker implementation, its exact runnable entrypoint and actual results, with a claim/coverage matrix and limitations. The checker must not be confused with the byte-identical `reproduce.py` copy or the renderer's self-audit. Do not invent a complete hash or claim portable independent validation from missing/inaccessible artifacts; hash only actual bytes and record unperformed or unavailable checks as `not_checked`/`not_computed` as applicable. Unless the original contract requires otherwise, this conditional packaging rule does not add a runtime dependency or mandatory acceptance item.

## Sources

- `sources` is an object mapping stable source IDs to adapters.
- CSV/text adapter fields: `type="csv"`, `path`, `has_header`, optional `columns`, `delimiter`, `encoding`, `missing_values`. Paths resolve relative to the case file and must remain inside that directory tree. Never modify the source.
- SQLite adapter fields: `type="sqlite"`, `path`, `query`, optional `source_url`. The connection is read-only and query-only. Only one `SELECT` or `WITH ... SELECT` statement is accepted. Save the query in provenance.
- `source_url` is optional provenance, not permission to fetch during rendering. Rendering uses the actual local file.
- A figure may define `filters`: a list of `{column, op, value}` objects. Supported operators are `eq`, `ne`, `in`, `lt`, `lte`, `gt`, `gte`. `in` requires a JSON array and preserves that array in evidence; its members may include multiple values and explicit `null`. An empty `in` array selects no rows and therefore fails the figure's nonempty-data check rather than being broadened. Every filter is saved in the ledger and caption. No implicit top-N, sampling, deduplication or outlier deletion is performed.
- Missing or non-finite values required by a chart cause a failure by default. A case-authorized figure may set `allow_exclude_invalid=true`; excluded source row IDs and the reason must then appear in the ledger and caption.

For filters, V5 compares two explicit integer-form operands as arbitrary-precision Python `int` for every operator, including recursive `in`. That arbitrary-precision arithmetic begins only after successful parsing and remains subject to the runtime decimal digit limit described above; over-limit input is not silently coerced to float and is not claimed to be accepted. A JSON numeric mixed integer/float comparison preserves the integer operand and uses Python's exact int/float comparison rather than coercing both operands to float. Adjacent integers above `2**53` therefore do not merge in these paths. This is filter/profile behavior, not a claim of arbitrary-precision chart coordinates or statistics.

CSV `Row.file_line` is the 1-based **physical start line** of a record. V5 derives it from streaming `csv.reader.line_num` and the previous record's end line for both header and headerless input, including quoted multiline fields. Logical `row-00000N` IDs remain record indices, and exclusion evidence uses the physical start line rather than logical-row arithmetic. SQLite rows have no file line and retain `file_line=null`.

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

### Explicit observed-category order

Scatter, line and boxplot `group` objects accept optional `order`; bar `category` accepts the same optional field. It must be a nonempty JSON array whose entries are unique, nonblank strings. For example:

```json
"group": {
  "column": "catalyst_family",
  "label": "Catalyst formulation",
  "order": ["Control", "Low promoter", "High promoter"]
}
```

```json
"category": {
  "column": "arm",
  "label": "Arm",
  "order": ["Control", "Low promoter", "High promoter"]
}
```

After explicit filters and all authorized invalid-value/category exclusions, the declared list must exactly equal the **actual observed category set**. A missing observed category, an extra unobserved category, duplicates, an empty list, blank/non-string entries or a non-array value raises `CATEGORY_ORDER`. The renderer does not append omitted categories, retain empty legend entries or delete data to make the list fit. If filters leave only two categories, the declaration must contain exactly those two; `order` is not a filter.

Without an `order` key, the existing historical alphabetical group/category ordering is returned unchanged and no `order: []` or other mapping field is introduced. This preserves the no-order branch rather than redefining its default. Explicit order has these scopes:

- scatter/line: drives `statistics.groups`, color/marker/linestyle assignment, render artist order and legend order, without reordering `plot_data.points`, element/source row IDs, raw/plotted values or the established `sort_x` behavior;
- boxplot: drives boxes/statistics, x positions, styles, subtitle n sequence and ticks, without changing each group's distribution statistics or member/outlier source-row order;
- bar: drives categories, bars/statistics, x positions, n annotations and ticks, without changing aggregates, errors, n, member source rows or zero baseline.

`group.order` does not reorder line categorical-x, which remains first-observed; there is no new `x.order`. Histogram and heatmap gain no category-order semantics from this field.

Every nonblank category string is literal, including `__all__` and other underscore-prefixed names. Groupedness is determined by the presence of the `group` mapping, not by a category's spelling. A real `__all__` category is preserved in order declarations, scatter/line point groups, statistics, the visual ledger, legends and boxplot ticks. Genuinely ungrouped output retains the historical public `All` label and internal compatibility behavior. When an underscore-prefixed category would be hidden by Matplotlib's automatic legend discovery, the renderer binds explicit artists and labels; this does not replace independent SVG-order and final-PNG inspection.

### Typed category identity and collision-only public labels

V5 uses adapter-value type plus value as the internal category identity for scatter/line groups, categorical line x positions, bar categories and boxplot groups. Different SQLite storage classes with the same spelling, such as `INTEGER 1` and `TEXT '1'`, therefore remain different groups even though their legacy string spellings are both `1`; grouping and source-row membership never depend on a generated display label.

A separate public label map is built for each figure after its filters and authorized exclusions. **Ordinary labels do not change.** Only typed values participating in an actual legacy-spelling collision receive deterministic typed labels such as `1 [INTEGER]` and `1 [TEXT]`. A noncolliding user category that literally resembles a generated suffix keeps its ordinary label and is reserved against generated-name reuse. If a generated candidate is already occupied, V5 uses a stable 12-hex-digit SHA256 identity fallback, with a deterministic numeric suffix only if still necessary. Explicit `group.order`/`category.order` strings refer to these effective public labels; do not add type suffixes to ordinary, noncolliding categories.

### Narrow physical re-layout and legend fallback

When `placement_width_in <= 4.0`, the renderer measures text with the actual Matplotlib font properties and wraps title, subtitle, x/y axis titles and heatmap ticks at unchanged font size. The title becomes figure-centered so an off-center axes/colorbar does not create a false width budget. Wrapping preserves all non-whitespace characters and does not truncate or insert ellipses; an individually over-wide token can be split at character boundaries, which is not a universal typography guarantee. Heatmap tick formatters are updated so redraws retain wrapping. The figure is laid out directly at its declared physical width and height, not exported wide and subsequently scaled. The 4.0-inch threshold is an implementation branch, not a journal rule.

Grouped scatter/line legends are placed by measuring actual marker/line collisions at four inside corners. If a zero-collision corner exists, it is used. If all four collide, V5 measures figure-level `outside lower center` and then `outside center right`; these outside legends participate in constrained layout. A candidate must be fully inside the fixed canvas, have zero measured data collision, and leave axes width and height each greater than 20% of the canvas dimension. The first viable candidate is used; if none fits, `LAYOUT_LEGEND_UNFITTABLE` is blocking. Final residual collision is also blocking. The locally inspected narrow Wine fallback was the bottom outside legend; this is not proof that every right-side or arbitrary dense-data case is viable.

Narrow heatmaps additionally use a horizontal colorbar and `aspect="auto"`, while ordinary-width heatmaps begin with a vertical colorbar and square-cell aspect. At narrow placement, cell text retains three-decimal r and optional n but omits repeated `r=`; the subtitle/colorbar still define r.

An ordinary-width heatmap first completes its original layout. The renderer measures x/y tick geometry in final display space, not from a provisional draw. If no recovery condition exists, it retains that original layout and does not invoke controlled wrapping. The same clean recovery request is raised either by an actual final-geometry tick collision or when the initial `_fit_text_to_figure` call raises `LAYOUT_CLIPPED` before that collision measurement. The latter conversion is gated on `kind == "heatmap"`, `placement_width_in > 4.0`, and the absence of the recovery marker. Any other `VizError`, narrow/recovered figures and non-heatmaps retain their original error path. Recovery discards the unexported figure, cleanly rebuilds once from unchanged prepared data, and invokes `_apply_controlled_wrapping(..., force_heatmap=True)` from stable initial geometry before final fitting. The public wrapper permits only `[False, True]` private render attempts; residual failures remain explicit and export nothing. This is bounded recovery, not a rule that every wide heatmap is wrapped or every extreme label can fit.

**All heatmaps, regardless of width**, finish with adjacent x/y tick-label intersection checks and each cell annotation bbox checked against its own data-cell bounds. Failures are `LAYOUT_TICK_COLLISION` and `LAYOUT_CELL_TEXT_OVERFLOW`; general unrecovered text overflow is `LAYOUT_CLIPPED`. The final gates record actual geometry and do not silently shrink fonts, rotate/drop labels or truncate variables. Extreme labels/matrix sizes can still fail explicitly. Local wide no-collision figure-byte stability and the collision-triggered C04 result are bounded evidence for the recorded cases, not a universal guarantee.

### Ordinary categorical tick and bar-n collision recovery

V5 separately measures ordinary-chart text in final display space after the existing text fitting, controlled wrapping and legend placement. Only an actual positive-area bbox collision activates **at most one deterministic ordinary rearrangement per figure**. Without a target collision, the tick-wrapping and n-staggering helpers are not called and no internal `ordinary_layout_recovery` evidence is introduced. Short, noncolliding labels therefore retain their original text, positions, sequence and layout path. This ordinary pass is independent of the heatmap's separate single clean rebuild.

- **D1, ordinary categorical ticks:** the scope is bar, boxplot and line with `x.type="category"`. Only visible major x ticks inside the current view interval and adjacent label pairs are measured. Only labels involved in a real collision are wrapped, using actual font measurements and at most 90% of the nearest adjacent tick-center spacing. Non-whitespace characters, font size, tick locations and category sequence are preserved; labels are not rotated, dropped or truncated.
- **D2, bar n labels:** with `show_n=true`, every visible n-label pair is measured and the artist/text/x mapping to its declared bar is checked. Recovery first partitions visible labels by their signed vertical anchor: nonnegative bars use the upward/positive side and negative bars use the downward/negative side. Within each anchor partition independently, in x order, alternate odd-rank labels move one measured text height plus clearance outward while the other row stays at its anchor; a label's global x rank does not assign rows across the opposite-sign partition. Upward labels move farther above the error range/bar end and downward labels farther below it, and only the y side required by each partition is expanded. Text, font size, category order, statistics and prepared plot data are not rewritten.

Final geometry is measured again after that one pass. Residual D1 collisions block with `LAYOUT_TICK_COLLISION`; residual D2 collisions or invalid n/bar mapping block with `LAYOUT_N_LABEL_COLLISION`. Post-recovery clipping also blocks rather than exporting a damaged figure. These are unrecoverable-failure gates, not warnings or permission to report success with residual overlap. They do not guarantee that arbitrary labels, dense categories or every canvas can be accommodated.

### Heatmap cividis, grayscale direction and RGB8 contrast

All heatmaps use `cividis` with `vmin=-1`, `vmax=1` and nearest interpolation; data range never silently changes the norm. The colorbar label is `Pearson r: dark=-1, light=+1`, making low-r dark and high-r light explicit. Signed r values and optional pairwise-complete n remain printed, so direction is not conveyed by color alone. Local V3 grayscale experiments checked 257 equally spaced RGB8 samples for nondecreasing sRGB relative luminance within their declared tolerance and inspected selected color and Pillow `L` outputs at wide and narrow sizes. This is bounded experimental evidence, not a runtime promise for all printers, displays or grayscale conversions.

For each cell, `_heatmap_annotation_style` obtains the normalized-r `cividis` color through Matplotlib with `bytes=True`, uses the resulting three 8-bit RGB channels (not unquantized colormap floats), linearizes sRGB, and computes relative luminance with weights 0.2126/0.7152/0.0722. It calculates black and white contrast, chooses the larger and records background RGB/HEX/luminance, both candidate ratios, text color and selected ratio in structured evidence. This aligns the recorded color with Matplotlib's 8-bit export path; it is not a claim that the main script independently samples every final antialiased PNG pixel.

The selected contrast and local grayscale checks do not certify complete WCAG compliance, every color-vision deficiency (CVD), every grayscale device, or independent visual acceptance. Final-size color and, when relevant, grayscale inspection remains necessary.

## Chart-specific mappings

### `scatter`

Requires quantitative `x` and `y`. Optional `group={column,label}` creates a stable color and marker mapping; optional `group.order` follows the exact observed-set contract above and drives statistics/style/artist/legend order without reordering points. Every point writes its source row ID, raw x/y and plotted x/y to the ledger. Use marker shape as redundant encoding; color alone is insufficient. Log scales require `scale="log"` and strictly positive values unless authorized exclusions are explicit.

Scatter defaults to `alpha=0.60`, fixed marker area and no edge-based hiding of density. It never jitters, samples, deduplicates or changes coordinates. Structured statistics, plot data and the ledger record `unique_xy_count`, `coincident_extra_rows`, `coincident_rows_involved`, `max_coincident_n`, corresponding within-group counts, and cross-group shared-site/row/pair counts. Captions disclose the exact counts and limitation. `tables/statistics.json` writes scatter/line `groups` as ordered records with `category` and integer `n`, rather than an ambiguous name-to-count mapping. Every scatter displays total n; when exact coincidence exists, the subtitle also reports unique x–y sites and maximum rows per site. Alpha can reveal density layering but cannot make coincident observations individually visible. Grouped legends follow the measured inside-corner/outside-fallback gates above, and all figures undergo fixed-canvas text-bound checks.

### `line`

Requires `x`, `y`, optional `group`. Line `x` **must explicitly declare** `type` as `numeric`, `temporal` or `category`; there is no inference or fallback between types. Examples are `{"column":"time","type":"temporal","label":"Time","scale":"linear"}` and `{"column":"dose","type":"numeric","label":"Dose","scale":"linear"}`. Temporal values are parsed row by row as ISO dates/datetimes (`Z` is accepted). A malformed/missing required x value fails by default; only `allow_exclude_invalid=true` permits excluding that row, with its source row ID and parse reason in the ledger/caption. Category x preserves first-observed category order and is independent of optional `group.order`; the latter follows the exact observed-set contract and drives group statistics/style/artist/legend order only. Log x is available only for positive numeric values. Sorting is explicit: set `sort_x=true` only when connecting the ordered observations is scientifically meaningful. Never connect across missing observations without disclosing it. Each point is ledgered. Groups receive distinct line styles and markers, and grouped legends use the measured collision/fallback procedure above.

### `bar`

Requires `category={column,label}`, `value={column,stat,label,unit}` and `error`. Optional `category.order` follows the exact observed-set contract and drives category/bar/statistics/x-position/n-annotation/tick order without changing group computations or source rows. Supported statistics are `mean` and `count`. V5 computes each arithmetic mean as `float(math.fsum(member_values) / n)` over the group's parsed finite values, reducing cancellation relative to naive float64 summation; it remains a floating-point result, not an exact-decimal or independent statistical certification.

For stable SD/SE, V5 uses the group's first finite observation `c` as the translation center and forms `deviations = [x_i - c]`. It accumulates `S1 = math.fsum(deviations)` and `S2 = math.fsum(d*d for d in deviations)`, then evaluates the algebraically equivalent variance as `(S2*n - S1*S1) / (n*(n-ddof))`, avoiding a separately rounded correction quotient and avoiding deviations from an already rounded binary-float mean. Define `SE = SD/math.sqrt(n)`. A negative numerator is clamped to zero only within the documented 8-ulp subtraction-rounding bound; a substantive negative value raises `STAT_NUMERIC`. The `ddof` semantics are unchanged: the variance denominator remains `n-ddof`, `ddof=1` remains the sample definition, and existing invalid-`ddof`/insufficient-`n` handling remains explicit. This remains floating-point arithmetic, not an exact-decimal result or immunity to every overflow/rounding case.

For `mean`, `error` is one of:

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

Requires `value={column,label,unit}` and optional `group={column,label}`. Optional `group.order` follows the exact observed-set contract and drives boxes/statistics/x positions/styles/subtitle/ticks without changing within-group distributions or source/outlier row order. The ledger stores n, quartiles, median, whisker limits and outlier row IDs using the declared percentile method. At least one valid observation and one drawable box/visual element are mandatory; authorized exclusion of every value is a `NO_DATA` failure, not a successful empty chart. A generated subtitle states the 1.5×IQR observed-extrema whisker rule and exact group n; the full definition remains in the caption. A boxplot summarizes a distribution; it must not be described as an error bar or confidence interval. V5's `non_outlier_row_ids` set is only an implementation optimization for membership checks: iteration, percentile/whisker definitions, source-row/outlier order and scientific output remain unchanged, so it is not a new statistical feature.

### `heatmap`

Requires `variables`: a list of at least two numeric column names, plus `label` and optional `unit` metadata. It computes Pearson correlations with pairwise-complete observations and records the exact n for every cell. Each pair is divided by its max-absolute value before centering and dot products, avoiding overflow at scales such as `1e308`; all intermediates must remain finite, and only an overshoot within the documented floating-point rounding tolerance may be clamped to [-1, 1]. Set `show_n=true` to print n beside r. The color scale is fixed to [-1, 1], a generated subtitle defines Pearson r and pairwise-complete n, and the caption states pairwise completeness and any axis abbreviation key. Constant columns or fewer than two paired rows fail explicitly. Cividis direction, RGB8 contrast and all-width heatmap geometry follow the shared gates above; they do not replace final-size inspection or certify every color-vision/grayscale condition. V5's per-cell `pair_row_ids` set is likewise only a membership-performance implementation: pairwise-complete selection, source/exclusion order, n, r and evidence semantics are unchanged; it is neither a new correlation method nor a general runtime guarantee.

### Physical category budget for scatter/line/bar/boxplot

Every categorical encoding is checked separately: scatter/line/boxplot group labels, line categorical-x labels, and bar category labels. Let `W = width_in × 72` be final width in points and `F = min_font_pt`. The conservative limits are `floor(W / 24)` categories and `floor(W / (0.60 × F))` total Python characters across that encoding's labels. Exceeding either raises `CATEGORY_BUDGET`. The renderer never silently keeps a Top-N subset. These limits intentionally reject crowded encodings before export; use a wider final figure or a scientifically justified explicit filter/new figure instead. A normal three-species Iris encoding (`Iris-setosa`, `Iris-versicolor`, `Iris-virginica`) fits the illustrative 4.5-inch, 7-pt export. Narrow re-layout does not disable this budget.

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
- `evidence/manifest.json` is the **renderer-generated core-evidence manifest**, not a whole-final-output attestation. Its entries cover the core evidence files other than the manifest itself, normalized contract, reproduction record, both byte-identical code entrypoints, copied specification, every source snapshot, captions and requested figure outputs. It intentionally excludes itself, `result.json`, `validation.json`, and Agent-supplied effective-required/acceptance-only or other external files. Those exclusions are separately audited where applicable and are not claimed to be hash-covered. Do not append terminal or external files to this generated manifest after the fact: audit requires its path set to match the renderer-generated scope exactly. When final whole-package integrity is required, record actual post-audit/freeze hashes in a separate external inventory with its own root and coverage; missing or unreadable files remain `not_computed`, never a fabricated digest;
- a provisional, contract-projected `result.json` with a nonterminal `partial`-equivalent status.

### Portable path identity and copied-input safety

`BUILTIN_OUTPUT_PATHS` defines fixed public artifact identities. Any required/acceptance path whose `casefold()` matches a built-in must retain that built-in's exact spelling: `Result.json`, `RESULT.json` and `Tables/Plot-Data.json` are invalid aliases, not platform-dependent alternatives. The same reserved-spelling rule applies on Windows and POSIX; no temporary lowercase disk identity is introduced.

Every public path component must also be a portable basename. Colons (including NTFS ADS syntax), trailing dots/spaces, ASCII controls, `< > " | ? *`, and Windows device basenames—including extension forms of CON, PRN, AUX, NUL, COM1–COM9, LPT1–LPT9, their superscript ¹/²/³ forms, and CONIN$/CONOUT$—are rejected on every host. Required-file entry points normally report `OUTPUT_PATH`; acceptance compilation reports `REQUIREMENTS_INVALID`. Ordinary nested POSIX-relative paths remain valid. This is not a proof against every 8.3 short name, Unicode normalization alias, symlink/junction or host-specific filesystem alias.

Distinct spellings sharing one casefold identity are blocking conflicts within `output_contract.required_files`, within acceptance paths, across the effective required union, and between those paths and generated built-in/dynamic figure, caption and source-snapshot destinations. Depending on where the conflict is found, the error is `CONTRACT_UNSUPPORTED`, `REQUIREMENTS_INVALID` or `REPRODUCTION_PATH_CONFLICT`. Exact duplicates in the contract-plus-acceptance combination remain one effective obligation; casefold aliases are not deduplicated into a portable path.

`plan`, `render` and `audit` call the recursive raw-copy machine-path check for the entire specification and raw inline/external contract. It covers dictionary keys, nested lists/dictionaries and every string, including acceptance source/schema annotations and `result_values`. Windows drive/UNC, POSIX absolute paths and case-insensitive file URIs are blocked with `ABSOLUTE_PATH_OUTPUT`; URI coverage includes `file:/`, `file://`, `file:///` and Windows drive/UNC forms. Render rejects them before creating staging, and diagnostics redact the complete URI token as `<file-url>` rather than echoing a private tail. The only copied-spec syntax exception is an acceptance requirement's RFC 6901 `pointer`, which the acceptance compiler still validates. Raw scientific source-snapshot bytes are a separate data exception: they are neither sanitized nor rewritten. Ordinary relative paths and scientific slash text are not permission to embed a machine path in a byte-exact public spec/contract copy.

### Effective required files and public deliverables

V5 retains the V3-introduced computation, with first occurrence preserved:

```text
effective_required_files = original output_contract.required_files ∪ every acceptance.path
```

This union consistently drives `plan.agent_required`, render/audit deliverable selection, `plan.required_not_enumerated`, public-result reference checks and audit file existence. An acceptance-only Agent target is not generated automatically and is not added to the renderer-generated core-evidence manifest merely by being referenced; renderer-generated targets retain their normal manifest rules.

The public `result.json` is projected from internal evidence through the case's original `output_contract`; internal `figures`/`analysis`/`environment` fields are not imposed when the contract forbids them. With `additionalProperties:false`, only declared properties are emitted, recursively including nested figure/source/analysis objects. Audit checks public references only when their fields are actually permitted and present; complete internal provenance and evidence checks remain mandatory. `change_records` maps to internal changes, and `run_status` is an alias for status. If an otherwise unknown required property has no generated source, the case may supply its exact value explicitly at top-level `spec.result_values`; generated fields cannot be overridden and unknown values are never guessed.

When permitted by the schema and not bounded by `maxItems`, `deliverables` is the normalized, safety-checked, duplicate-free union of all generated artifacts (including `result.json`, both code entrypoints and the manifest itself) and every effective required-file entry. With `maxItems`, the public list is instead a deterministic priority projection that never exceeds the bound:

1. `result.json`;
2. each figure in FigureSpec order as one atomic bundle containing every declared format in its declared order followed by `captions/<figure_id>.md`;
3. `code/scientific_viz.py`, `code/reproduce.py`, `code/figure_spec.json`;
4. `tables/plot-data.json`, `tables/statistics.json`;
5. `evidence/provenance.json`, `evidence/reproduction.json`, `evidence/manifest.json`, `evidence/environment.json`, `evidence/visual-ledger.json`, `evidence/output-contract.json`, `evidence/run.log`, `evidence/accessibility.json`;
6. additional required-only paths in lexical order, then source snapshots in lexical order, then all remaining eligible non-figure paths in lexical order.

A figure bundle that cannot fit is omitted whole; a lower-priority phase may not reintroduce individual formats or its caption through required-file entries. Render and audit call the same selector and require identical results. The projection reaches `minItems` or raises an explicit `CONTRACT_FAIL`, including when the available unique safe paths cannot satisfy it; no placeholder is fabricated. The recursive schema validator still applies `items`, `prefixItems` and every other supported constraint to the selected array.

`maxItems` constrains only this public enumeration. It never removes actual generated evidence, reduces the renderer-generated core-evidence manifest within its documented scope, or relaxes effective required files: audit checks **all** of them regardless of whether they appear in `deliverables`, and omission of lower-priority optional evidence from the public list is not itself a failure. An additional required file is not fabricated: it must really exist by audit. On a first audit only, a listed `validation.json` may be pending solely when that exact path is an effective required file produced by the current audit; the successful or failed audit must really write it before returning. Every other listed deliverable must already be a real output-contained file.

A schema may be direct or wrapped by exactly one of `schema`, `result_schema`, `result`, `result.json`, `result_json`; repeated identical aliases are accepted, conflicting aliases or mixing wrappers with direct constraints fail. An external contract's case-relative path and source SHA256 enter provenance, and its normalized snapshot is rechecked on audit. Output contract and acceptance use the shared JSON Schema subset documented above plus the contract-only `required_files` convention. Unsupported constraints are explicit failures, never silently ignored. Public figure/source lists, provenance figure IDs and output formats must be unique, complete and exactly match FigureSpec. The public deliverable list must be duplicate-free and exactly match the shared bounded selector; duplicates cannot substitute for missing entries or complete figure bundles.

## Reproduction inputs and environment

The historical V3 validated runtime was Python 3.12.14, NumPy 2.5.3, Matplotlib 3.11.2 and Pillow 12.3.0, using the Agg backend and packages from their official Python distributions. This is a historical environment record, not a claim of complete V5 regression. Use actual platform-preinstalled packages; if the platform supplies an external `environment/resources.yaml`, use it as environment metadata, not as a bundled Skill resource. No installation or network access was needed during that recorded V3 rendering environment. In a separate local environment that lacks them and permits installation, run `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`. Other versions are not certified for byte-identical exports.

Run the recorded `rerun.render_command` and then `rerun.audit_command` argument arrays from the original case directory. Replace `<original-output>` and `<new-empty-output>` with non-absolute paths as documented in the record; no machine-specific absolute path is embedded in the commands. The original byte-identical case file and case-relative source tree must be present. The copied specification remains bound to that case through `--case`.

Byte-for-byte rerender comparisons still require the **recorded Python, NumPy, Matplotlib and Pillow versions and the same font environment** (installed font files, family fallback/discovery configuration and Matplotlib font cache). Matching only a font-family name is insufficient. Byte identity is not promised across different operating systems, dependency versions or font environments. Source snapshots exist to bind exact input provenance and detect substitution; they are not scientific conclusions, do not independently validate the original source, and must never be cited as scientific findings.

## Audit, recovery and final status

Run:

```bash
python <skill-dir>/scripts/scientific_viz.py audit --case <actual-case.json> --spec <work-directory>/figure_spec.json --output <candidate-output>
```

The audit reloads the source, recomputes plot data/statistics/ledger/captions (including bar `show_n`, subtitles, n-label anchors and axis limits), exactly regenerates environment/accessibility/run-log evidence, and compares both `code/scientific_viz.py` and `code/reproduce.py` with the running renderer and each other, `code/figure_spec.json` with the current input specification, and every source snapshot with its actual current source **byte-for-byte**. It also regenerates the reproduction record, verifies renderer/reproduce identity and the manifest hash chain within the documented renderer-generated scope, checks result references and effective required files, performs real temporary rerenders/content comparisons, and validates the success-candidate result contract before the final `task_requirements` acceptance gate. Excluded terminal/Agent files are audited by their own applicable existence/reference/schema gates, not claimed to be covered by this manifest.

Final audit permits no deferred acceptance item. It writes deterministic `validation.json` with itemized acceptance results. Acceptance against the exact `result.json` target uses the in-memory success-candidate document placed in `verified_documents`; if that candidate is unavailable, final evaluation is a target-invalid failure rather than a fallback to stale pre-audit disk content. If `validation.json` is an effective required file, that one audit-generated file is deliberately satisfied by the final write rather than required to pre-exist; the first successful audit therefore succeeds and an identical repeat audit remains byte-identical. An audit failure also writes its real failure report. Every other effective required file must already exist. Success selects a contract-supported terminal value (`success` for a `success/partial/failed` enum, or `complete` for a `complete/partial` enum). Failure selects `failed` when supported, otherwise `partial`; it never leaves a success claim. Both `status` and `run_status` are transitioned only when present. A pre-existing different audit report is not overwritten. A nonzero exit is a blocking failure until fixed or honestly delivered with the contract-supported failure/partial state.

For a non-conflicting terminal commit, `_commit_terminal_state` snapshots the previous bytes or absence of both `result.json` and `validation.json`, retains per-file `atomic_write_bytes`, and adds application-level two-file rollback. A failure in either write, including an injected interruption between writes, triggers best-effort restoration and byte/existence verification of both old states. Recoverable write failure reports `TERMINAL_WRITE`; rollback failure continues with the other file, attempts a best-effort non-success result and raises `TERMINAL_INTEGRITY`. Normal first/repeat audit bytes remain deterministic. This small transaction does not claim cross-file filesystem atomicity, hard-power-loss recovery, or rollback after an abrupt kill that prevents rollback code from executing.

For an audit failure caused only by a missing additional effective required file (including an acceptance-only Agent file) or an editable contract-permitted free-text content field, move the failed `validation.json` into an audit-history directory **outside the output**, add the genuine content, and rerun audit in the same output. Preserve the historical failure and do not enumerate it as a final deliverable. If case, FigureSpec (including acceptance), source or renderer changed, preserve the entire old candidate and render into a new empty directory because its hash-bound evidence is no longer valid. A different existing audit report is never overwritten or deleted to bypass this rule.

The report distinguishes `checked`, `failed` and `not_checked`. Independently compare acceptance with the original task for omissions, independently recompute critical statistics where feasible, and inspect every final-size PNG. Rendering, task assertions and palette/layout heuristics do not prove arbitrary natural-language understanding, causal claims, experimental validity, full accessibility, CVD/WCAG compliance or compliance with an unspecified journal.
