"""Make past orders, as if exported from an old ticketing system.

The same seed always gives the same file:  python -m scripts.generate_orders
"""
import csv
from random import Random
from uuid import UUID

from booking.service import BookingService

SEED, SHOWS, FANS, FILE = 42, 5000, 20_000, "orders.csv"


def past_orders(seed: int, shows: int):
    rng = Random(seed)
    for show in range(1, shows + 1):
        demand = rng.choices([1.0, 0.7, 0.2], weights=[20, 60, 20])[0]  # hits, normal shows, flops
        for section in BookingService.PRICES:
            for first in range(1, BookingService.SEATS_PER_SECTION, 2):  # seats in pairs: 1-2, 3-4...
                if rng.random() < demand:
                    size = rng.choices([1, 2], weights=[1, 3])[0]  # most people come in pairs
                    seats = " ".join(f"{section}{first + i}" for i in range(size))
                    order_id = UUID(int=rng.getrandbits(128), version=4).hex
                    yield f"past-{show}", seats, f"fan{rng.randint(1, FANS)}", order_id


if __name__ == "__main__":
    with open(FILE, "w", newline="") as file:
        rows = list(past_orders(SEED, SHOWS))
        csv.writer(file).writerows(rows)
    print(f"{len(rows)} orders written to {FILE}")
