---
name: scientific-data-visualization
description: Create and audit reproducible scientific charts from actual CSV, headerless text, or read-only SQLite data when the task requires real figure files, source-linked statistics, axis/unit/error-bar definitions, captions, explicit task acceptance checks, accessible visual encodings, or publication/export checks. Use for research data visualization, chart correction, and data-to-figure consistency review. Do not use for data cleaning without a figure deliverable, purely artistic image generation, paper writing, or unsupported statistical inference.
---

# Scientific data visualization

Produce actual figures and a verifiable chain from source rows to visual elements. A polished image with an unverified statistic is not a completed result. This V4 development candidate builds on the V3 renderer and its explicit, task-transcribed acceptance assertions; the V3 evidence cited in `SUBMISSION.md` remains historical and is not a V4 validation result. The V4 source-fidelity and bounded layout behaviors below describe the current merged candidate, not a completed full regression or an official improvement result. These mechanical checks supplement rather than replace scientific and visual review.

## Dependencies and setup

The V3 renderer's recorded validated environment is Python 3.12.14, NumPy 2.5.3, Matplotlib 3.11.2 and Pillow 12.3.0; this does not by itself validate the current V4 candidate or establish complete regression. The only runtime script is `scripts/scientific_viz.py` under this Skill; it uses the Python standard library, these three third-party packages from their official Python package distributions, and Matplotlib's Agg backend. Use the runtime's actual preinstalled packages; when the platform supplies an external `environment/resources.yaml`, consult it as environment metadata rather than a file bundled in this Skill. The recorded V3 platform run required no package installation or network access. For a separate local environment that lacks them and permits installation, use `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`. Other versions may execute but are not certified for byte-identical output.

DejaVu Sans is the default Matplotlib font. CJK or special characters require an actually installed fallback family declared in `export.font_families`; missing-glyph warnings are blocking. Do not claim that a font or dependency exists until the runtime check succeeds.

## Harbor paths and portable invocation

For the Harbor authoring contract, place the actual `SKILL.md` and required text resources under `/app/submission`, with valid `name`/`description` frontmatter in `/app/submission/SKILL.md`. The evaluator installs that Skill under `/skills/weekly-skill`; at execution time, resolve the script and references from that actual installed Skill directory rather than from a development checkout.

At execution time, the original inputs are `/input/case.json` and the supplied `task.md`. Work under `/app/work`; put final actual results and editable artifacts under `/app/output`, including `/app/output/result.json` with the exact `case_id` and every field required by the original `output_contract`. `/app/submission` is the text Skill authoring location, not a destination for runtime answers, figures or previews.

The portable CLI below remains supported outside Harbor. In Harbor, substitute `/skills/weekly-skill` for `<skill-dir>`, `/input/case.json` for `<actual-case.json>`, and `/app/work` for `<work-directory>`; use new empty candidate directories under `/app/work` and the final `/app/output` destination as appropriate. Do not hardcode development-machine paths, put Harbor absolute paths into public output-relative paths, or remove the generic `<actual-case.json>`/`<work-directory>`/`<new-empty-output-directory>` interface.

## Read the actual case first

1. In Harbor, read the actual `/input/case.json` and supplied `task.md`; with the portable CLI, read the actual case and task files supplied for that run. Read every data dictionary, paper, material and optional file that is actually provided or referenced by those files, resolving its actual name and path. Do not assume that optional materials exist or use fixed names such as `data_dictionary.md`, and do not substitute this Skill's example files. If the platform separately supplies `environment/resources.yaml`, read that external environment metadata too; it is not bundled with this Skill.
2. Record the exact `case_id`, scientific question, independent observation unit, field meanings, units, missing-value conventions, authorized filters/exclusions, requested figures, statistical annotations, final dimensions, formats and destination.
3. Recursively read the original `output_contract`. Preserve every required field, nested type, enum, `additionalProperties` rule and `required_files` entry. If the contract uses an unsupported constraint or an unknown required value, report it; never silently drop it.
4. Inspect the actual source before choosing a chart. Do not infer measurements or units from names such as Iris, Wine, Concrete, or from a domain label. Do not assume that pandas, Excel, LibreOffice, a network, or a particular font exists.
5. Treat original data and databases as read-only. Do not silently deduplicate, delete outliers, impute, sample, top-N, smooth, normalize, or change statistical definitions.

This Skill's bundled adapters accept CSV/headerless text and read-only SQLite. If the supplied material is XLS, XLSX, PDF, another database, or another unsupported form, use only an actually available, documented tool to extract it into the work directory and preserve the source/extraction record. If no such tool exists, deliver a partial result with the exact blocker rather than inventing data.

Treat actual supplied PDFs and original or cited papers as read-only factual sources. Read the actual document, record its identity and the extraction tool/version, and retain page or other source locations for values used. Harbor PDF parsing receives the actual PDF **without a pre-extracted answer layer**. Never depend on, request, or invent such an answer layer. A text extraction created under the work directory is only a derived reading aid; verify task-critical content against the actual PDF/paper rather than treating extracted text as an answer key. If the document is absent, unreadable or scientifically ambiguous, use the distinct status categories below.

## Official execution budget and early partial delivery

The published Harbor execution budget is **64 model requests, 900 seconds, and 16384 tokens per response including reasoning**. These are official overall execution figures, not a license to invent a per-case allocation: in particular, do not divide 900 seconds equally among the three cases or claim that each case has an independent request/time budget. The 16384-token limit applies per response, not as a self-assigned total for each case. The platform records actual budgets and runtime; do not fabricate consumption or benchmark results.

Save an honest partial deliverable as early as the actual contract and available evidence permit, then improve it incrementally. Under Harbor, preserve the latest honest usable state under `/app/output`, with real completed artifacts, sources, uncertainty, change records and explicit limitations; keep intermediate iterations and prior candidates under `/app/work`. Do not wait for every figure or audit before saving anything, and do not replace a usable partial with an unverified success claim. If the strict public contract cannot yet be satisfied, preserve the diagnostic and partial work honestly rather than adding forbidden fields or placeholder values.

Record these three situations separately in contract-permitted fields or a separate evidence file; never add fields to a strict `additionalProperties:false` public result merely to hold them:

- **material_missing**: a required input, paper, dictionary, referenced optional file or other material was not actually supplied or is absent. Identify the exact missing item and the requirement it blocks.
- **cannot_determine**: available evidence is ambiguous, conflicting, or insufficient to choose a scientific meaning, unit, method or expected value. Record the unresolved decision and evidence instead of guessing.
- **execution_failed**: a query, extraction, command, render, audit, preview or other operation ran unsuccessfully or a required tool was unavailable. Record the operation, actual diagnostic and preserved partial state; do not relabel it merely as missing material or ambiguity.

The categories may coexist. Map the overall status only to a value allowed by the actual contract, and preserve the distinct explanations in evidence. A partial result must state its limits.

### Conditional editable Office, slide and diagram previews

Only when the actual task requires editable Office, slide or diagram outputs, create those outputs with real available tools **and** a genuinely rendered PDF or PNG preview for inspection. Record the rendering tool/version, source artifact and preview path, and inspect the real preview. If the required renderer is unavailable or rendering fails, retain any honestly produced editable artifact, deliver a partial result and record the preview blocker; never claim a preview exists, substitute a placeholder or rename an unrelated image. This condition does not add Office deliverables to an ordinary chart-only task. Runtime previews may be binary, but they do not belong in the text-only Skill submission package.

## Transcribe the task into mandatory acceptance

Read `references/figure-spec.md`, then add top-level `acceptance` with `version="scientific-viz-acceptance/v1"` and a nonempty `requirements` array to every complete FigureSpec. Transcribe the requirements from **this task's actual request, case, data dictionary and materials**, with an exact `source.document` and `source.quote` for each item. Do not learn `const`, counts, labels or ordering by inspecting the renderer's current output, and do not turn a task placeholder into an expected value. If a requirement is ambiguous or unsupported, record the blocker instead of inventing an assertion.

Two read-only assertion kinds are available:

- `json_schema`: resolve an RFC 6901 `pointer` in an output JSON document and apply the shared, deliberately small JSON Schema subset;
- `svg_text`: require case-sensitive substrings within individual editable `<text>` nodes of a FigureSpec-declared SVG.

Every requirement is mandatory. Unknown fields are rejected, and `not_checked`/`deferred` is not a pass. Prefer stable object keys over array indices. If an array pointer such as `/figures/0` is unavoidable, assert that figure's `figure_id` in the same parent-object schema so a reorder cannot silently retarget the requirement. SVG text checks do not establish visibility, lack of clipping/collision, glyph correctness or scientific completeness.

The `source.document/quote` fields support human traceability only: they do not drive calculation, prove complete natural-language understanding, or automatically bind the quoted task file into the hash chain. Have an independent reviewer compare the original task with the transcribed requirements for omissions. If no genuinely independent reviewer is available, mark the independent task-coverage review and every item requiring that independence `not_checked`, with the reason; do not invent a reviewer, an independent review report or a pass, and do not relabel repeated self-review as independent. Mechanical acceptance plus renderer self-audit is not independent statistical validation, scientific/causal approval, or journal certification.

## Profile the source and preflight the delivery

For a new case, first create a **sources-only** `figure_spec.json` containing `spec_version`, the exact `case_id` and declared `sources`; do not guess scientific meanings or units from column names. This profile-only exception needs neither `figures` nor `acceptance`. Run:

```bash
python <skill-dir>/scripts/scientific_viz.py profile \
  --case <actual-case.json> \
  --spec <work-directory>/figure_spec.json
```

`profile` prints deterministic source hashes, row/column counts, missing/non-finite counts, distinct counts and numeric ranges to stdout. V4 recognizes explicit integer forms without first rounding them through float: an integer extremum remains a JSON integer when finite-float conversion would overflow or change it, while an exactly representable integer extremum keeps the historical float representation. `profile` does not create an output directory or recommend scientific interpretations. If saving the JSON, redirect it to a file under the work directory, never into the future render output.

After adding complete `figures` and mandatory `acceptance`, run the same script with `plan` instead of `profile`. A legacy complete spec with `figures` but no acceptance fails `plan`, `render` and `audit` with `REQUIREMENTS_MISSING`; the sources-only exception applies to `profile` only.

`plan` performs real source preparation and contract projection without exporting. Review effective mappings, `agent_required`, `missing_result_values`, `result_value_errors`, `predicted_deliverables`, `required_not_enumerated`, and every item in `acceptance.results`. Plan evaluates available in-memory specification/plot/statistics/ledger/accessibility documents. A real SVG, final result, provenance file or Agent-supplied target can remain `not_checked/deferred`; an evaluable failure sets `render_ready=false` and exits nonzero. Fix every evaluable failure before rendering. Supply every `agent_required` file with genuine case-specific content before audit, including acceptance-only external files. A successful plan is not a figure export, complete schema audit, visual inspection or scientific approval; its `deferred` checks remain mandatory.

For every filter operator, including recursive `in`, V4 compares two explicit integer-form operands as arbitrary-precision Python integers; JSON numeric mixed integer/float comparisons retain the integer operand for Python's exact int/float comparison. Do not coerce both sides to float and merge adjacent integers above `2**53`. This exact filter/profile handling does not make all plotted coordinates or statistics arbitrary precision.

For CSV lineage, `file_line` is the 1-based physical start line of the record, derived with streaming `csv.reader.line_num` and the previous record end for header and headerless input. Quoted multiline fields must not be treated as one physical line, and logical `row-00000N` IDs remain record indices. SQLite rows have `file_line=null`.

## Plan the figure before rendering

Write a case-specific `figure_spec.json` in the work directory. For every figure, state:

- the claim or comparison it supports and why the chart type fits;
- source adapter, explicit filters, variables, units, scales, grouping and ordering;
- sample size and aggregation;
- error bars as SD, SE or none, with ddof where applicable;
- correlation cells as pairwise-complete Pearson r with exact n;
- percentile method and whisker definition for boxplots;
- final physical width/height, actual downstream `export.placement_width_in` when the case specifies one, DPI, formats, minimum original and placement-effective font size, and real font fallback list;
- a caption that distinguishes observed results from interpretation and uncertainty.

Only the mapping fields documented in `references/figure-spec.md` drive rendering. Put the scientific claim and chart-choice rationale in the caption or a work record; adding undocumented keys to FigureSpec does not deliver them. When `placement_width_in` is declared, `min_font_pt × placement_width_in / width_in` must be at least 7 pt or rendering fails with `PLACEMENT_FONT_TOO_SMALL`. Prefer re-layout at the real target width over enlarging a wide figure merely to pass arithmetic; inspect the actual target-size rendering.

### Explicit category order and task transcription

Scatter, line and boxplot accept optional `group.order`; bar accepts optional `category.order`. The value must be a nonempty JSON array of unique, nonblank strings. After explicit filters and authorized invalid-value/category exclusions, the declared array must exactly match the actual observed category set: omitting an observed category or adding an unobserved one raises `CATEGORY_ORDER`. The renderer never silently appends missing categories, creates an empty legend entry, or drops data to make the declaration fit. If `order` is absent, the historical alphabetical group/category order remains in force and no empty `order` field is materialized. Order is a display/mapping declaration, not a filter or permission to reorder source points. It does not introduce `x.order`; line categorical-x retains first-observed order independently of `group.order`.

When the actual task specifies a category sequence, transcribe that sequence explicitly into the applicable field rather than relying on alphabetical order or learning it from current output. In acceptance, use a `const` assertion for the declared `group.order`/`category.order` and, where the task requires ordered statistics, an exact-length `prefixItems` assertion on `tables/statistics.json` `groups` that fixes each position's category/group identity and required values. Specification declaration, statistics order and rendered legend/tick order are different facts: `svg_text.contains` cannot establish node order, so also inspect actual SVG structure/order and the final-size PNG independently. Do not invent an explicit order when the task supplies none.

Treat every nonblank category string literally, including `__all__` and other underscore-prefixed names. Do not reserve, rename or reject `__all__` because legacy internals used it for ungrouped data. With a real `group`, preserve that category in ordered statistics and inspect actual legend/tick structure; without a `group`, retain the established `All` public display and internal compatibility behavior.

V4 groups scatter/line groups, categorical line x positions, bar categories and boxplot groups by adapter-value type plus value, not by display spelling alone. SQLite values with the same spelling but different storage classes, such as `INTEGER 1` and `TEXT '1'`, therefore retain separate source-row memberships. Public labels stay unchanged unless distinct typed values actually share the legacy spelling in that figure after filtering/exclusions. Only collision members receive deterministic labels such as `1 [INTEGER]` and `1 [TEXT]`; ordinary categories, including a noncolliding literal label resembling a generated suffix, remain unchanged. Reserved labels plus a stable typed-identity digest/numeric fallback prevent secondary collisions. Explicit order declarations use the effective public labels; never add type suffixes routinely.

Use position/length on shared scales for accurate comparison. Bars use a zero baseline. For `value.stat="mean"`, V4 computes `float(math.fsum(member_values) / n)` to reduce cancellation; the SD/SE and ddof definitions are unchanged, and the floating-point mean is not an exact-decimal or independent statistical certification. Bar `show_n` defaults to true and places exact `n=<integer>` labels outside error ranges (or bar ends when errors are none), including below negative bars; keep the generated second title line and caption truthful about SD/SE/none and n placement. Set `show_n=false` only when intended: the figure and caption then explicitly say that bar n labels are not shown. Use log scales only for positive values with declared exclusions. Do not use pie charts by default for unordered comparisons, dual axes to imply agreement, or color as the only group channel. The bundled renderer enforces conservative physical category budgets; widen the final figure or use a scientifically authorized explicit filter/new figure instead of hiding categories.

The renderer supports scatter, line, bar, histogram, boxplot and Pearson heatmap. It does not invent p-values, significance stars, causal interpretations, journal rules, or missing scientific metadata. Use another available method only when the case requires it and its exact assumptions and source can be recorded; otherwise state the limitation.

Scatter uses alpha 0.60 by default while preserving every original coordinate and source row ID. It computes exact unique-coordinate and coincidence counts globally, within groups and across groups; captions disclose them. Every scatter displays total n, and exact coincidence adds unique-site/max-row information to the subtitle. Transparency improves density reading but cannot make coincident observations individually visible; never claim otherwise. Histogram and boxplot subtitles expose verified n and bin/whisker definitions. Heatmap subtitles define r and pairwise-complete n.

V4 uses row-ID sets for heatmap pairwise-exclusion membership and boxplot non-outlier membership solely as implementation optimizations. Preserve the original valid/member iteration order, source and exclusion IDs, statistical definitions and scientific JSON semantics. Do not advertise these sets as new scientific analyses or infer a general speedup without a comparable measurement.

### Real narrow-layout and legend gates

At declared `placement_width_in <= 4.0`, V4 uses actual font measurements to wrap titles, subtitles, axis labels and heatmap tick labels at the unchanged font size, without truncation. It lays out directly on the requested fixed canvas; it does not render wide and shrink afterward. A single over-wide token may be split at character boundaries, so attractive typography for arbitrary labels is not guaranteed. The 4.0-inch branch threshold is an implementation gate, not a journal standard.

Grouped scatter/line legends first measure four inside corners. If every corner intersects data, V4 measures figure-level `outside lower center` first and `outside center right` second. An outside candidate is accepted only with zero measured data collision, full canvas containment and sufficient remaining axes area; otherwise export fails with `LAYOUT_LEGEND_UNFITTABLE` rather than covering data. The locally inspected narrow Wine case used the bottom outside legend. This does not guarantee that every right-side or dense-data layout will fit.

Narrow heatmaps use wrapped ticks, a horizontal colorbar and `aspect="auto"`; ordinary-width heatmaps start with square-cell aspect and a vertical colorbar. An ordinary-width heatmap first attempts the original layout without controlled wrapping and keeps it when no recovery condition occurs. A final-geometry tick collision, or `LAYOUT_CLIPPED` from the first text-fitting pass before tick-collision measurement, discards the unexported figure and requests the same single clean rebuild from unchanged prepared data. The early-clip conversion applies only to an unrecovered ordinary-width heatmap: narrow figures, an already-recovered figure, non-heatmaps and other error codes retain their original paths. Recovery starts controlled wrapping from stable initial geometry and is permitted at most once; residual clipping, collisions or other geometry failures remain blocking. Narrow cells omit the repeated `r=` prefix while retaining the numeric r and requested n, with r defined elsewhere on the figure.

**Every heatmap, wide or narrow**, passes through final tick/cell geometry gates: adjacent x/y tick-label intersections raise `LAYOUT_TICK_COLLISION`, annotation overflow beyond its own cell raises `LAYOUT_CELL_TEXT_OVERFLOW`, and unrecovered canvas clipping raises `LAYOUT_CLIPPED`. These checks use final declared-size geometry and do not silently shrink fonts, rotate labels, drop variables or truncate text. They are not a promise that every matrix size or long label can be accommodated. Local wide no-collision byte-stability and collision-fix evidence is bounded to the recorded cases, not a universal layout guarantee.

### Ordinary categorical tick and bar-n collision gates

After existing ordinary-chart text fitting/wrapping and legend placement, V4 measures final display-space bboxes. Only actual positive-area collisions trigger at most one deterministic ordinary rearrangement per figure. If there is no target collision, do not call the tick-wrapping or n-staggering helpers and do not introduce internal `ordinary_layout_recovery` evidence: short, noncolliding labels keep their text, positions, order and historical layout path. This pass is separate from the heatmap clean rebuild.

For **D1** (bar, boxplot and categorical-x line), inspect adjacent visible in-view major x ticks. Wrap only labels involved in measured collisions, with a real-font width budget no greater than 90% of the nearest adjacent tick-center spacing. Preserve non-whitespace characters, font size, tick locations and category sequence. For **D2** (`bar` with `show_n=true`), inspect every visible n-label pair and validate n/bar mapping. Alternate odd-rank labels in x order move one measured text height plus clearance outward—up for positive bars/errors and down for negative ones—while the other row stays anchored and only necessary y limits expand. Do not change label text, font size, category order, statistics or prepared plot data.

Re-measure after that one pass. Unresolved D1 overlap blocks with `LAYOUT_TICK_COLLISION`; unresolved D2 overlap or invalid n/bar mapping blocks with `LAYOUT_N_LABEL_COLLISION`; post-recovery clipping also blocks export. Never hide residual overlap or relabel it as success. These bounded repairs do not promise that arbitrary typography or every fixed canvas can fit.

### Heatmap grayscale direction and RGB8 annotation contrast

Heatmaps use `cividis` with the fixed norm `[-1, 1]`; the colorbar explicitly states `Pearson r: dark=-1, light=+1`. Thus low r is dark and high r is light, including in an ordinary grayscale rendering, while the printed signed r and n retain the numerical encoding. Local V3 experiments checked 257 RGB8 samples for nondecreasing sRGB relative luminance and visually inspected selected wide/narrow color and Pillow grayscale outputs; that is bounded local evidence, not a guarantee for every printer or display.

For each cell, V4 requests Matplotlib's quantized RGB8 `cividis` color with `bytes=True`, converts those 8-bit channels to sRGB relative luminance, computes black and white contrast, selects the larger-contrast annotation color, and records both candidates and the selected ratio. This avoids computing evidence from unquantized colormap floats. It does not by itself prove every final antialiased pixel, complete WCAG compliance, color-vision-deficiency (CVD) accessibility, or independent visual approval. Never claim CVD/WCAG certification.

## Render without overwriting prior work

Resolve `scientific_viz.py` relative to the loaded Skill directory. From any working directory, run:

```bash
python <skill-dir>/scripts/scientific_viz.py render \
  --case <actual-case.json> \
  --spec <work-directory>/figure_spec.json \
  --output <new-empty-output-directory>
```

Use a versioned directory under the work area for iterations. The command refuses to overwrite a nonempty directory. Do not delete a previous candidate merely to make a new run possible.

Before export, render executes the same available-document acceptance preflight as plan. It then writes into staging, re-reads the real staged JSON/SVG targets and checks every assertion that can be executed there. Final `result.json` semantics and Agent-supplied targets remain deferred. An executed acceptance failure removes staging and does not commit the output. A committed render still has provisional `partial` status and is not evidence that every acceptance requirement passed.

The renderer uses local files only and produces requested PNG/SVG/PDF figures, structured plot data and statistics, per-element visual ledger, captions, source hashes, environment, accessibility notes, run log, evidence manifest and a provisional result. Numeric values and file metadata come from execution, not model memory.

Every render writes both `code/scientific_viz.py` and `code/reproduce.py` as byte-exact copies of the renderer that actually ran. Use `code/reproduce.py` as the unified rerun entrypoint with the same `profile`/`plan`/`render`/`audit` arguments. Never replace it with an independently written plotting program, a visually different implementation, or a wrapper that changes behavior; the audit checks both copies byte-for-byte and binds them in reproduction evidence and the manifest.

If rendering fails, preserve the diagnostic and earlier candidate. Correct the specification or use an available adapter; do not bypass a data, font, path, SQL, category-budget, acceptance, layout or export failure by relabelling it as success.

## Map the public result to the original contract

V4 retains the V3-introduced definition `effective_required_files = original output_contract.required_files ∪ every acceptance.path`, preserving first occurrence. This one set drives `agent_required`, the deliverable selector, `required_not_enumerated` and audit file-existence checks. Acceptance-only Agent files are not fabricated by render and are not added to the generated-file manifest merely by being named; normal generated targets retain their existing manifest coverage.

The renderer projects common fields into the actual schema, including strict `additionalProperties:false` objects. It recognizes direct schemas and the documented wrappers, `status`/`run_status`, `deliverables`, `change_records`, and terminal values such as `success` or `complete` when allowed by the actual enum. Whenever `deliverables` is permitted and has no `maxItems`, preserve the complete normalized union of actual generated artifacts and every effective required-file entry. With `maxItems`, never exceed it: retain paths in the deterministic order `result.json`; complete figure bundles in FigureSpec order (all declared formats, then the caption); `code/scientific_viz.py`, `code/reproduce.py`, `code/figure_spec.json`; plot data and statistics; provenance, reproduction, manifest, environment, visual ledger, normalized contract, run log and accessibility evidence; additional required-only files; source snapshots; then other eligible paths. A figure bundle that does not fit is omitted whole, and required-file entries cannot reintroduce only part of it. Reach `minItems` or fail explicitly with `CONTRACT_FAIL`; never invent placeholders.

`maxItems` limits **only the public `deliverables` enumeration**. It does not reduce generated files, the complete evidence manifest, or effective required files: every required file is still checked by audit whether or not it is publicly enumerated. Additional required files must therefore be real by audit, and only the current audit's own required `validation.json` may be pending on first audit. Render and audit share the same selection algorithm, so omitting lower-priority optional evidence from `deliverables` is not an audit failure.

Use top-level `spec.result_values` only for otherwise unknown contract-required values whose content is justified by the actual case and generated artifacts. It cannot override generated case IDs, figure references, statistics or status. Do not add internal evidence fields that a strict public contract forbids; the evidence remains in its own files.

All public paths must be output-relative POSIX paths. Every component must also be a portable basename on every host: colons/ADS syntax, trailing dots or spaces, ASCII controls, `< > " | ? *`, and Windows device basenames (including extension forms) are rejected. Device names include CON, PRN, AUX, NUL, COM1–COM9, LPT1–LPT9, their superscript ¹/²/³ forms, and CONIN$/CONOUT$. Ordinary nested POSIX-relative paths remain valid; these rules do not claim coverage of every short-name, Unicode-normalization or symlink alias. Fixed built-in artifact identities require their exact reserved spelling on every platform: for example, `Result.json` is not an alias for `result.json`. Different spellings with the same `casefold()` identity are blocked within required/acceptance paths, across their effective union, and against generated built-in and dynamic figure/caption/source-snapshot paths; no stage lowercases a path for disk lookup. Exact duplicates collapse to one obligation when the effective required-file union is formed. All source paths in the spec must be case-relative. Never include credentials, local home paths, tokens, or irrelevant machine details in the deliverables.

Because `code/figure_spec.json` is a byte-exact specification copy and `evidence/output-contract.json` is the normalized public contract copy, `plan`, `render` and `audit` recursively inspect the complete FigureSpec and raw inline/external output contract—including object keys, nested arrays/objects and strings—for machine absolute paths before publishing those reproduction records. File URI detection is case-insensitive and covers `file:/`, `file://`, `file:///` and Windows drive/UNC forms. Render rejects them before staging with `ABSOLUTE_PATH_OUTPUT`; diagnostics redact the complete URI token as `<file-url>` rather than echoing a private tail. The RFC 6901 `pointer` of an acceptance requirement is the sole syntax-aware exception in the copied specification, while scientific source-snapshot bytes remain an independent, unchanged data exception. Do not sanitize a copied spec/contract after the fact, because that would change the copied specification bytes or break the recorded contract hash binding.

## Run the source-recomputing audit and inspect the rendering

Run:

```bash
python <skill-dir>/scripts/scientific_viz.py audit \
  --case <actual-case.json> \
  --spec <work-directory>/figure_spec.json \
  --output <candidate-output-directory>
```

The audit reloads the actual sources, recomputes every plot-data/statistics/ledger element, checks source and contract hashes, verifies both byte-identical code entrypoints and the complete evidence manifest, validates public result references and all effective required files, reopens exports, checks the current Matplotlib Type42 PDF FontFile2/ToUnicode resource chain, rerenders every figure in a temporary directory, compares requested PNG/SVG/PDF content byte-for-byte under the recorded environment, and applies the supported recursive schema checks to a success-candidate result.

Only after those gates does the final `task_requirements` check evaluate acceptance against verified actual documents, real SVG exports and the in-memory success-candidate result. An exact `result.json` acceptance target reads that candidate, not a stale pre-audit disk result. Final success permits no deferred acceptance item. A failure writes itemized `acceptance` evidence and downgrades the public result to a contract-supported failed/partial value. `not_checked` never counts as success. The PDF check is intentionally limited to the documented current-Matplotlib object structure; it is not universal PDF-parser, font-substitution or cross-viewer certification. A repeated identical success or failure audit is deterministic; a different pre-existing `validation.json` is never overwritten.

A non-conflicting terminal audit commit treats `result.json` and `validation.json` as a small rollback-protected application transaction. It snapshots both old byte/existence states, uses atomic replacement for each file, and attempts to restore and verify both old states if either write fails or an interruption occurs between writes. A recoverable write failure reports `TERMINAL_WRITE`; rollback failure still attempts the other restoration, makes a best-effort non-success result recovery and reports `TERMINAL_INTEGRITY`. This is **not** a filesystem-atomic two-file commit and cannot promise rollback after hard power loss or abrupt process termination that prevents rollback code from running.

If audit fails only because an additional effective required file (including an acceptance-only Agent file) or an allowed free-text content field is missing, preserve the failed `validation.json` by moving it into an audit-history directory **outside the output**, add the genuine missing content, and rerun audit in the same output. Do not delete failure evidence or add historical reports to public deliverables. If the case, FigureSpec (including acceptance), source or renderer changed, all hash-bound evidence is stale: preserve the old candidate and render into a new empty directory instead. Never overwrite a different pre-existing audit report.

A zero exit is necessary but not sufficient for scientific quality. Independently recompute task-critical statistics where feasible and compare the original task with acceptance for omissions. Inspect the actual final-size PNGs with the available image viewer, including long labels, legends, units, error bars, cell annotations, clipping, font substitution and visual hierarchy. For multiple figures, inspect every panel or a readable contact sheet plus full-size uncertain panels. Record what was actually seen and what remains `not_checked`; a model's visual self-score is not a numerical correctness proof. Where independent recomputation or review was not actually available, the corresponding independent-check items remain `not_checked`; repeating the same renderer audit does not make them independent or checked.

If audit or visual inspection fails, keep or transition the public status to the contract-supported `partial`/`failed` value, preserve the specific failed checks, and correct the cause in a new candidate. Do not edit only hashes or the validation report to obtain a pass.

## Final delivery

1. Place every actual result under the case-designated output directory (`/app/output` in Harbor), normally including `result.json`, figures, captions, tables, code/specification and evidence required by the contract and acceptance. Preserve the early partial and its limitations until a verified increment can honestly replace it.
2. Ensure `result.json` contains the exact case ID and all original contract fields, with real sources, uncertainty and change records. Effective required files must be actual final files, not placeholders, and final audit must show every mandatory acceptance item checked.
3. Run the same audit against the final destination after copying or moving a reviewed candidate. This final-destination audit is required before a success claim; an additional identical repeat is only an optional deterministic recheck, not a routine second delivery gate. A pre-existing different `validation.json` is never overwritten; resolve the mismatch rather than deleting evidence.
4. Keep limitations concrete: incomplete task transcription, unsupported schema features, unavailable fonts/adapters, authorized exclusions, unverified visual aspects, and statistical assumptions. Data-to-figure agreement does not prove experimental validity, causality, full accessibility, CVD/WCAG compliance, or acceptance by an unspecified journal.
5. For improvement claims, use the same input, tools, model, budget and repetitions for baseline and Skill runs. Report objective defects, rework and runtime separately. Never create a whiteboard, official improvement or benchmark score that the platform did not actually produce.

## Closest non-trigger and scope limits

If the user asks only to clean a table, compute statistics, write a paper, generate a decorative image, or edit a presentation without a scientific chart deliverable, use the relevant workflow instead of this Skill. This Skill does not understand arbitrary natural-language requirements automatically, certify arbitrary statistical tests, extract values from raster images, perform network downloads during rendering, or guarantee identical bytes across changed renderer/library/font environments.
