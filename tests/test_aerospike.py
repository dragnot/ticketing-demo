"""Runs against the real database: start Aerospike (see README), then pytest -v"""
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from aerospike_sdk.exceptions import TimeoutError
from aerospike_sdk.sync import ClusterDefinition

from booking.models import HoldLost, SeatId, SeatStatus, SeatTaken
from databases.aerospike.policies import BOOKING
from databases.aerospike.repository import AerospikeEventRepository, AerospikeSeatRepository


@pytest.fixture(scope="module")
def session():
    with ClusterDefinition("127.0.0.1", 3100).connect() as cluster:
        yield cluster.create_session(BOOKING)


@pytest.fixture
def seats(session):
    return AerospikeSeatRepository(session)


@pytest.fixture
def seat_id():
    return SeatId(f"test-{uuid4().hex[:8]}", "A", 12)  # a new show for every test


def test_only_one_of_50_buyers_gets_the_seat(seats, seat_id):
    def try_hold(n):
        try:
            return seats.hold(seat_id, f"buyer{n}", 30)
        except SeatTaken:
            return None

    with ThreadPoolExecutor(50) as pool:
        results = list(pool.map(try_hold, range(50)))
    assert len([hold for hold in results if hold]) == 1


def test_an_unpaid_hold_frees_the_seat(seats, seat_id):
    ann = seats.hold(seat_id, "ann", 1)
    time.sleep(2.5)
    assert seats.get(seat_id).status == SeatStatus.FREE
    seats.hold(seat_id, "bob", 30)
    with pytest.raises(HoldLost):
        seats.buy(ann)


def test_a_sold_seat_never_expires_and_cannot_be_cancelled(seats, seat_id):
    hold = seats.hold(seat_id, "ann", 1)
    seats.buy(hold)
    time.sleep(2.5)
    with pytest.raises(HoldLost):
        seats.cancel(hold)
    assert seats.get(seat_id).status == SeatStatus.SOLD


def test_cancel_frees_the_seat(seats, seat_id):
    seats.cancel(seats.hold(seat_id, "ann", 30))
    assert seats.get(seat_id).status == SeatStatus.FREE


def test_seat_map_shows_free_and_held_seats(seats, seat_id):
    free = SeatId(seat_id.show, "A", 13)
    seats.hold(seat_id, "ann", 30)
    assert [s.status for s in seats.get_many([free, seat_id])] == [SeatStatus.FREE, SeatStatus.HELD]


def test_ann_keeps_her_seat_when_the_reply_is_lost(seats, seat_id, session, monkeypatch):
    """The write reaches Aerospike, but the client only sees a timeout."""
    real_insert = session.insert

    class LostReply:
        def __init__(self, builder):
            self.builder = builder

        def put(self, bins):
            self.builder = self.builder.put(bins)
            return self

        def expire_record_after_seconds(self, seconds):
            self.builder = self.builder.expire_record_after_seconds(seconds)
            return self

        def execute(self):
            self.builder.execute()
            raise TimeoutError("reply lost", in_doubt=True)

    monkeypatch.setattr(type(session), "insert", lambda self, key: LostReply(real_insert(key)))
    hold = seats.hold(seat_id, "ann", 30)
    assert seats.get(seat_id).hold_id == hold.hold_id


def test_sales_update_the_map_and_keep_the_last_10(session, seat_id):
    events = AerospikeEventRepository(session)
    events.create(seat_id.show, ["A", "B"])
    for number in range(1, 13):
        events.record_sale(SeatId(seat_id.show, "A", number))
    stats = events.stats(seat_id.show)
    assert stats.sold == {"A": 12, "B": 0}
    assert stats.recent == [f"A{n}" for n in range(3, 13)]
