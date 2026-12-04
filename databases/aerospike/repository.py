"""The data layer: every Aerospike command in the app is in this file.

Aerospike terms: namespace = database, set = table, record = row, bin = column.
"""
from contextlib import suppress
from time import time_ns
from uuid import UUID, uuid4

from aerospike_sdk import AerospikeError, DataSet
from aerospike_sdk.exceptions import FilteredOutError, KeyBusyError, RecordExistsError, RecordNotFoundError
from aerospike_sdk.sync import Session

from booking.models import EventStats, Hold, HoldLost, Seat, SeatId, SeatStatus, SeatTaken
from booking.repositories import EventRepository, SeatRepository

NAMESPACE = "test"


def run(command) -> None:
    """Send a command and raise the first error from any of its records."""
    for row in command.execute():
        row.or_raise()


class AerospikeSeatRepository(SeatRepository):
    """One record per held or sold seat. A free seat has no record."""

    def __init__(self, session: Session):
        self._session = session
        self._seats = DataSet.of(NAMESPACE, "seats")

    def hold(self, seat_ids: list[SeatId], user: str, seconds: int) -> Hold:
        """Claim every seat or none. Unpaid seats free themselves when they expire."""
        hold = Hold(tuple(seat_ids), user, uuid4().hex)
        try:
            # insert = create only, so exactly one buyer can win each seat
            run(self._session.insert(self._keys(seat_ids))
                .put(self._bins(hold, SeatStatus.HELD))
                .expire_record_after_seconds(seconds))  # TTL: Aerospike frees unpaid seats
        except (RecordExistsError, KeyBusyError):  # busy = a crowd is after this seat
            if len(seat_ids) > 1:
                with suppress(AerospikeError):  # if this fails, the TTL frees the seat
                    self.cancel(hold)  # we may have got one of the two: give it back
            raise SeatTaken(hold.label)
        except AerospikeError:
            # The reply was lost, so the write may have worked. Read the seats back.
            if any(seat.hold_id != hold.hold_id for seat in self.get_many(seat_ids)):
                self.cancel(hold)
                raise
        return hold

    def buy(self, hold: Hold) -> None:
        """Turn a hold into a sale. Safe to repeat: the result is the same."""
        try:
            # update = the record must still exist, so an expired hold can't be bought
            run(self._session.update(self._keys(hold.seat_ids))
                .bin("status").set_to(SeatStatus.SOLD.value)
                .where(f"$.hold_id == '{hold.hold_id}'")  # checked on the server: only the holder can buy
                .never_expire())  # removes the TTL
        except (FilteredOutError, RecordNotFoundError):
            self.refund(hold)  # one seat expired: don't sell only the other
            raise HoldLost(hold.label)

    def cancel(self, hold: Hold) -> None:
        """Free held seats. Never touches a sold seat."""
        self._release(hold, SeatStatus.HELD)

    def refund(self, order: Hold) -> None:
        """Free the sold seats of one order."""
        self._release(order, SeatStatus.SOLD)

    def import_sold(self, order: Hold) -> bool:
        """Backfill a past order. Never overwrites a live seat, and safe to repeat."""
        try:
            run(self._session.insert(self._keys(order.seat_ids))
                .put(self._bins(order, SeatStatus.SOLD))
                .never_expire())
        except RecordExistsError:
            # Ours from an earlier run? Fine. Someone else's? They keep it.
            if any(seat.hold_id != order.hold_id for seat in self.get_many(order.seat_ids)):
                self.refund(order)
                return False
        return True

    def clear(self, seat_ids: list[SeatId]) -> None:
        """Free every seat, to restart the demo."""
        self._session.delete(self._keys(seat_ids)).execute()

    def get_many(self, seat_ids: list[SeatId]) -> list[Seat]:
        """Read the whole seat map in one batch."""
        # Free seats have no record, so they're simply missing from the result
        found = {row.key.value: row.record_or_raise().bins
                 for row in self._session.query(*self._keys(seat_ids)).execute()}
        return [self._to_seat(seat_id, found.get(str(seat_id))) for seat_id in seat_ids]

    def _release(self, hold: Hold, status: SeatStatus) -> None:
        """Delete the records, but only if they belong to this hold."""
        try:
            run(self._session.delete(self._keys(hold.seat_ids))
                .where(f"$.hold_id == '{hold.hold_id}' and $.status == '{status.value}'"))
        except (FilteredOutError, RecordNotFoundError):
            pass  # already free, or someone else's

    def _keys(self, seat_ids):
        return [self._seats.id(str(seat_id)) for seat_id in seat_ids]

    @staticmethod
    def _bins(hold: Hold, status: SeatStatus) -> dict:
        return {"status": status.value, "user": hold.user, "hold_id": hold.hold_id}

    @staticmethod
    def _to_seat(seat_id: SeatId, bins: dict | None) -> Seat:
        if bins is None:
            return Seat(seat_id)
        return Seat(seat_id, SeatStatus(bins["status"]), bins["user"], bins["hold_id"])


class AerospikeEventRepository(EventRepository):
    """The totals of a show, in one or more records.

    revenue = integer, orders = map of order ID to seats, recent = list of [time, order ID].
    """

    # How many records share one show's totals. 1 suits a small show. A 50,000-seat
    # stadium needs about 64, or one record gets too busy and too big.
    # Reload the data after changing it.
    RECORDS_PER_SHOW = 1
    RECENT_LIMIT = 10

    def __init__(self, session: Session):
        self._session = session
        self._events = DataSet.of(NAMESPACE, "events")

    def create(self, show: str) -> None:
        """Start a show at zero, or reset it. upsert = create or overwrite."""
        run(self._session.upsert(self._keys(show)).put({"revenue": 0, "orders": {}, "recent": []}))

    def exists(self, show: str) -> bool:
        return any(row.is_ok for row in self._session.query(*self._keys(show)).execute())

    def add_order(self, order: Hold, total: int) -> None:
        """One atomic command. The filter skips an order that's already counted."""
        (self._session.update(self._key(order))
            .bin("revenue").add(total)                                       # integer: add
            .bin("orders").on_map_key(order.hold_id).set_to(order.label)     # map: add the order
            .bin("recent").list_append([time_ns(), order.hold_id])           # list: add [time, order ID]
            .bin("recent").list_trim(-self.RECENT_LIMIT, self.RECENT_LIMIT)  # list: keep the last 10
            .where(f"not($.orders.'{order.hold_id}'.exists())")
            .execute())

    def remove_order(self, order: Hold, total: int) -> None:
        """The reverse. The filter skips an order that's already refunded."""
        (self._session.update(self._key(order))
            .bin("revenue").add(-total)
            .bin("orders").on_map_key(order.hold_id).remove()
            .where(f"$.orders.'{order.hold_id}' == '{order.label}'")
            .execute())

    def stats(self, show: str) -> EventStats:
        """Read all the show's records in one batch and add them up."""
        records = [row.record_or_raise().bins for row in self._session.query(*self._keys(show)).execute()]
        orders = {order_id: seats for bins in records for order_id, seats in bins["orders"].items()}
        recent = sorted(sale for bins in records for sale in bins["recent"])
        return EventStats(
            revenue=sum(bins["revenue"] for bins in records),
            orders=orders,
            # the list has order IDs: look up their seats, and leave out refunded orders
            recent=[orders[order_id] for _, order_id in recent if order_id in orders][-self.RECENT_LIMIT:])

    def _keys(self, show: str):
        return [self._events.id(f"{show}:{number}") for number in range(self.RECORDS_PER_SHOW)]

    def _key(self, order: Hold):
        """The order ID picks the record, so a retry always lands on the same one."""
        return self._keys(order.seat_ids[0].show)[UUID(order.hold_id).int % self.RECORDS_PER_SHOW]
