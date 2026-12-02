# Event-Driven Computing

**Author:** Seble Bedassa
**DS 3022 Data Project 4, Fall 2026**

## How to run

**1. Clone and set up**

```bash
git clone https://github.com/seb154/ds3022-events.git
cd ds3022-events
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
**2. Set up four terminals** For each: `cd ds3022-events` then `source .venv/bin/activate`.

| Terminal | Command | Folder |
|---|---|---|
| 1 · Emulator | `moto_server -p 9324` | `ds3022-events` |
| 2 · Work | `python kit/stack.py create` | `project4` |
| 3 · Lambda | `python kit/local_lambda.py` | `project4` | 
| 4 · API | `chalice local --stage local --port 8000` | `project4/access-events` |

**3. Upload badge-reader files** In work terminal withing `project4` .

```bash
python kit/doors.py normal
```
Then open http://127.0.0.1:8000/files

**4. Run the check** In work terminal withing `project4` .

```bash
python kit/check_project.py
```
**5. Run the tests**

```bash
cd access-events
pytest -q
```

## Architecture

![Architecture Diagram](docs/architecture.png)

## Data model

| Pattern | Table | Partition key | Sort key | Operation |
|---|---|---|---|---|
| P1 building + day | access | `BLDG#A01#2026-12-01` | `2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a` | Query, oldest first |
| P2 user, newest first | access | `USER#mrt4k` | `2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a` | Query, `ScanIndexForward=False`, `Limit=N` |
| P3 one event | access | `EVENT#A01-23-20261201081523-7f3a` | `EVENT` | GetItem |

Each event is stored as three items, one per access pattern. This is the P1 item:

```json
{"PK": "BLDG#A01#2026-12-01", "SK": "2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a",
 "event_id": "A01-23-20261201081523-7f3a", "building_code": "A01", "building_door_id": "23",
 "user_identity": "mrt4k", "access_time": "2026-12-01T08:15:23Z", "result": "granted"}
```

```
Design Table: One table with a key pair PK (partition) and SK (sort). 
Each event is written as three items, one per question.

Example event: mrt4k, building A01, door 23, 2026-12-01T08:15:23Z, id A01-23-20261201081523-7f3a

  P1  PK = BLDG#A01#2026-12-01                 SK = 2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a   Query, oldest first
  P2  PK = USER#mrt4k                         SK = 2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a   Query, ScanIndexForward=False, Limit=N
  P3  PK = EVENT#A01-23-20261201081523-7f3a   SK = EVENT                                             GetItem

The sort key is time#event_id. The #event_id makes the key unique. The same event always gets the same keys.
```

## Design decisions

**1. Keys.** P1 is a query on BLDG#code#date, P2 is a query on USER#id (newest first), and P3 is a GetItem on EVENT#id and none of them need a Scan. Each event costs 3 writes (150 per 50-event file) and fast reads are worth the extra writes. The starting key (event_key + access_time) could only find one even, so building and user lookups would need a Scan. My S1 design was the same to the given design except for the names as I used lowercase pk/sk and BLD# instead of PK/SK and BLDG#, respectively.
     
**3. Idempotency.** Two events are "the same" when they have the same event_id and access_time. On a re-uploaded file, every event gets the same 3 keys, put_item overwrites them and nothing is duplicated. On a reader retry, the same thing happens, an overwrite. When an event is repeated inside one file, only one copy is kept before writing.    

**4. Data errors vs infrastructure errors.** For data error, it was logged in file_log and the function returns with no retry. Card 3 in chaos round gave partial 10/6, and broken JSON got 1 attempt. For infrastructure error, it was raised, retried 3 times, then sent to the DLQ. Card 4 in chaos round sent 2 files there and redrive took it from 2-to-0. In general, retrying can't fix bad data, but it can fix a broken config.

**5. Time.** UTC is stored so that times sort and compare correctly. 00:30+01:00 becomes 23:30Z on the previos day. Late events go on the day from their own access_time and not the upload day so they end up on the right day.

## Chaos round

| Card | Prediction | What I did | Numbers before → after | Explanation |
|---|---|---|---|---|
| C1 Same file twice | Gives the same result| `doors.py normal --files 1`, then doors.py again uploads/J10-10/20261130T153511-b3c2.json| bld J10, 2026-11-30: count 12-->12, /files row 11 -->11, 2 REPORT lines| Both the count and /files stayed the same as the same events give the same keys (the keys are built in items_for in model.py line 24 (sk = f"{event['access_time']}#{event['event_id']}") from event_id and access_time), so it overwrites everything and no duplicates appear. |
| C4 Broken config, DLQ, `redrive` | 3 attempts before the event is in DLQ | Set ACCESS_TABLE to acess in config.json, restarted `local_lambda.py`,`doors.py normal --files 2`, `redrive.py`, fix back to access, restarted, `redrive.py --go` | 2 files: 3 ERROR lines each, GAVE UP --> access-file-dlq; after --go: 2 REPORT ok; DLQ 2 --> 0 | A wrong table name is an infrastructure error, which is why on_file raised. This causes 3 retires and then the DLQ. After fixing,`redrive.py --go` re-sent both files and nothing was lost.  |
| C3 Bad rows, not JSON | Broken file rejected, no retries. | `doors.py bad` (`s3://ds3022-access-events/uploads/B02-30/20261130T165142-59ab.json`), then `doors.py broken` (`s3://ds3022-access-events/uploads/F06-40/20261130T165201-6544.json `) | rows 13 --> 15; bad file: `partial`, valid 10, rejected 6; broken file: `rejected`, attempt 1 only (no retries)| bad data can't be fixed by retrying, so `on_file` in `app.py` records it in `file_log`, the 10 good events in the bad file were still stored. |
 
![Lambda terminal during card C4](docs/c4_lambda.png)

## API

**P1:** `http://127.0.0.1:8000/buildings/C03/access?date=2026-11-30`

```json
{"building_code":"C03","date":"2026-11-30","count":24,"events":[{"event_id":"C03-45-20261130142659-6700","building_code":"C03","building_door_id":"45","user_identity":"kul7d","access_time":"2026-11-30T14:26:59Z","result":"granted"},
...]}
```

**After Hours:** `http://127.0.0.1:8000/buildings/J10/after-hours?date=2026-11-02`

```json
{"building_code":"J10","date":"2026-11-02","count":2,"events":[{"event_id":"J10-11-20261102013000-c000","building_code":"J10","building_door_id":"11","user_identity":"chk1a","access_time":"2026-11-02T01:30:00Z","result":"granted"},
...]}
```

**P2:** `http://127.0.0.1:8000/users/feo2e/access?limit=3`

```json
{"user_identity":"feo2e","count":1,"events":[{"event_id":"A01-24-20261130150953-8b5c","building_code":"A01","building_door_id":"24","user_identity":"feo2e","access_time":"2026-11-30T15:09:53Z","result":"granted"}]}
```
**P3:** `http://127.0.0.1:8000/events/A01-24-20261130150953-8b5c`

```json
{"event_id":"A01-24-20261130150953-8b5c","building_code":"A01","building_door_id":"24","user_identity":"feo2e","access_time":"2026-11-30T15:09:53Z","result":"granted"}
```
**Files:** `http://127.0.0.1:8000/files`

```json
[{"file_key":"uploads/F06-40/20261130T165201-6544.json","processed_at":"2026-11-30T16:52:01+00:00","status":"rejected","valid":0,"rejected":1,"reasons":["not JSON: Expecting ':' delimiter: line 23 column 22 (char 606)"]},
...]
```

## Tests

How to run: cd access-events, pytest -q. There are 14 tests.

What the tests cover:
one per rule R1–R6, with R5 tested twice (a future time, and a missing time zone)
idempotency
every route
broken JSON

The experiment:
Commented out the 3 R3 lines in validate.py.
test_rules[change2-R3] failed with AttributeError: 'NoneType' object has no attribute 'startswith', because the door "7" was accepted.
Restored the lines: 14 passed again.

![check_project.py output](docs/check.png)

## Reflection
There are a couple things I learned about event-driven and serverless systems. One thing I learned is that nothing runs on a schedule as a file landing in S3 triggers on_file automatically. Another thing is that you design the keys around the question and not around the data (DynamoDB). In the Bluesky project (Project 3 - streaming), it was a live stream with my own program running the whole time. In this project, Lambda runs only when a file lands. For the Bluesky project, we have a constant, high-volume stream of information (one post at a time) so it fits a streaming program, while this project is serverless as data arrives in chunks at irregular times. For the chaos card, card 1, the same file twice stayed at 12 -> 12, so retries are safe because teh writes are idempotent. 

## Acknowledgements

The code pack from 30 Nov was used (app.py, model.py, validate.py, and tests). Reused code from s3_lambda/sensor-files/app.py. For AI help, used for explaining concepts.
