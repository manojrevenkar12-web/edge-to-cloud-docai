# SKILLS.md

Repeatable tasks in this repository.

## Onboard a new client form

1. Add its labels to `LABELS` in `src/docai/docs/generate.py` only if they are the client's real labels; the rules
   read variants 0 and 1, so add the new wording to a known variant once it is confirmed.
2. Add a passing and a failing example to `tests/test_rules.py`.
3. `docai dev` and compare the gate's acceptance and the wrong-document rate before and after.

## Add a deployment target

1. Describe it in `configs/targets.yml`: `allowed` data classes, OCR and model throughput, prices.
2. Teach the router in `src/docai/world/sim.py` (`_choose`) and `src/docai/pipeline.py` (`route`) when to use it.
3. Add infrastructure under `infra/` and a test that restricted documents cannot reach it unless allowed.

## Re-set the edge gate

1. Change `gate_grid`, `target_silent_error` or `calibration_margin` in `configs/lab.yml`.
2. `docai export` (writes the new thresholds into `models/doc_type.json`), then `docai dev`.

## Add a claim

1. Add a check to `configs/evals.yml` with `id`, `owner`, `claim`, `metric` (dotted path into the report), `op`,
   and `value` or `compare`. Only before the held-out run.

## Refresh the console screenshots

1. `docai report && cd web && npm run fixture && npm run build && npx vite preview --port 4173`.
2. Capture `docs/screenshots/console.png` at 1280 px wide, and one shot per section.
