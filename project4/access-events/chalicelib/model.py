"""Your key design: how one event becomes DynamoDB item(s), and the keys each route queries.

The three access patterns (BRIEF.md) must each be answered by a Query or a GetItem,
never a Scan:
  P1  every access to building B on UTC day D, oldest first
  P2  the latest N accesses of user U, newest first
  P3  one event by its event_id

Design Table: One table with a key pair pk (partition) and sk (sort). 
Each event is written as three items, one per question.

Example event: mrt4k, building A01, door 23, 2026-12-01T08:15:23Z, id A01-23-20261201081523-7f3a

  P1  pk = BLD#A01#2026-12-01                 sk = 2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a   Query, oldest first
  P2  pk = USER#mrt4k                         sk = 2026-12-01T08:15:23Z#A01-23-20261201081523-7f3a   Query, ScanIndexForward=False, Limit=N
  P3  pk = EVENT#A01-23-20261201081523-7f3a   sk = EVENT                                             GetItem

The sort key is time#event_id. The #event_id makes the key unique. The same event always gets the same keys.
"""
FIELDS = ["event_id", "building_code", "building_door_id", "user_identity", "access_time", "result"]


def items_for(event):
   #There are three items (P1, P2, P3) for each event
  fields = {f: event[f] for f in FIELDS}
  day = event["access_time"][:10]
  time_sk = f"{event['access_time']}#{event['event_id']}"
  return [
      {"pk": f"BLD#{event['building_code']}#{day}", "sk": time_sk, **fields},   # P1
      {"pk": f"USER#{event['user_identity']}", "sk": time_sk, **fields},        # P2
      {"pk": f"EVENT#{event['event_id']}", "sk": "EVENT", **fields},           # P3
    ]
    #raise NotImplementedError("items_for")


def public(item):
    """The event as the API returns it: the six FIELDS only, without your key attributes."""
    return {f: item[f] for f in FIELDS if f in item}
