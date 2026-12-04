"""Make past orders, as if exported from an old ticketing system.

The same seed always gives the same file:  python -m scripts.generate_orders
"""
import csv
from random import Random
from uuid import UUID

from booking.service import BookingService

SEED, SHOWS, FILE = 42, 500, "orders.csv"
FANS = ["ann", "bob", "cat", "dan", "eve", "fay"]


def past_orders(seed: int, shows: int):
    rng = Random(seed)
    for show in range(1, shows + 1):
        for section in BookingService.PRICES:
            for first in range(1, BookingService.SEATS_PER_SECTION, 2):  # seats in pairs: 1-2, 3-4...
                size = rng.choice([0, 1, 2, 2])  # some pairs stay unsold
                if size:
                    seats = " ".join(f"{section}{first + i}" for i in range(size))
                    order_id = UUID(int=rng.getrandbits(128), version=4).hex
                    yield f"past-{show}", seats, rng.choice(FANS), order_id


if __name__ == "__main__":
    with open(FILE, "w", newline="") as file:
        rows = list(past_orders(SEED, SHOWS))
        csv.writer(file).writerows(rows)
    print(f"{len(rows)} orders written to {FILE}")
