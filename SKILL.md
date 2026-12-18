---
name: scientific-data-visualization
description: Create and audit reproducible scientific charts from actual CSV, headerless text, or read-only SQLite data when the task requires real figure files, source-linked statistics, axis/unit/error-bar definitions, captions, accessible visual encodings, or publication/export checks. Use for research data visualization, chart correction, and data-to-figure consistency review. Do not use for data cleaning without a figure deliverable, purely artistic image generation, paper writing, or unsupported statistical inference.
---

# Scientific data visualization

Produce actual figures and a verifiable chain from source rows to visual elements. A polished image with an unverified statistic is not a completed result.

## Dependencies and setup

The validated environment is Python 3.12.14, NumPy 2.5.3, Matplotlib 3.11.2 and Pillow 12.3.0. The only runtime script is `scripts/scientific_viz.py` under this Skill; it uses the Python standard library, these three third-party packages from their official Python package distributions, and Matplotlib's Agg backend. Prefer the actual platform-preinstalled versions listed in `environment/resources.yaml`; the official run requires no package installation or network access. For a separate local environment that lacks them and permits installation, use `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`. Other versions may execute but are not certified for byte-identical output.

DejaVu Sans is the default Matplotlib font. CJK or special characters require an actually installed fallback family declared in `export.font_families`; missing-glyph warnings are blocking. Do not claim that a font or dependency exists until the runtime check succeeds.

## Read the actual case first

1. Read the supplied `case.json`, `task.md`, data dictionary, materials and the available `environment/resources.yaml`. Resolve files from the actual case, not from this instruction's examples.
2. Record the exact `case_id`, scientific question, independent observation unit, field meanings, units, missing-value conventions, authorized filters/exclusions, requested figures, statistical annotations, final dimensions, formats and destination.
3. Recursively read the original `output_contract`. Preserve every required field, nested type, enum, `additionalProperties` rule and `required_files` entry. If the contract uses an unsupported constraint or an unknown required value, report it; never silently drop it.
4. Inspect the actual source before choosing a chart. Do not infer measurements or units from names such as Iris, Wine, Concrete, or from a domain label. Do not assume that pandas, Excel, LibreOffice, a network, or a particular font exists.
5. Treat original data and databases as read-only. Do not silently deduplicate, delete outliers, impute, sample, top-N, smooth, normalize, or change statistical definitions.

This Skill's bundled adapters accept CSV/headerless text and read-only SQLite. If the supplied material is XLS, XLSX, PDF, another database, or another unsupported form, use only an actually available, documented tool to extract it into the work directory and preserve the source/extraction record. If no such tool exists, deliver a partial result with the exact blocker rather than inventing data.

## Plan the figure before rendering

Read `references/figure-spec.md` and write a case-specific `figure_spec.json` in the work directory.

For every figure, state:

- the claim or comparison it supports and why the chart type fits;
- source adapter, explicit filters, variables, units, scales, grouping and ordering;
- sample size and aggregation;
- error bars as SD, SE or none, with ddof where applicable;
- correlation cells as pairwise-complete Pearson r with exact n;
- percentile method and whisker definition for boxplots;
- final physical width/height, DPI, formats, minimum font size and real font fallback list;
- a caption that distinguishes observed results from interpretation and uncertainty.

Use position/length on shared scales for accurate comparison. Bars use a zero baseline. Bar `show_n` defaults to true and places exact `n=<integer>` labels outside error ranges (or bar ends when errors are none), including below negative bars; keep the generated second title line and caption truthful about SD/SE/none and n placement. Set `show_n=false` only when intended: the figure and caption then explicitly say that bar n labels are not shown. Use log scales only for positive values with declared exclusions. Do not use pie charts by default for unordered comparisons, dual axes to imply agreement, or color as the only group channel. The bundled renderer enforces conservative physical category budgets; widen the final figure or use a scientifically authorized explicit filter/new figure instead of hiding categories.

The renderer supports scatter, line, bar, histogram, boxplot and Pearson heatmap. It does not invent p-values, significance stars, causal interpretations, journal rules, or missing scientific metadata. Use another available method only when the case requires it and its exact assumptions and source can be recorded; otherwise state the limitation.

## Render without overwriting prior work

Resolve `scientific_viz.py` relative to the loaded Skill directory. From any working directory, run:

```bash
python <skill-dir>/scripts/scientific_viz.py render \
  --case <actual-case.json> \
  --spec <work-directory>/figure_spec.json \
  --output <new-empty-output-directory>
```

Use a versioned directory under the work area for iterations. The command refuses to overwrite a nonempty directory. Do not delete a previous candidate merely to make a new run possible.

The renderer uses local files only and produces requested PNG/SVG/PDF figures, structured plot data and statistics, per-element visual ledger, captions, source hashes, environment, accessibility notes, run log, evidence manifest and a provisional result. Numeric values and file metadata come from execution, not model memory.

Every render writes both `code/scientific_viz.py` and `code/reproduce.py` as byte-exact copies of the renderer that actually ran. Use `code/reproduce.py` as the unified rerun entrypoint with the same `render`/`audit` arguments. Never replace it with an independently written plotting program, a visually different implementation, or a wrapper that changes behavior; the audit checks both copies byte-for-byte and binds them in reproduction evidence and the manifest.

If rendering fails, preserve the diagnostic and earlier candidate. Correct the specification or use an available adapter; do not bypass a data, font, path, SQL, category-budget or export failure by relabelling it as success.

## Map the public result to the original contract

The renderer projects common fields into the actual schema, including strict `additionalProperties:false` objects. It recognizes direct schemas and the documented wrappers, `status`/`run_status`, `deliverables`, `change_records`, and terminal values such as `success` or `complete` when allowed by the actual enum. Whenever `deliverables` is permitted and has no `maxItems`, preserve the complete normalized union of actual generated artifacts and every original `required_files` entry. With `maxItems`, never exceed it: retain paths in the deterministic order `result.json`; complete figure bundles in FigureSpec order (all declared formats, then the caption); `code/scientific_viz.py`, `code/reproduce.py`, `code/figure_spec.json`; plot data and statistics; provenance, reproduction, manifest, environment, visual ledger, normalized contract, run log and accessibility evidence; additional required-only files; source snapshots; then other eligible paths. A figure bundle that does not fit is omitted whole, and `required_files` cannot reintroduce only part of it. Reach `minItems` or fail explicitly with `CONTRACT_FAIL`; never invent placeholders.

`maxItems` limits **only the public `deliverables` enumeration**. It does not reduce generated files, the complete evidence manifest, or `required_files`: every required file is still checked by audit whether or not it is publicly enumerated. Additional required files must therefore be real by audit, and only the current audit's own required `validation.json` may be pending on first audit. Render and audit share the same selection algorithm, so omitting lower-priority optional evidence from `deliverables` is not an audit failure.

Use top-level `spec.result_values` only for otherwise unknown contract-required values whose content is justified by the actual case and generated artifacts. It cannot override generated case IDs, figure references, statistics or status. Do not add internal evidence fields that a strict public contract forbids; the evidence remains in its own files.

All public paths must be output-relative POSIX paths. All source paths in the spec must be case-relative. Never include credentials, local home paths, tokens, or irrelevant machine details in the deliverables.

## Audit independently and inspect the rendering

Run:

```bash
python <skill-dir>/scripts/scientific_viz.py audit \
  --case <actual-case.json> \
  --spec <work-directory>/figure_spec.json \
  --output <candidate-output-directory>
```

The audit reloads the actual sources, recomputes every plot-data/statistics/ledger element, checks source and contract hashes, verifies both byte-identical code entrypoints and the complete evidence manifest, validates public result references and required files, reopens exports, rerenders every figure in a temporary directory, compares the requested PNG/SVG/PDF content byte-for-byte under the recorded environment, and applies the supported recursive schema checks. A failed or repeated audit is deterministic; a different pre-existing `validation.json` is never overwritten.

A zero exit is necessary but not sufficient for scientific quality. Inspect the actual final-size PNGs with the available image viewer, including long labels, legends, units, error bars, cell annotations, clipping, font substitution and visual hierarchy. For multiple figures, inspect every panel or a readable contact sheet plus full-size uncertain panels. Record what was actually seen and what remains `not_checked`; a model's visual self-score is not a numerical correctness proof.

If audit or visual inspection fails, keep or transition the public status to the contract-supported `partial`/`failed` value, preserve the specific failed checks, and correct the cause in a new candidate. Do not edit only hashes or the validation report to obtain a pass.

## Final delivery

1. Place every actual result under the case-designated output directory, normally including `result.json`, figures, captions, tables, code/specification and evidence required by the contract.
2. Ensure `result.json` contains the exact case ID and all original contract fields, with real sources, uncertainty and change records. Required files must be the actual final files, not placeholders.
3. Run the same audit against the final destination after copying or moving a reviewed candidate. A pre-existing different `validation.json` is never overwritten; resolve the mismatch rather than deleting evidence.
4. Keep limitations concrete: unsupported schema features, unavailable fonts/adapters, authorized exclusions, unverified visual aspects, and statistical assumptions. Data-to-figure agreement does not prove experimental validity, causality, full accessibility, or acceptance by an unspecified journal.
5. For improvement claims, use the same input, tools, model, budget and repetitions for baseline and Skill runs. Report objective defects, rework and runtime separately. Never create a whiteboard or benchmark score that the platform did not actually produce.

## Closest non-trigger and scope limits

If the user asks only to clean a table, compute statistics, write a paper, generate a decorative image, or edit a presentation without a scientific chart deliverable, use the relevant workflow instead of this Skill. This Skill does not certify arbitrary statistical tests, extract values from raster images, perform network downloads during rendering, or guarantee identical bytes across changed renderer/library/font environments.
