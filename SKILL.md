---
name: scientific-data-visualization
description: Create and audit reproducible scientific charts from actual CSV, headerless text, or read-only SQLite data when the task requires real figure files, source-linked statistics, axis/unit/error-bar definitions, captions, explicit task acceptance checks, accessible visual encodings, or publication/export checks. Use for research data visualization, chart correction, and data-to-figure consistency review. Do not use for data cleaning without a figure deliverable, purely artistic image generation, paper writing, or unsupported statistical inference.
---

# Scientific data visualization

Produce actual figures and a verifiable chain from source rows to visual elements. A polished image with an unverified statistic is not a completed result. The renderer also executes explicit, task-transcribed acceptance assertions; these mechanical checks supplement rather than replace scientific and visual review.

## Dependencies and setup

The validated environment is Python 3.12.14, NumPy 2.5.3, Matplotlib 3.11.2 and Pillow 12.3.0. The only runtime script is `scripts/scientific_viz.py` under this Skill; it uses the Python standard library, these three third-party packages from their official Python package distributions, and Matplotlib's Agg backend. Use the runtime's actual preinstalled packages; when the platform supplies an external `environment/resources.yaml`, consult it as environment metadata rather than a file bundled in this Skill. The validated platform run requires no package installation or network access. For a separate local environment that lacks them and permits installation, use `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`. Other versions may execute but are not certified for byte-identical output.

DejaVu Sans is the default Matplotlib font. CJK or special characters require an actually installed fallback family declared in `export.font_families`; missing-glyph warnings are blocking. Do not claim that a font or dependency exists until the runtime check succeeds.

## Harbor paths, public budget, and honest progress

- `/app/submission` is the Harbor authoring location for the root `SKILL.md` and required text resources. At execution the Skill is already installed at `/skills/weekly-skill`; do not perform authoring, move Skill files, or resolve the renderer from a development checkout. Read the actual `/input/case.json` and supplied task, keep iterations under `/app/work`, and place final deliverables under `/app/output`. The portable CLI below remains unchanged.
- The published overall execution budget is **64 model requests, 900 seconds, and 16384 tokens per response including reasoning**. Do not invent per-case allocations or consumption figures.
- Do not hand-create files in `/app/output` or otherwise make it nonempty before a real render. Render into a new empty `/app/work/candidate-*`; the first successfully committed render is the earliest real provisional partial. Only then non-destructively promote or copy that usable candidate to `/app/output`, with real artifacts, sources, uncertainty, changes and limitations. Keep later iterations in new work candidates, preserve prior candidates and validation evidence, and audit the final destination before claiming success. Never replace a usable partial with an unverified success claim.
- Record **material missing**, **cannot determine**, and **execution failed** as distinct explanations in contract-permitted fields or separate evidence. Do not add forbidden public fields under a strict schema.

## Read the actual case first

1. Read the supplied `case.json`, `task.md`, data dictionary and materials. If the platform separately supplies `environment/resources.yaml`, read that external environment metadata too; it is not bundled with this Skill. Resolve case files from the actual case, not from this instruction's examples.
2. Record the exact `case_id`, scientific question, independent observation unit, field meanings, units, missing-value conventions, authorized filters/exclusions, requested figures, statistical annotations, final dimensions, formats and destination.
3. Recursively read the original `output_contract`. Preserve every required field, nested type, enum, `additionalProperties` rule and `required_files` entry. If the contract uses an unsupported constraint or an unknown required value, report it; never silently drop it.
4. Inspect the actual source before choosing a chart. Do not infer measurements or units from names such as Iris, Wine, Concrete, or from a domain label. Do not assume that pandas, Excel, LibreOffice, a network, or a particular font exists.
5. Treat original data and databases as read-only. Do not silently deduplicate, delete outliers, impute, sample, top-N, smooth, normalize, or change statistical definitions.

This Skill's bundled adapters accept CSV/headerless text and read-only SQLite. If the supplied material is XLS, XLSX, PDF, another database, or another unsupported form, use only an actually available, documented tool to extract it into the work directory and preserve the source/extraction record. If no such tool exists, deliver a partial result with the exact blocker rather than inventing data.

Treat actual supplied PDFs and original or cited papers as read-only factual sources. Read the actual document, record its identity and extraction tool/version, and retain page or other source locations for values used. Harbor supplies the actual PDF without a pre-extracted answer layer; never depend on, request, or invent one. Work-directory text extraction is only a derived reading aid: verify task-critical content against the actual PDF/paper. If the document is absent, unreadable or scientifically ambiguous, use the distinct explanations above.

Only when the actual task requires editable Office, slide or diagram outputs, create them with real available tools and a genuinely rendered PDF or PNG preview. Record the rendering tool/version, source artifact and preview path, and inspect the real preview. If preview rendering is unavailable or fails, retain honest editable work, deliver partial and record the blocker; never invent a preview or rename an unrelated image. Do not add Office deliverables to an ordinary chart-only task or put runtime binaries in the text-only Skill package.

## Transcribe the task into mandatory acceptance

Read `references/figure-spec.md`, then add top-level `acceptance` with `version="scientific-viz-acceptance/v1"` and a nonempty `requirements` array to every complete FigureSpec. Transcribe only requirements from **the original task and output contract**, using the actual case, data dictionary and materials to interpret them, with an exact `source.document` and `source.quote` for each item. Do not add SE, CI, significance tests, extra statistical methods, exact numeric expectations, tighter precision or extra deliverables merely as good practice. Do not learn `const`, counts, labels or ordering by inspecting current renderer output, and do not turn a task placeholder into an expected value. For a required data-derived numeric expectation, independently recompute it from the original source data before writing the assertion; copy task-declared constants exactly and never rely on memory or current output. If a requirement or required value is ambiguous, unsupported or cannot be determined, record `cannot_determine` or the applicable blocker instead of inventing an assertion.

Two read-only assertion kinds are available:

- `json_schema`: resolve an RFC 6901 `pointer` in an output JSON document and apply the shared, deliberately small JSON Schema subset;
- `svg_text`: require case-sensitive substrings within individual editable `<text>` nodes of a FigureSpec-declared SVG.

**Wrapped-tick acceptance:** never force a potentially wrapped full category name into one `svg_text` requirement. Declare full task/source-derived category identity and required order in JSON; inspect every visible line and independently reconstruct text nodes in document order within each `xtick_N`, checking ordered lossless recovery against the original name without joining different ticks. Per-line `contains` is not identity/order evidence. Never turn renderer-observed line breaks into task expectations. If a strict continuous-name-in-one-node requirement conflicts with permitted wrapping, state that it cannot be certified rather than silently weakening it.

Every requirement is mandatory. Unknown fields are rejected, and `not_checked`/`deferred` is not a pass. Prefer stable object keys over array indices. If an array pointer such as `/figures/0` is unavoidable, assert that figure's `figure_id` in the same parent-object schema so a reorder cannot silently retarget the requirement. SVG text checks do not establish visibility, lack of clipping/collision, glyph correctness or scientific completeness.

The `source.document/quote` fields support human traceability only: they do not drive calculation, prove complete natural-language understanding, or automatically bind the quoted task file into the hash chain. When genuinely available, an independent reviewer should compare the original task with the transcribed requirements for omissions. Record whether that external review occurred, but do not create a mandatory acceptance item for reviewer or independent-implementation availability and do not block an otherwise successful result solely because an external reviewer is unavailable, unless the original task or contract explicitly requires independent review. Record unperformed independent review as `not_checked` in separate review evidence where applicable; never invent a reviewer/report or relabel self-review as independent. Mechanical acceptance plus renderer self-audit is not independent statistical validation, scientific/causal approval, or journal certification.

If the original task/contract or an effectiveness claim depends on an independent checker, deliver its real implementation, exact runnable entrypoint and actual results with the relevant evidence, including its coverage and limitations. Do not claim portable independent validation from a filename, an inaccessible external script, or a purported complete hash; compute hashes only for actual bytes and mark unperformed checks honestly. This conditional evidence requirement does not add a universal runtime dependency or a new mandatory acceptance item.

## Profile the source and preflight the delivery

For a new case, first create a **sources-only** `figure_spec.json` containing `spec_version`, the exact `case_id` and declared `sources`; do not guess scientific meanings or units from column names. This profile-only exception needs neither `figures` nor `acceptance`. Run:

```bash
python <skill-dir>/scripts/scientific_viz.py profile \
  --case <actual-case.json> \
  --spec <work-directory>/figure_spec.json
```

`profile` prints deterministic source hashes, row/column counts, missing/non-finite counts, distinct counts and numeric ranges to stdout. It does not create an output directory or recommend scientific interpretations. If saving the JSON, redirect it to a file under the work directory, never into the future render output.

After adding complete `figures` and mandatory `acceptance`, run the same script with `plan` instead of `profile`. A legacy complete spec with `figures` but no acceptance fails `plan`, `render` and `audit` with `REQUIREMENTS_MISSING`; the sources-only exception applies to `profile` only.

`plan` performs real source preparation and contract projection without exporting. Review effective mappings, `agent_required`, `missing_result_values`, `result_value_errors`, `predicted_deliverables`, `required_not_enumerated`, and every item in `acceptance.results`. Plan evaluates available in-memory specification/plot/statistics/ledger/accessibility documents. A real SVG, final result, provenance file or Agent-supplied target can remain `not_checked/deferred`; an evaluable failure sets `render_ready=false` and exits nonzero. Fix every evaluable failure before rendering. Supply every `agent_required` file with genuine case-specific content before audit, including acceptance-only external files. A successful plan is not a figure export, complete schema audit, visual inspection or scientific approval; its `deferred` checks remain mandatory.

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

Use position/length on shared scales for accurate comparison. Bars use a zero baseline. Bar `show_n` defaults to true and places exact `n=<integer>` labels outside error ranges (or bar ends when errors are none), including below negative bars; keep the generated second title line and caption truthful about SD/SE/none and n placement. Set `show_n=false` only when intended: the figure and caption then explicitly say that bar n labels are not shown. Use log scales only for positive values with declared exclusions. Do not use pie charts by default for unordered comparisons, dual axes to imply agreement, or color as the only group channel. The bundled renderer enforces conservative physical category budgets; widen the final figure or use a scientifically authorized explicit filter/new figure instead of hiding categories.

The renderer supports scatter, line, bar, histogram, boxplot and Pearson heatmap. The renderer does not invent p-values, significance stars, causal interpretations, journal rules, or missing scientific metadata. Use another available method only when the case requires it and its exact assumptions and source can be recorded; otherwise state the limitation.

Scatter uses alpha 0.60 by default while preserving every original coordinate and source row ID. It computes exact unique-coordinate and coincidence counts globally, within groups and across groups; captions disclose them. Every scatter displays total n, and exact coincidence adds unique-site/max-row information to the subtitle. Transparency improves density reading but cannot make coincident observations individually visible; never claim otherwise. Histogram and boxplot subtitles expose verified n and bin/whisker definitions. Heatmap subtitles define r and pairwise-complete n.

### Real narrow-layout and legend gates

At declared `placement_width_in <= 4.0`, the renderer uses actual font measurements to wrap titles, subtitles, axis labels and heatmap tick labels at the unchanged font size, without truncation. It lays out directly on the requested fixed canvas; it does not render wide and shrink afterward. A single over-wide token may be split at character boundaries, so attractive typography for arbitrary labels is not guaranteed. The 4.0-inch branch threshold is an implementation gate, not a journal standard.

Grouped scatter/line legends first measure four inside corners. If every corner intersects data, the renderer measures figure-level `outside lower center` first and `outside center right` second. An outside candidate is accepted only with zero measured data collision, full canvas containment and sufficient remaining axes area; otherwise export fails with `LAYOUT_LEGEND_UNFITTABLE` rather than covering data. This does not guarantee that every right-side or dense-data layout will fit.

Ordinary final-layout recovery is collision-only and runs at most once. For bar, boxplot and categorical-x line charts, only actually overlapping category ticks are losslessly wrapped without changing order, locations or font size. For bar `n` labels, positive and negative anchor partitions alternate independently, moving every second label outward by measured text height plus clearance. No collision means no ordinary rearrangement. Residual tick/n-label collisions or clipping block export with `LAYOUT_TICK_COLLISION`, `LAYOUT_N_LABEL_COLLISION` or the clipping error; do not hide, truncate or silently shrink text to force a pass.

Narrow heatmaps use wrapped ticks, a horizontal colorbar and `aspect="auto"`; ordinary-width heatmaps start with square-cell aspect and a vertical colorbar. An ordinary-width heatmap first attempts the original layout without controlled wrapping and keeps it when no recovery condition occurs. A final-geometry tick collision, or `LAYOUT_CLIPPED` from the first text-fitting pass before tick-collision measurement, discards the unexported figure and requests the same single clean rebuild from unchanged prepared data. The early-clip conversion applies only to an unrecovered ordinary-width heatmap: narrow figures, an already-recovered figure, non-heatmaps and other error codes retain their original paths. Recovery starts controlled wrapping from stable initial geometry and is permitted at most once; residual clipping, collisions or other geometry failures remain blocking. Narrow cells omit the repeated `r=` prefix while retaining the numeric r and requested n, with r defined elsewhere on the figure.

**Every heatmap, wide or narrow**, passes through final tick/cell geometry gates: adjacent x/y tick-label intersections raise `LAYOUT_TICK_COLLISION`, annotation overflow beyond its own cell raises `LAYOUT_CELL_TEXT_OVERFLOW`, and unrecovered canvas clipping raises `LAYOUT_CLIPPED`. These checks use final declared-size geometry and do not silently shrink fonts, rotate labels, drop variables or truncate text. They are not a promise that every matrix size or long label can be accommodated.

### Heatmap grayscale direction and RGB8 annotation contrast

Heatmaps use `cividis` with the fixed norm `[-1, 1]`; the colorbar explicitly states `Pearson r: dark=-1, light=+1`. Thus low r is dark and high r is light, including in an ordinary grayscale rendering, while the printed signed r and n retain the numerical encoding. This does not guarantee appearance on every printer or display.

For each cell, the renderer requests Matplotlib's quantized RGB8 `cividis` color with `bytes=True`, converts those 8-bit channels to sRGB relative luminance, computes black and white contrast, selects the larger-contrast annotation color, and records both candidates and the selected ratio. This avoids computing evidence from unquantized colormap floats. It does not by itself prove every final antialiased pixel, complete WCAG compliance, color-vision-deficiency (CVD) accessibility, or independent visual approval. Never claim CVD/WCAG certification.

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

The renderer uses local files only and produces requested PNG/SVG/PDF figures, structured plot data and statistics, per-element visual ledger, captions, source hashes, environment, accessibility notes, run log, a renderer-generated core-evidence manifest (scope and exclusions in `references/figure-spec.md`) and a provisional result. Numeric values and file metadata come from execution, not model memory.

Every render writes both `code/scientific_viz.py` and `code/reproduce.py` as byte-exact copies of the renderer that actually ran. Use `code/reproduce.py` as the unified rerun entrypoint with the same `profile`/`plan`/`render`/`audit` arguments. Never replace it with an independently written plotting program, a visually different implementation, or a wrapper that changes behavior; the audit checks both copies byte-for-byte and binds them in reproduction evidence and the manifest.

If rendering fails, preserve the diagnostic and earlier candidate. Correct the specification or use an available adapter; do not bypass a data, font, path, SQL, category-budget, acceptance, layout or export failure by relabelling it as success.

## Map the public result to the original contract

The renderer defines `effective_required_files = original output_contract.required_files ∪ every acceptance.path`, preserving first occurrence. This one set drives `agent_required`, the deliverable selector, `required_not_enumerated` and audit file-existence checks. Acceptance-only Agent files are not fabricated by render and are not added to the renderer-generated core-evidence manifest merely by being named; normal generated targets retain their existing manifest coverage.

The renderer projects common fields into the actual schema, including strict `additionalProperties:false` objects. It recognizes direct schemas and the documented wrappers, `status`/`run_status`, `deliverables`, `change_records`, and terminal values such as `success` or `complete` when allowed by the actual enum. Whenever `deliverables` is permitted and has no `maxItems`, preserve the complete normalized union of actual generated artifacts and every effective required-file entry. With `maxItems`, never exceed it: retain paths in the deterministic order `result.json`; complete figure bundles in FigureSpec order (all declared formats, then the caption); `code/scientific_viz.py`, `code/reproduce.py`, `code/figure_spec.json`; plot data and statistics; provenance, reproduction, manifest, environment, visual ledger, normalized contract, run log and accessibility evidence; additional required-only files; source snapshots; then other eligible paths. A figure bundle that does not fit is omitted whole, and required-file entries cannot reintroduce only part of it. Reach `minItems` or fail explicitly with `CONTRACT_FAIL`; never invent placeholders.

`maxItems` limits **only the public `deliverables` enumeration**. It does not reduce generated files, the renderer-generated core-evidence manifest within its documented scope, or effective required files: every required file is still checked by audit whether or not it is publicly enumerated. Additional required files must therefore be real by audit, and only the current audit's own required `validation.json` may be pending on first audit. Render and audit share the same selection algorithm, so omitting lower-priority optional evidence from `deliverables` is not an audit failure.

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

The audit reloads the actual sources, recomputes every plot-data/statistics/ledger element, checks source and contract hashes, verifies both byte-identical code entrypoints and the manifest within the documented renderer-generated scope, validates public result references and all effective required files, reopens exports, checks the current Matplotlib Type42 PDF FontFile2/ToUnicode resource chain, rerenders every figure in a temporary directory, compares requested PNG/SVG/PDF content byte-for-byte under the recorded environment, and applies the supported recursive schema checks to a success-candidate result.

Only after those gates does the final `task_requirements` check evaluate acceptance against verified actual documents, real SVG exports and the in-memory success-candidate result. An exact `result.json` acceptance target reads that candidate, not a stale pre-audit disk result. Final success permits no deferred acceptance item. A failure writes itemized `acceptance` evidence and downgrades the public result to a contract-supported failed/partial value. `not_checked` never counts as success. The PDF check is intentionally limited to the documented current-Matplotlib object structure; it is not universal PDF-parser, font-substitution or cross-viewer certification. A repeated identical success or failure audit is deterministic; a different pre-existing `validation.json` is never overwritten.

A non-conflicting terminal audit commit treats `result.json` and `validation.json` as a small rollback-protected application transaction. It snapshots both old byte/existence states, uses atomic replacement for each file, and attempts to restore and verify both old states if either write fails or an interruption occurs between writes. A recoverable write failure reports `TERMINAL_WRITE`; rollback failure still attempts the other restoration, makes a best-effort non-success result recovery and reports `TERMINAL_INTEGRITY`. This is **not** a filesystem-atomic two-file commit and cannot promise rollback after hard power loss or abrupt process termination that prevents rollback code from running.

If audit fails only because an additional effective required file (including an acceptance-only Agent file) or an allowed free-text content field is missing, preserve the failed `validation.json` by moving it into an audit-history directory **outside the output**, add the genuine missing content, and rerun audit in the same output. Do not delete failure evidence or add historical reports to public deliverables. If the case, FigureSpec (including acceptance), source or renderer changed, all hash-bound evidence is stale: preserve the old candidate and render into a new empty directory instead. Never overwrite a different pre-existing audit report.

A zero exit is necessary but not sufficient for scientific quality. Independently recompute task-critical statistics where feasible and compare the original task with acceptance for omissions. Inspect the actual final-size PNGs with the available image viewer, including long labels, legends, units, error bars, cell annotations, clipping, font substitution and visual hierarchy. For multiple figures, inspect every panel or a readable contact sheet plus full-size uncertain panels. Record what was actually seen and what remains `not_checked`; a model's visual self-score is not a numerical correctness proof.

If audit or visual inspection fails, keep or transition the public status to the contract-supported `partial`/`failed` value, preserve the specific failed checks, and correct the cause in a new candidate. Do not edit only hashes or the validation report to obtain a pass.

## Final delivery

1. Place every actual result under the case-designated output directory, normally including `result.json`, figures, captions, tables, code/specification and evidence required by the contract and acceptance.
2. Ensure `result.json` contains the exact case ID and all original contract fields, with real sources, uncertainty and change records. Effective required files must be actual final files, not placeholders, and final audit must show every mandatory acceptance item checked.
3. Run the same audit against the final destination after copying or moving a reviewed candidate. This first final-destination audit is required before a success claim; an unchanged identical repeat is only an optional deterministic recheck, not a routine second delivery gate. A pre-existing different `validation.json` is never overwritten; resolve the mismatch rather than deleting evidence.
4. Keep limitations concrete: incomplete task transcription, unsupported schema features, unavailable fonts/adapters, authorized exclusions, unverified visual aspects, and statistical assumptions. Data-to-figure agreement does not prove experimental validity, causality, full accessibility, CVD/WCAG compliance, or acceptance by an unspecified journal.
5. For improvement claims, use the same input, tools, model, budget and repetitions for baseline and Skill runs. Report objective defects, rework and runtime separately. Never create a whiteboard, official improvement or benchmark score that the platform did not actually produce.

## Closest non-trigger and scope limits

If the user asks only to clean a table, compute statistics, write a paper, generate a decorative image, or edit a presentation without a scientific chart deliverable, use the relevant workflow instead of this Skill. This Skill does not understand arbitrary natural-language requirements automatically, certify arbitrary statistical tests, extract values from raster images, perform network downloads during rendering, or guarantee identical bytes across changed renderer/library/font environments.
