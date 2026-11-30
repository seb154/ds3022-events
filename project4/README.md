# TODO: your project title

**Author:** TODO
**DS 3022 Data Project 4, Fall 2026**

> There is no interview for this project: this README is where you explain and defend your pipeline. Fill in the title, your name and every italic placeholder, then delete this note. Keep the headings: `kit/check_project.py` looks for them.

## How to run

_(replace: the exact commands, in order, from a fresh clone of your repository. A classmate will follow them on Thu 03 Dec without asking you. Include the virtual environment, the four terminals (emulator, `kit/stack.py create`, `kit/local_lambda.py`, `chalice local`), uploading files with `kit/doors.py`, the check and the tests:)_

```bash
cd project4
python kit/check_project.py
```

## Architecture

_(replace: a diagram (an image in docs/ or a text diagram) of reader files → bucket → trigger → `on_file` → your table(s) → routes, plus the error path (retries, dead-letter queue, redrive). Use your own names.)_

## Data model

| Pattern | Table | Partition key | Sort key | Operation |
|---|---|---|---|---|
| P1 building + day | access | `BLD#A01#2026-12-01` | `2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a` | Query, oldest first |
| P2 user, newest first | access | `USER#mrt4k` | `2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a` | Query, `ScanIndexForward=False`, `Limit=N` |
| P3 one event | access | `EVENT#A01-23-20261201081523-7f3a` | `EVENT` | GetItem |

Each event is stored as three items, one per access pattern. This is the P1 item:

```json
{"pk": "BLD#A01#2026-12-01", "sk": "2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a",
 "event_id": "A01-23-20261201081523-7f3a", "building_code": "A01", "building_door_id": "23",
 "user_identity": "mrt4k", "access_time": "2026-12-01T08:15:23Z", "result": "granted"}
```

```
Design Table: One table with a key pair pk (partition) and sk (sort). 
Each event is written as three items, one per question.

Example event: mrt4k, building A01, door 23, 2026-12-01T08:15:23Z, id A01-23-20261201081523-7f3a

  P1  pk = BLD#A01#2026-12-01                 sk = 2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a   Query, oldest first
  P2  pk = USER#mrt4k                         sk = 2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a   Query, ScanIndexForward=False, Limit=N
  P3  pk = EVENT#A01-23-20261201081523-7f3a   sk = EVENT                                             GetItem

The sort key is time#event_id. The #event_id makes the key unique. The same event always gets the same keys.
```

## Design decisions

Answer each in 2-4 sentences, in your own words, with your own numbers.

1. **Keys.** _(replace: why these keys answer P1, P2 and P3 without a Scan. What does a write cost (how many items per event), and why is that worth it? Why was the starting key (event_key + access_time) not enough?)_
2. **Hot partitions.** _(replace: which partition gets the most writes at 08:30 on a Monday? What would you change if the university had 100 times more readers?)_
3. **Idempotency.** _(replace: what makes two events "the same"? What happens, item by item, on a re-uploaded file, a reader retry and an event repeated inside one file?)_
4. **Data errors vs infrastructure errors.** _(replace: which problems you record and return, which you let raise, and why. Give one example of each from your chaos round.)_
5. **Time.** _(replace: why you store UTC, what happens to an event at 00:30+01:00, and how late events (card C6) end up on the right day.)_
6. **Cost and limits.** _(replace: at 1 million events a day in files of 50 events, about how many Lambda invocations a month, and what they cost (use the AWS pricing page; cite it). How many DynamoDB writes does your design make, and what do they cost on demand? When would you stop using Lambda for this?)_

## Chaos round

| Card | Prediction | What I did | Numbers before → after | Explanation |
|---|---|---|---|---|
| C1 Same file twice | Gives the same result| `doors.py normal --files 1`, then doors.py again uploads/J10-10/20261130T153511-b3c2.json| bld J10, 2026-11-30: count 12-->12, /files row 11 -->11, 2 REPORT lines| Both the count and /files stayed the same as the same events give the same keys (the keys are built in items_for in model.py from event_id and access_time), so it overwrites everything and no duplicates appear. |
| C4 Broken config, DLQ, `redrive` | 3 attempts before the event is in DLQ | Set ACCESS_TABLE to acess in config.json, restarted `local_lambda.py`,`doors.py normal --files 2`, `redrive.py`, fix back to access, restarted, `redrive.py --go` | 2 files: 3 ERROR lines each, GAVE UP --> access-file-dlq; after --go: 2 REPORT ok; DLQ 2 --> 0 | A wrong table name is an infrastructure error, which is why on_file raised. This causes 3 retires and then the DLQ. After fixing,`redrive.py --go` re-sent both files and nothing was lost.  |
| C3 Bad rows, not JSON | Broken file rejected, no retries. | `doors.py bad` (`s3://ds3022-access-events/uploads/B02-30/20261130T165142-59ab.json`), then `doors.py broken` (`s3://ds3022-access-events/uploads/F06-40/20261130T165201-6544.json `) | rows 13 --> 15; bad file: `partial`, valid 10, rejected 6; broken file: `rejected`, attempt 1 only (no retries)| bad data can't be fixed by retrying, so `on_file` in `app.py` records it in `file_log`, the 10 good events in the bad file were still stored. |
 
![Lambda terminal during card C4](docs/c4_lambda.png)

## API

_(replace: one example call and a shortened response for each of the five routes, taken from your own running API.)_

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

_(replace: about 150 words, first person. What did you learn about event-driven and serverless systems that you did not know before Thu 19 Nov? Compare this pipeline with Project 2 or Project 3: when would you choose each style?)_

## Acknowledgements

_(replace: everyone who helped you and how (classmates, instructor, online sources), code you reused (for example from s3_lambda/ in this repository), and any AI assistance: what for, and how you checked the result. Write "None" if there is nothing to declare.)_

- reused from s3_lambda/sensor-files/app.py
