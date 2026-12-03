"""The data layer: every Aerospike command in the app is in this file."""
from uuid import uuid4

from aerospike_sdk import AerospikeError, DataSet
from aerospike_sdk.exceptions import FilteredOutError, RecordExistsError, RecordNotFoundError
from aerospike_sdk.sync import Session

from booking.models import EventStats, Hold, HoldLost, Seat, SeatId, SeatStatus, SeatTaken
from booking.repositories import EventRepository, SeatRepository

NAMESPACE = "test"


class AerospikeSeatRepository(SeatRepository):
    """One record per held or sold seat. A free seat has no record."""

    def __init__(self, session: Session):
        self._session = session
        self._seats = DataSet.of(NAMESPACE, "seats")

    def hold(self, seat_id: SeatId, user: str, seconds: int) -> Hold:
        """Claim a seat. Aerospike deletes the record if it isn't bought in time."""
        hold = Hold(seat_id, user, uuid4().hex)
        bins = {"status": SeatStatus.HELD.value, "user": user, "hold_id": hold.hold_id}
        try:
            # insert = create only, so exactly one buyer can win
            (self._session.insert(self._key(seat_id))
                .put(bins)
                .expire_record_after_seconds(seconds)
                .execute())
        except RecordExistsError:
            raise SeatTaken(str(seat_id))
        except AerospikeError as error:
            # in_doubt = the reply was lost, so the write may have worked. Read it back.
            if not error.in_doubt or self.get(seat_id).hold_id != hold.hold_id:
                raise
        return hold

    def buy(self, hold: Hold) -> None:
        """Turn a hold into a sale. Safe to repeat: the result is the same."""
        try:
            (self._session.update(self._key(hold.seat_id))
                .bin("status").set_to(SeatStatus.SOLD.value)
                .where(f"$.hold_id == '{hold.hold_id}'")
                .never_expire()
                .fail_on_filtered_out()
                .execute())
        except (FilteredOutError, RecordNotFoundError):
            raise HoldLost(str(hold.seat_id))

    def cancel(self, hold: Hold) -> None:
        """Free a held seat. A sold seat can't be cancelled."""
        try:
            (self._session.delete(self._key(hold.seat_id))
                .where(f"$.hold_id == '{hold.hold_id}' and $.status == '{SeatStatus.HELD.value}'")
                .fail_on_filtered_out()
                .execute())
        except (FilteredOutError, RecordNotFoundError):
            raise HoldLost(str(hold.seat_id))

    def clear(self, seat_ids: list[SeatId]) -> None:
        """Free every seat, to restart the demo."""
        self._session.delete([self._key(seat_id) for seat_id in seat_ids]).execute()

    def get_many(self, seat_ids: list[SeatId]) -> list[Seat]:
        """Read the whole seat map in one batch."""
        keys = [self._key(seat_id) for seat_id in seat_ids]
        found = {row.key.value: row.record_or_raise().bins
                 for row in self._session.query(*keys).execute()}
        return [self._to_seat(seat_id, found.get(str(seat_id))) for seat_id in seat_ids]

    def _key(self, seat_id: SeatId):
        return self._seats.id(str(seat_id))

    @staticmethod
    def _to_seat(seat_id: SeatId, bins: dict | None) -> Seat:
        if bins is None:
            return Seat(seat_id)
        return Seat(seat_id, SeatStatus(bins["status"]), bins["user"], bins["hold_id"])


class AerospikeEventRepository(EventRepository):
    """One record per show: a map of sales per section and a list of recent sales."""

    RECENT_LIMIT = 10

    def __init__(self, session: Session):
        self._session = session
        self._events = DataSet.of(NAMESPACE, "events")

    def create(self, show: str, sections: list[str]) -> None:
        bins = {"sold": {section: 0 for section in sections}, "recent": []}
        self._session.upsert(self._events.id(show)).put(bins).execute()

    def exists(self, show: str) -> bool:
        return any(row.is_ok for row in self._session.query(self._events.id(show)).execute())

    def record_sale(self, seat_id: SeatId) -> None:
        """Three changes to one record, in one atomic command."""
        (self._session.update(self._events.id(seat_id.show))
            .bin("sold").on_map_key(seat_id.section).add(1)
            .bin("recent").list_append(f"{seat_id.section}{seat_id.number}")
            .bin("recent").list_trim(-self.RECENT_LIMIT, self.RECENT_LIMIT)
            .execute())

    def stats(self, show: str) -> EventStats:
        row = self._session.query(self._events.id(show)).execute().first_or_raise()
        bins = row.record_or_raise().bins
        return EventStats(bins["sold"], bins["recent"])
