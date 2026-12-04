# Ticketing demo

Two fans want the same concert seats. Only one can get them, nobody is charged twice, and seats that aren't paid for within 20 seconds free themselves. Aerospike does the checking, so the app needs no locks and no cleanup job.

![Ann and Bob's seat maps, with the Aerospike commands and event record below](docs/screenshot.png)

## What the exercise asked for

| Asked for | What we built | See it |
|---|---|---|
| **Data model**, with reasons | Two sets: one record per seat, and one or more per show. Built around four access patterns, with no secondary indexes. | [Data model](databases/aerospike/README.md#data-model) |
| **SDK code**, with policies explained | Aerospike Developer SDK for Python: batch reads and writes, TTLs, filters, maps and lists | [`repository.py`](databases/aerospike/repository.py), [policies](databases/aerospike/README.md#policies) |
| **Main flow**, with errors, timeouts and retries | Hold, buy, cancel and refund. Each is safe when a reply is lost. | [How a booking works](databases/aerospike/README.md#how-a-booking-works), [tests](tests/test_aerospike.py) |
| **Synthetic data**, repeatable | 52,043 past orders over 5,000 shows: hits, normal shows and flops. Same seed, same file. | `python -m scripts.generate_orders` |
| **Backfill** plan and working path | Loads them in about 8 seconds, and can be stopped and run again | `python -m scripts.backfill`, [plan](databases/aerospike/README.md#backfill) |
| **Stress test** plan and small run | 500 buyers per second, then a check for double sales: none | `python -m scripts.stress`, [plan and results](databases/aerospike/README.md#stress-test) |
| **README** | Start, generate, run and test | Below |

## 1. Start Aerospike
Needs Docker and Python 3.11 or newer.
```bash
docker compose -f databases/aerospike/docker-compose.yml up -d
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Generate data and load it
```bash
python -m scripts.generate_orders
python -m scripts.backfill
```

## 3. Run the application
```bash
python api.py
```
Open http://localhost:8000 and try this:

| Do this | What it shows |
|---|---|
| Ann holds two seats, then Bob tries one of them | Bob is told it's taken. The insert only works on a free seat. |
| Ann waits 20 seconds | The seats free themselves. The record's TTL ran out. |
| Ann holds again and buys | Revenue, orders and recent sales change together, in one command. |
| Ann cancels her order | Revenue goes back down and the seats are free again. |

## 4. Run the tests
```bash
pytest -v                       # 10 tests against the real database
python -m scripts.stress 200    # normal day: buyers spread over 200 shows
python -m scripts.stress 1      # on-sale rush: everyone wants the same 32 seats
```

## How it fits together
```mermaid
flowchart LR
    page["Page<br>web/"] --> api["API<br>api.py"] --> rules["Booking rules<br>booking/"] --> data["Data layer<br>databases/aerospike/"] --> db[("Aerospike")]
```
The booking rules contain no database code. To try another database, implement the two classes in [`booking/repositories.py`](booking/repositories.py) in a new folder under `databases/`, then change the `database` import in `api.py` and `scripts/`.

## AI tools
Built with Claude Code.
