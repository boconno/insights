# Build plan

Each step is one commit (or a small set) reviewed before the next. Decisions behind the
steps are in [`adr/`](adr/README.md).

| # | Step | Repo | Runs on | State |
|---|---|---|---|---|
| 1 | Commit the ADRs; scaffold this repo (uv, lint, tests, CI, secrets scan) | insights | Mac | done (7a791a1) |
| 2 | Synthetic data generator, starting with amex's grain mart (radar and WHOOP join when their contracts exist, steps 9 and 10) | insights | Mac, CI | done |
| 3 | MetricFlow spike (ADR 014), then the semantic layer for amex metrics | insights | Mac (synthetic) | done |
| 4 | Sensitivity tags and Parquet export of contract marts (model contracts already exist) | amex-pipeline | Mac, then Pi | built; deploys with step 6 |
| 5 | Metrics API with tests and its JSON contract ([api-contract.md](api-contract.md)) | insights | Mac (synthetic) | done |
| 6 | Deploy the API on the Pi (with amex step 4 and the export folder); onboard it to pipeline-monitor (ADR 015, [deploy guide](../deploy/raspberry-pi/README.md)) | insights | Pi | files in review |
| 7 | Per-project dashboard tabs reading the API | pipeline-monitor (Mac app) | Mac | built (pipeline-monitor 44aa7b9); live once step 6 serves |
| 8 | Local model and chat pane, charts from the same renderer (in the Mac app: ADR 009, amended) | pipeline-monitor (Mac app) | Mac | built; live once step 6 serves |
| 9 | radar-activity to dbt (landing counts, daily transform timer, contract mart, export), then its metrics here (presence share, people tracked, hours recorded; `additive` in the catalogue) | radar-activity, insights | Mac, then Pi | built; deploys with radar's deploy step 5 |
| 10 | WHOOP metrics, in a whoop-pipeline session (handoff: `docs/whoop-handoff.md`) | whoop-pipeline, insights | Mac, then Pi | handoff written |
| 11 | Cross-domain models and correlation metrics | insights | Mac, then Pi | |
| 12 | Findings: public transform, question files, LLM draft and approval, push to the website | insights, website | Pi, Mac, Cloudflare | |
| 13 | Docker Compose demo and CI badges | insights | CI | |

## Open questions

| Question | Current answer | Blocks |
|---|---|---|
| First published finding | "Does poor sleep change next-day spending?", once about 90 nights are on record | step 12 |
| TV genre vs heart rate | Start with genre vs that night's sleep and next-day HRV; live heart rate would need a new source (ADR 013) | TV findings |
| MetricFlow memory on the Pi | About 180 MB on the Mac; measure on the Pi in step 6 | step 6 |
