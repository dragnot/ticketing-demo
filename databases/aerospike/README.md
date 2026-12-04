# Aerospike

## Data model
One namespace, `test`, because all the data has the same storage and replication needs.

| Set | Key | Bins | Why |
|---|---|---|---|
| `seats` | `show1:A:3` | `status`, `user`, `hold_id` | One record per seat, so buyers of different seats never wait for each other. A free seat has no record. |
| `events` | `show1:0` | `revenue` (integer), `orders` (map), `recent` (list, last 10) | Everything that changes with a sale is in one record, so one atomic command updates it all. A big show splits its orders over several records. |

What's stored after Ann buys A4 and A5 for $360:
```
seats   show1:A:4   status: "sold"   user: "Ann"   hold_id: "8c6b..."
seats   show1:A:5   status: "sold"   user: "Ann"   hold_id: "8c6b..."
events  show1:0     revenue: 360   orders: {"8c6b...": "A4 A5"}   recent: [[<time>, "8c6b..."]]
```
`hold_id` becomes the order ID, which links the seats to the sale.

### Access patterns
The model starts from how the app reads and writes. Every key can be worked out from the request, so there are **no secondary indexes**.

| The app needs to | How | Why it scales |
|---|---|---|
| **Hold or buy a seat** | Write 1 or 2 seat records by key | Each seat has its own key, so buyers of different seats never wait for each other |
| **Show the seat map** | Read the seats in one batch | 32 keys here. A stadium would read one section at a time. |
| **Count a sale** | Update 1 event record. The order ID picks which. | More records per show means fewer sales on each |
| **Show the totals** | Read the show's event records in one batch and add them up | 1 record here, 64 for a stadium |

**Not supported yet:** "show all of Ann's orders". That needs a `fans` set with one record per fan, not a scan.

### Record size
Aerospike suggests 1 to 128 KiB per record.
- **Seats are smaller, on purpose** (128 bytes). Each one needs its own expiry and its own buyers. The price is 64 bytes of index each: 64 MB per million held or sold seats, per copy.
- **Event records grow with sales.** A 50,000-seat show has about 29,000 orders, or about 1.3 MB: over the 1 MiB default limit, and every sale would rewrite it. With `RECORDS_PER_SHOW = 64` each record is about 20 KB.

**Tested:** 32 workers counting 29,000 sales for one show, as fast as they could.

| Event records | Result |
|---|---|
| 64 | All 29,000 counted |
| 1 | Thousands failed: timeouts, `KEY_BUSY`, and the record reached 1 MiB |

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

**Tested:** with Aerospike frozen, a hold got "try again" after 1.5 seconds (1s for the write, 0.5s to read the seats back). It worked again as soon as Aerospike was back.

## Backfill
**Plan:** export the old orders, load them while the app is live, run it again to catch anything missed, then compare totals.
- **Live seats win:** it only inserts, so it never overwrites a seat. Clashing orders are skipped and counted.
- **Safe to run again:** order IDs come from the export, so an order is never counted twice.
- **Throttled:** 8 workers. Use fewer to protect live buyers.

**Result:** 52,043 orders (90,969 seats) in about 8 seconds. I also killed it partway and ran it again: every show's revenue was correct.

**Limit:** running it again after a refund would bring the refunded order back.

## Stress test
**Method:** send buyers at a fixed rate. Each one holds a seat and buys it, timed from when that buyer was due, so waiting in line counts. Then compare sales, sold seats and revenue.

| Metric | Target |
|---|---|
| Rate | 500 buyers per second |
| p99 time to hold and buy | Under 50ms |
| Errors | 0 |
| Seats sold twice | 0 |

**Result** (one node in Docker on a laptop, 10 seconds per run, middle value of 5 runs):

| Run | p50 | p99 | p99.9 | p99 target met |
|---|---|---|---|---|
| Normal day, 200 shows | 4.1ms | 14.7ms | 52.2ms | 5 of 5 |
| On-sale rush, 1 show | 3.7ms | 10.4ms | 32.8ms | 5 of 5 |
| 200 shows, during a backfill | 2.3ms | 11.5ms | 46.3ms | 4 of 5 (one run hit 86.8ms) |

Every run kept up with 500 buyers per second, with no errors and no seat sold twice. Buyers who were told "taken" are included in the times. The times also include Python, so they are not Aerospike's limit.

**With more time:** a three-node cluster, `asbench` from a separate machine, and higher rates until it breaks.

## Known limits
- **Two updates per sale:** the seats, then the event. If the second fails, the buyer can safely press buy again. Enterprise transactions would join them.
- **One setting for every show:** `RECORDS_PER_SHOW` applies to all shows, and changing it means reloading the data. A real system would store it per show.
- **Partly created show:** with many event records, if creating a show fails halfway, the app still treats it as ready and some sales aren't counted. Reset the show to fix it. This can't happen with one record.
- **Network split:** Community Edition could double-book. Enterprise strong consistency prevents that.
