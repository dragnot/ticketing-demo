# Seat holds on Aerospike

Pick a seat, hold it for a short time, then buy it. Unpaid holds free themselves.

## Run it
```bash
docker compose up -d
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python api.py
```
Open http://localhost:8000. Run the tests with `.venv/bin/pytest -v`.

## Data model (namespace `test`)
| Set | Key | Bins | Why |
|---|---|---|---|
| `seats` | `show1:A:12` | `status`, `user`, `hold_id` | One record per seat, so load spreads across the cluster. A free seat has no record. Unpaid holds expire through TTL. |
| `events` | `show1` | `sold` (map), `recent` (list, last 10) | Sales per section and the latest sales, updated together in one command. |

## Files
- `models.py`: seats, holds and events, with no Aerospike code
- `repository.py`: every Aerospike command
- `service.py`: the booking rules
- `api.py`: connects the page to the service
- `index.html`: the seat map
- `policies.py`: timeouts and retries
- `test_repository.py`: the behavior, checked against a real server

## Known limits
- A sale updates two records (seat, then event). The seat is the source of truth; the event totals can be rebuilt from it. Updating both together needs Enterprise transactions.
- Community Edition could double-book during a network split. Enterprise strong consistency prevents that.

## AI tools
Built with Claude Code.
