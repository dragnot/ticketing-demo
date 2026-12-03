# Aerospike

## Data model (namespace `test`)
| Set | Key | Bins | Why |
|---|---|---|---|
| `seats` | `show1:A:12` | `status`, `user`, `hold_id` | One record per seat, so load spreads across the cluster. A free seat has no record. Unpaid holds expire through TTL. |
| `events` | `show1` | `sold` (map), `recent` (list, last 10) | Sales per section and the latest sales, updated together in one command. |

## Known limits
- A sale updates two records (seat, then event). The seat is the source of truth; the event totals can be rebuilt from it. Updating both together needs Enterprise transactions.
- Community Edition could double-book during a network split. Enterprise strong consistency prevents that.
