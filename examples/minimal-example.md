# Minimal illustrative invocation

This example uses six **invented synthetic observations**. It is an interface demonstration, not an organizer case, scientific result, benchmark answer, or performance claim.

From this `examples/minimal/` directory, run:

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

`profile` and `plan` print deterministic JSON to stdout without creating `example-output`; save redirected preflight JSON outside the output directory. In a new case, `profile` may be run with only `spec_version`, `case_id` and `sources`, before figures are defined. Review `plan.agent_required` and completion blockers before rendering.

Expected generated artifacts after successful execution include one scatter figure in PNG/SVG/PDF, its caption, source-linked tables and ledger, both code entrypoints, a source snapshot, evidence manifest, and `result.json` with the contract-supported terminal status `success`. These are **illustrative generated outputs**, not submitted precomputed answers. Inspect the actual PNG before using the figure.

The rerun entrypoint is `example-output/code/reproduce.py`, with the same `profile`, `plan`, `render` and `audit` CLI. Byte identity requires the recorded Python, NumPy, Matplotlib, Pillow and font environment. Do not overwrite a nonempty output; choose a new directory for another run.
