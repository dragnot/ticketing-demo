"""Runs against the real database: start Aerospike (see README), then pytest -v"""
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from aerospike_sdk.exceptions import TimeoutError
from aerospike_sdk.sync import ClusterDefinition

from booking.models import HoldLost, SeatStatus, SeatTaken
from booking.service import BookingService
from databases.aerospike.policies import BOOKING
from databases.aerospike.repository import AerospikeEventRepository, AerospikeSeatRepository


@pytest.fixture(scope="module")
def session():
    with ClusterDefinition("127.0.0.1", 3100).connect() as cluster:
        yield cluster.create_session(BOOKING)


@pytest.fixture
def booking(session):
    """A new show for every test, removed afterwards."""
    show = f"test-{uuid4().hex[:8]}"
    service = BookingService(AerospikeSeatRepository(session), AerospikeEventRepository(session), show)
    yield service
    service.reset()
    session.delete(service._events._keys(service.show)).execute()


def status(booking, label):
    return next(seat.status for seat in booking.seat_map() if seat.id.label == label)


def test_only_one_of_50_buyers_gets_the_seat(booking):
    def try_hold(n):
        try:
            return booking.hold(["A3"], f"buyer{n}")
        except SeatTaken:
            return None

    with ThreadPoolExecutor(50) as pool:
        results = list(pool.map(try_hold, range(50)))
    assert len([hold for hold in results if hold]) == 1


def test_two_seats_are_all_or_nothing(booking):
    booking.hold(["A4"], "bob")
    with pytest.raises(SeatTaken):
        booking.hold(["A3", "A4"], "ann")
    assert status(booking, "A3") == SeatStatus.FREE


def test_an_unpaid_hold_frees_the_seats(booking):
    booking.HOLD_SECONDS = 1
    hold = booking.hold(["A3", "A4"], "ann")
    time.sleep(2.5)
    assert status(booking, "A3") == status(booking, "A4") == SeatStatus.FREE
    with pytest.raises(HoldLost):
        booking.buy(["A3", "A4"], "ann", hold.hold_id)
    assert booking.stats().revenue == 0


def test_losing_one_seat_means_buying_neither(booking):
    hold = booking.hold(["A3", "A4"], "ann")
    booking.cancel(["A4"], "ann", hold.hold_id)
    with pytest.raises(HoldLost):
        booking.buy(["A3", "A4"], "ann", hold.hold_id)
    assert status(booking, "A3") == SeatStatus.FREE


def test_a_repeated_buy_or_refund_counts_once(booking):
    order = (["A3", "B4"], "ann", booking.hold(["A3", "B4"], "ann").hold_id)
    booking.buy(*order)
    booking.buy(*order)
    assert booking.stats().revenue == 320
    booking.refund(*order)
    booking.refund(*order)
    assert booking.stats().revenue == 0 and booking.stats().recent == []
    assert status(booking, "A3") == SeatStatus.FREE


def test_an_order_cannot_be_refunded_for_other_seats(booking):
    hold = booking.hold(["D1"], "ann")
    booking.buy(["D1"], "ann", hold.hold_id)
    booking.refund(["A1", "A2"], "ann", hold.hold_id)
    assert booking.stats().revenue == 65


def test_a_sold_seat_never_expires_and_cancel_does_not_free_it(booking):
    booking.HOLD_SECONDS = 1
    hold = booking.hold(["A3"], "ann")
    booking.buy(["A3"], "ann", hold.hold_id)
    time.sleep(2.5)
    booking.cancel(["A3"], "ann", hold.hold_id)
    assert status(booking, "A3") == SeatStatus.SOLD


def test_ann_keeps_her_seats_when_the_reply_is_lost(booking, session, monkeypatch):
    """The write reaches Aerospike, but the client only sees a timeout."""
    import databases.aerospike.repository as repository
    real_run = repository.run

    def lose_the_first_reply(command):
        monkeypatch.setattr(repository, "run", real_run)
        real_run(command)
        raise TimeoutError("reply lost", in_doubt=True)

    monkeypatch.setattr(repository, "run", lose_the_first_reply)
    booking.hold(["A3", "A4"], "ann")
    assert status(booking, "A3") == status(booking, "A4") == SeatStatus.HELD


def test_a_backfill_can_run_twice_and_never_overwrites_a_live_seat(booking):
    live = booking.hold(["A3"], "ann")
    booking.buy(["A3"], "ann", live.hold_id)
    past, clash = uuid4().hex, uuid4().hex
    for _ in range(2):
        assert booking.import_order(["B1", "B2"], "old", past)
        assert not booking.import_order(["A3", "A4"], "old", clash)
    assert booking.stats().revenue == 180 + 280
    assert status(booking, "A4") == SeatStatus.FREE


def test_totals_are_right_when_a_show_uses_many_records(booking):
    booking._events.RECORDS_PER_SHOW = 64
    booking.reset()
    orders = [([f"{section}{n}"], "ann", booking.hold([f"{section}{n}"], "ann").hold_id)
              for section in "ABCD" for n in range(1, 9)]
    for order in orders * 2:  # the repeats must not count
        booking.buy(*order)
    assert booking.stats().revenue == 8 * (180 + 140 + 95 + 65)
    assert booking.stats().recent == [labels[0] for labels, *_ in orders[-10:]]  # in order of sale
    for order in orders * 2:
        booking.refund(*order)
    assert booking.stats().revenue == 0 and booking.stats().orders == {}
