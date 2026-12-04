# Aerospike

## Data model
One namespace, `test`, because all the data has the same storage and replication needs.

| Set | Key | Bins | Why |
|---|---|---|---|
| `seats` | `show1:A:3` | `status`, `user`, `hold_id` | One record per seat, so buyers of different seats never wait for each other. A free seat has no record. |
| `events` | `show1` | `revenue` (integer), `orders` (map), `recent` (list, last 10) | Everything that changes with a sale is in one record, so one atomic command updates it all. |

**No secondary indexes:** the app always knows the keys. The seat map is one batch read of 32 keys.

## How a booking works
| Step | Command | What protects it |
|---|---|---|
| Hold | `insert` with a TTL | Fails if the seat exists, so one buyer wins. Unpaid seats expire. |
| Buy | `update` where `hold_id` matches, then remove the TTL | Only the holder can buy, and only in time. |
| Count the sale | `update` the event if the order isn't in the map | Repeating it doesn't count twice. |
| Refund | The reverse: event first, then seats | Repeating it doesn't refund twice. |

## Policies
| Setting | SDK default | Here | Why |
|---|---|---|---|
| Read total timeout | 1s | 500ms | The seat map should load fast or fail fast. |
| Read socket timeout | 30s | 150ms | Leaves time to retry if a node is stuck. |
| Read retries | 2 | 2 | Reads are safe to repeat. |
| Write total timeout | 1s | 1s | |
| Write retries | 0 | 0 | A repeated insert would tell the winner that the seat is taken. |

| Error | What we do |
|---|---|
| Timeout on a hold | The write may have worked, so read the seats back and compare `hold_id`. |
| `KEY_BUSY` on a hold | Too many buyers on one seat: answer "taken". |
| Any other database error | Answer "try again". Buy and refund are safe to repeat. |

## Backfill
**Plan:** export the old orders, load them while the app is live, run it again to catch anything missed, then compare totals.
- **Live seats win:** it only inserts, so it never overwrites a seat. Clashing orders are skipped and counted.
- **Safe to run again:** order IDs come from the export, so an order is never counted twice.
- **Throttled:** 8 workers. Use fewer to protect live buyers.

**Result:** 5,983 orders in about 1 second. I also killed it partway and ran it again: every show's revenue was correct.

**Limit:** running it again after a refund would bring the refunded order back.

## Stress test
**Plan:** send buyers at a fixed rate, timed from when each was due, so waiting in line counts. Then check for double sales.

**Result** (one node in Docker on a laptop, 500 buyers per second for 10 seconds):

| Run | Sold | Taken | Errors | p50 | p99 | p99.9 |
|---|---|---|---|---|---|---|
| 200 shows | 3,513 | 1,487 | 0 | 4.1ms | 24.9ms | 92.5ms |
| 1 show | 32 | 4,968 | 0 | 3.7ms | 6.9ms | 41.6ms |
| 200 shows, during a backfill | 3,513 | 1,487 | 0 | 4.0ms | 101.9ms | 150.2ms |

No seat was sold twice, and revenue matched the sold seats every time. The times include Python, so they are not Aerospike's limit.

**With more time:** a three-node cluster, `asbench` from a separate machine, and higher rates until it breaks.

## Known limits
- **Two updates per sale:** the seats, then the event. If the second fails, the buyer can safely press buy again. Enterprise transactions would join them.
- **One event record per show:** a very busy show could hit `KEY_BUSY` there, and the `orders` map grows with sales. Split it by section.
- **Network split:** Community Edition could double-book. Enterprise strong consistency prevents that.
