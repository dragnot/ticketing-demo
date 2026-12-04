# Ticketing demo

Pick 1 or 2 concert seats, hold them for 20 seconds, then buy them. Unpaid seats free themselves.

## Run it
Needs Docker and Python 3.11+.
```bash
docker compose -f databases/aerospike/docker-compose.yml up -d
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python api.py
```
Open http://localhost:8000.

## Test it
```bash
.venv/bin/pytest -v                           # booking rules, against the real database
.venv/bin/python -m scripts.generate_orders   # 5,983 past orders, the same every time
.venv/bin/python -m scripts.backfill          # load them
.venv/bin/python -m scripts.stress 200        # normal day: 200 shows
.venv/bin/python -m scripts.stress 1          # on-sale rush: one show
```

## Structure
- `booking/`: seats, holds and the booking rules, with no database code
- `databases/aerospike/`: every Aerospike command and its policies. **[Data model, policies, backfill and stress test](databases/aerospike/README.md)**
- `scripts/`: data generator, backfill and stress test
- `api.py` and `web/`: the page
- `tests/`

To add another database, copy `databases/aerospike/`, implement the two classes in `booking/repositories.py`, and change the `database` import in `api.py` and `scripts/`.

## AI tools
Built with Claude Code.
