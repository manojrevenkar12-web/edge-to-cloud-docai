# AGENTS.md

edge-to-cloud-docai: one document-AI service (OCR, int8 classifier, rules, validators, routing) deployed to Azure
Functions, an on-prem GPU server and Jetson edge boxes, measured on a simulated quarter of four public bodies.

## Invariants

1. **Restricted documents never reach the cloud.** `configs/targets.yml` lists what each target may receive; the
   router obeys it, the Event Grid handler refuses any non-public/internal inbox, and Terraform creates no
   restricted container. `tests/test_routing.py` and `tests/test_service.py` check this.
2. **The answer key stays in the world.** The truth of each document (`truth`, `type`) is only read by
   `extract.rules.correct` for scoring. The gate, router and validators see only what a system would have.
3. **A model's answer is trusted only when corroborated.** Validators prove what they can (check digit, office
   prefix, register, invoice arithmetic); with `agree` every field must match the rules' independent read or be
   proven. Anything else goes to a clerk.
4. **The gate is set on the past.** Gate thresholds come from the calibration pool (`calibration_seed`), never from
   the quarter being scored, at half the target error rate.
5. **Same seed, same luck.** Per-arrival randomness is keyed by (split, seed, arrival id) with crc32; every design
   meets the same documents and the same luck.
6. **Settings live in config.** World in `configs/world.yml`, targets and prices in `configs/targets.yml`, designs,
   gate grid and sweep in `configs/lab.yml`, claims in `configs/evals.yml`.
7. **Generated files are never edited by hand:** `README.md` (from `docs/README.template.md`),
   `web/public/data/report.json`, `reports/*.json`, `models/*`.
8. **Held-out runs once.** `docai heldout --confirm` writes `reports/heldout.lock`. Log every run in
   `docs/HELDOUT_LOG.md`, failures included. `docai check` fails if a decision file changes after the lock.

## Commands

```bash
pip install -e ".[dev]"            # plus tesseract-ocr with eng, fra, deu
docai export && docai dev && docai report && docai check
pytest -q && ruff check src tests
cd web && npm ci && npm run fixture && npx tsc -b && npm test && npm run build
```

## Conventions

- Python 3.11+, ruff, line length 120; tests in `tests/`, one file per area.
- Frontend: feature folders under `web/src/features`, tokens in `web/src/shared/theme.css`, every view handles
  loading, error and empty states, motion respects reduced motion; colours mean where a document was handled.
- Commits: plain imperative subject; author Manoj Kumar Prakash.
