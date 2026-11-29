# CLAUDE.md

DS 3022 (Fall 2026) Data Project 4: an event-driven ingestion pipeline for door badge readers, run locally against the moto emulator. **Individual graded project, due Thu 03 Dec 2026, 23:59.** Read [BRIEF.md](BRIEF.md) for the full spec, [CHECKPOINTS.md](CHECKPOINTS.md) for the order of work, [RUBRIC.md](RUBRIC.md) for grading, [CHAOS_CARDS.md](CHAOS_CARDS.md) for the chaos round.

## How to help on this project

- This is graded individual work, and the student must defend every design choice **in writing** (no interview). Act as a tutor: explain the concept behind each step (S3 triggers, Lambda retries/DLQ, DynamoDB partition/sort keys, Query vs Scan, idempotency, UTC normalisation) so the student can explain it themselves.
- Explain any kit code before changing code that depends on it.
- Do **not** write the README's prose answers (Design decisions, Chaos round explanations, Reflection). Help the student reason them out; they write the text in their own words.
- AI help must be declared in the README **Acknowledgements** section (what for, how it was checked). Remind the student of this when you help.
- Keep to intro-level Python/boto3/Chalice/pytest, as in Sessions 20–22 (`s1_dynamodb/`, `s2_kinesis/`, `s3_lambda/` in the parent repo). No extra libraries: nothing new should be installed.

## Layout

- `template.yaml`: CloudFormation for the bucket, `access` table and `file_log` table. The student replaces the `access` key schema with their own design (checkpoint A).
- `access-events/`: the Chalice app the student edits.
  - `app.py`: `on_file()` S3 handler and the five API routes.
  - `chalicelib/validate.py`: rules R1–R6.
  - `chalicelib/model.py`: key design docstring and `items_for()`.
  - `tests/test_app.py`: at least 8 tests (one per rule, one for idempotency).
  - `.chalice/config.json`, `.chalice/policy-dev.json`: least privilege, only the actions the code calls.
- `kit/`: provided tools. **Do not edit.**
- `out/`: local copies of uploaded files (gitignored).
- `docs/`: two screenshots (Lambda terminal during C4, `check_project.py` output).

## Running (four terminals, `ds3022-events` venv active in each)

| Terminal | Command | Where |
|---|---|---|
| Emulator | `moto_server -p 9324` | anywhere |
| Lambda | `python kit/local_lambda.py` | `project4/` |
| API | `chalice local --stage local --port 8000` | `project4/access-events/` |
| Work | everything else | `project4/` |

- Create stack: `python kit/stack.py create` (after a key change: `python kit/stack.py recreate`)
- Upload files: `python kit/doors.py normal` (also `bad`, `broken`, `again <key>`, `--files N`)
- Dead-letter queue: `python kit/redrive.py` (list), `python kit/redrive.py --go` (redrive)
- Check: `python kit/check_project.py` (must print `READY` to submit)
- Tests: `cd access-events && pytest -q`

## Hard requirements (from BRIEF.md)

- Events reach DynamoDB **only** through `on_file()` triggered by `s3:ObjectCreated` on `.json` (otherwise capped at 60/100).
- P1 (building + day, oldest first), P2 (user, newest first), P3 (one event) each use Query or GetItem, **never Scan** (`/files` may Scan).
- Store and return `access_time` in UTC as `YYYY-MM-DDTHH:MM:SSZ`; "day" and "after hours" (22:00–06:00) are UTC.
- Idempotent: re-uploaded files, reader retries in a new file, and duplicates inside one file create no duplicates.
- Bad data: record the reason (starting with the rule number) in `file_log` and return. Infrastructure errors: raise, so they are retried and land in the DLQ. No blanket `except`.
- Response events contain exactly the six fields: `event_id`, `building_code`, `building_door_id`, `user_identity`, `access_time`, `result`.
- Log progress in [PROGRESS.md](PROGRESS.md) (done / next / blocked) at the end of each session.
