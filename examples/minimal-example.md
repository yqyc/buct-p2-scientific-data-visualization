# Minimal runnable invocation

This example uses six **invented synthetic observations**. It demonstrates only the interface, not an organizer case, scientific finding, benchmark answer, accessibility certification or performance claim.

## Example task

The bundled acceptance assertions are transcribed from this example task, not reverse-learned from generated output:

> Create exactly one scatter plot titled 'Illustrative synthetic response by predictor' from all six synthetic observations in `data.csv`, with `predictor_mm` on x in mm, `response_mg` on y in mg, and grouping by `batch`. Show total `n=6` in the figure and export PNG, editable SVG and PDF at 4.5 × 3.2 inches and 300 dpi.

`minimal/figure_spec.json` implements this task and cites `../minimal-example.md#example-task` in every `source.document`. The task specifies no A/B display sequence, so `group` has no `order` field and no order assertion is invented.

Its three mandatory requirements demonstrate the supported interfaces:

1. `scatter-task-schema` uses `json_schema` on `/figures` in `code/figure_spec.json` to check one identified scatter, its source mapping and requested export settings.
2. `all-six-observations` uses `json_schema` on the source-recomputed `point_count` in `tables/statistics.json`; 6 is stated by the example task and independently countable from `data.csv`.
3. `visible-svg-labels` uses `svg_text` on the declared SVG for the title, unit-bearing axes and `n=6` within individual editable text nodes.

Quotes aid human traceability but do not prove complete transcription. This example adds no external-reviewer acceptance; reviewer availability alone is not a success blocker. SVG substrings do not replace final PNG inspection or prove visibility, glyph correctness or lack of collision.

## Run the four commands

From this `examples/minimal/` directory, use the new `example-output` path; leave it absent or empty and never prepopulate it before rendering:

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

For a new case, an initial sources-only profile spec may contain only `spec_version`, `case_id` and `sources`. Once a complete spec contains figures, `plan`, `render` and `audit` require `acceptance.version="scientific-viz-acceptance/v1"` and at least one requirement; otherwise they fail with `REQUIREMENTS_MISSING`.

`profile` and `plan` print JSON without creating `example-output`; redirect preflight JSON only to a separate work location. Here, plan should report `render_ready=true`, with the JSON assertions checked and the real-SVG assertion deferred until render. A committed render is a real provisional `partial`, not final success.

In this portable demo, `example-output` is both the new candidate and final audit destination. In Harbor, render instead into a new empty `/app/work/candidate-*`; the first successful render is the earliest real partial. Only then promote or copy that candidate non-destructively to `/app/output` and run the required first audit there. Never hand-create a nonempty `/app/output` before rendering. Later case/spec/source/renderer changes require a preserved old candidate and another new empty work candidate.

The first final-destination audit should finish with all three acceptance items `checked` and contract-supported `success`; an unchanged identical repeat audit is optional, and a different pre-existing `validation.json` is never overwritten. Inspect the actual final-size PNG before use. The rerun entrypoint is `example-output/code/reproduce.py`, with the same four commands; byte identity requires the recorded renderer, dependencies and fonts.
