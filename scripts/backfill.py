"""Load orders.csv into the database. Safe to stop and run again:  python -m scripts.backfill"""
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from time import perf_counter

from booking.service import BookingService
from databases import aerospike as database
from scripts.generate_orders import FILE

WORKERS = 8  # the throttle: fewer workers leave more room for live buyers


def load_show(seats, events, show: str, orders: list) -> Counter:
    """One worker per show, so workers never compete for the same event record."""
    results = Counter()
    try:
        booking = BookingService(seats, events, show)
        for _, labels, user, order_id in orders:
            imported = booking.import_order(labels.split(), user, order_id)
            results["loaded" if imported else "skipped (seat already taken)"] += 1
    except database.Error:
        results["shows stopped by an error (run again)"] += 1
    return results


if __name__ == "__main__":
    with open(FILE, newline="") as file:
        shows = [(show, list(orders)) for show, orders in groupby(csv.reader(file), key=lambda row: row[0])]
    started = perf_counter()
    with database.connect() as (seats, events), ThreadPoolExecutor(WORKERS) as pool:
        results = sum(pool.map(lambda show: load_show(seats, events, *show), shows), Counter())
    print(dict(results), f"in {perf_counter() - started:.1f}s")
