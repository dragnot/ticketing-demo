"""Many buyers at a fixed rate, then check that nothing was sold twice.

python -m scripts.stress 200   normal day: buyers spread over 200 shows
python -m scripts.stress 1     on-sale rush: everyone wants the same 32 seats
"""
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from random import Random
from time import perf_counter, sleep

from booking.models import HoldLost, SeatStatus, SeatTaken
from booking.service import BookingService
from databases import aerospike as database

RATE, SECONDS, WORKERS = 500, 10, 64  # buyers per second, length, buyers at once


def buyer(shows: list[BookingService], n: int, start: float):
    """Hold a random seat, then buy it. Timed from when the buyer was due, so queueing counts."""
    rng = Random(n)
    booking, seat = rng.choice(shows), f"{rng.choice('ABCD')}{rng.randint(1, 8)}"
    due = start + n / RATE
    sleep(max(0, due - perf_counter()))
    try:
        hold = booking.hold([seat], f"buyer{n}")
        booking.buy([seat], hold.user, hold.hold_id)
        result = "sold"
    except (SeatTaken, HoldLost):
        result = "taken"
    except database.Error as error:
        result = type(error).__name__
    return result, (perf_counter() - due) * 1000


def check(shows: list[BookingService], sales: int) -> str:
    """Every sale has its own seat, and the revenue matches the sold seats."""
    sold = [[s for s in show.seat_map() if s.status == SeatStatus.SOLD] for show in shows]
    revenue_ok = all(show.stats().revenue == sum(show.PRICES[s.id.section] for s in seats)
                     for show, seats in zip(shows, sold))
    return f"sales {sales}, sold seats {sum(map(len, sold))}, revenue matches: {revenue_ok}"


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    with database.connect() as (seats, events):
        shows = [BookingService(seats, events, f"stress-{n}") for n in range(count)]
        for show in shows:
            show.reset()
        start = perf_counter()
        with ThreadPoolExecutor(WORKERS) as pool:
            results = list(pool.map(lambda n: buyer(shows, n, start), range(RATE * SECONDS)))
        took = perf_counter() - start
        outcomes, times = Counter(r for r, _ in results), sorted(ms for _, ms in results)
        print(f"{len(results) / took:.0f} buyers/s (target {RATE})", dict(outcomes))
        print("  ".join(f"p{p}: {times[int(len(times) * p / 100)]:.1f}ms" for p in (50, 99, 99.9)))
        print(check(shows, outcomes["sold"]))
        for show in shows:
            show.reset()
