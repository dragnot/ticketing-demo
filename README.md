# Ticketing demo

Pick a concert seat, hold it for a short time, then buy it. Unpaid holds free themselves.

## Run it
```bash
docker compose -f databases/aerospike/docker-compose.yml up -d
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python api.py
```
Open http://localhost:8000. Run the tests with `.venv/bin/pytest -v`.

## Structure
- `booking/`: seats, holds and the booking rules, with no database code
- `databases/aerospike/`: every Aerospike command, its policies and [data model](databases/aerospike/README.md)
- `api.py`: connects the page to the booking rules and picks the database
- `web/`: the page
- `tests/`: checked against a real database

## Add another database
1. Copy `databases/aerospike/` to a new folder and implement the two classes in `booking/repositories.py`.
2. Change the `database` import in `api.py`.

## AI tools
Built with Claude Code.
