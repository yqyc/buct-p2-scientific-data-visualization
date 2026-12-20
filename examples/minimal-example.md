# Minimal runnable invocation (V4 development candidate)

This example uses six **invented synthetic observations**. It is an interface demonstration, not an organizer case, scientific result, benchmark answer, accessibility certification or performance claim. The V4 candidate builds on the V3 renderer interface shown here; historical V3 evidence does not establish that this documentation candidate has passed complete V4 validation.

## Example task

The bundled acceptance assertions are transcribed from this example task, not reverse-learned from generated output:

> Create exactly one scatter plot titled 'Illustrative synthetic response by predictor' from all six synthetic observations in `data.csv`, with `predictor_mm` on x in mm, `response_mg` on y in mg, and grouping by `batch`. Show total `n=6` in the figure and export PNG, editable SVG and PDF at 4.5 × 3.2 inches and 300 dpi.

`minimal/figure_spec.json` implements the task and cites `../minimal-example.md#example-task` in every `source.document`. The task gives no explicit A/B display sequence, so `group` deliberately has **no `order` field** and the two observed batches retain the historical alphabetical order. Do not add `order: []` or invent an order assertion; for a different task that explicitly specifies a sequence, use the exact observed-set `group.order`/`category.order` contract in `../references/figure-spec.md` and transcribe that sequence into acceptance.

Its mandatory requirements demonstrate both retained assertion kinds:

1. `scatter-task-schema` applies `json_schema` to `/figures` in `code/figure_spec.json`, checking one identified scatter, its source fields/grouping and the requested export settings. `prefixItems` checks the first figure while `minItems=maxItems=1` prevents an unasserted extra figure.
2. `all-six-observations` applies `json_schema` to the source-recomputed `point_count` in `tables/statistics.json`. The expected integer 6 comes directly from the task sentence above.
3. `visible-svg-labels` applies `svg_text` to the declared real SVG, requiring the task's title, unit-bearing axes and `n=6` within individual editable text nodes.

The quotes aid human traceability; they do not prove complete task transcription or automatically hash the Markdown task file. An independent reviewer must still compare the original task and assertions. If no genuinely independent reviewer is available, record that independent review item as `not_checked` with the reason; do not invent a reviewer or relabel self-review as independent. SVG substring checks do not replace PNG inspection or prove visibility, glyph correctness or lack of collision.

## Run all four commands

From this `examples/minimal/` directory, use a new empty output directory:

```bash
python ../../scripts/scientific_viz.py profile \
  --case case.json \
  --spec figure_spec.json

python ../../scripts/scientific_viz.py plan \
  --case case.json \
  --spec figure_spec.json

python ../../scripts/scientific_viz.py render \
  --case case.json \
  --spec figure_spec.json \
  --output example-output

python ../../scripts/scientific_viz.py audit \
  --case case.json \
  --spec figure_spec.json \
  --output example-output
```

For a new case, an initial sources-only profile spec may contain only `spec_version`, `case_id` and `sources`, with neither `figures` nor `acceptance`. Once a complete spec contains figures, `plan`, `render` and `audit` require `acceptance.version="scientific-viz-acceptance/v1"` and at least one requirement; an old complete spec without it fails with `REQUIREMENTS_MISSING`.

`profile` and `plan` print deterministic JSON to stdout without creating `example-output`; save redirected preflight JSON outside the output directory. For this example, plan should report `render_ready=true`, with the two JSON assertions `checked` and the real-SVG assertion `not_checked/deferred`. That deferred item is listed in `completion_blockers` and is not a pass. Review all `acceptance.results`, not just the exit code.

Render repeats the available-document preflight, exports into staging, re-reads actual staged JSON/SVG and commits only if the executed checks pass. The resulting `result.json` is nevertheless provisional `partial`: final result semantics, complete audit and visual review are still pending.

The first audit at the final destination is **required** before a success claim. It performs the source-recomputing, required-file, export, fresh-rerender, manifest and output-contract gates before `task_requirements`. For this example, a successful final audit should finish with all three acceptance items `checked`, zero acceptance `not_checked`, and contract-supported terminal status `success`. Expected artifacts include one scatter figure in PNG/SVG/PDF, its caption, source-linked tables and ledger, both code entrypoints, a source snapshot, evidence manifest, `result.json` and `validation.json`. These are generated locally, not submitted precomputed answers.

**Optional deterministic recheck:** only when repeat-run byte determinism evidence is needed, run the same unchanged audit a second time:

```bash
python ../../scripts/scientific_viz.py audit \
  --case case.json \
  --spec figure_spec.json \
  --output example-output
```

This second identical audit is optional for ordinary delivery; it does not replace the mandatory first final-destination audit, visual inspection or genuinely independent review. An identical repeat audit leaves byte-identical `validation.json`; a different pre-existing report is never overwritten. If an audit fails only for a missing Agent-supplied effective required file or editable contract-permitted free-text field, move the failed report to audit history outside the output, add the genuine content and rerun. Any case/spec/acceptance/source/renderer change instead requires preserving the old candidate and rendering into a new empty directory.

Inspect the actual final-size PNG before using the figure. The rerun entrypoint is `example-output/code/reproduce.py`, with the same `profile`, `plan`, `render` and `audit` CLI. Byte identity requires the recorded Python, NumPy, Matplotlib, Pillow and font environment. Do not overwrite a nonempty output; choose a new directory for another render.
