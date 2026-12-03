"""The booking rules. Works with any database that implements the repositories."""
from booking.models import EventStats, Hold, Seat, SeatId
from booking.repositories import EventRepository, SeatRepository


class BookingService:
    SHOW = "show1"
    SECTIONS = ["A", "B", "C", "D"]
    SEATS_PER_SECTION = 8
    HOLD_SECONDS = 20

    def __init__(self, seats: SeatRepository, events: EventRepository):
        self._seats = seats
        self._events = events
        self._layout = [SeatId(self.SHOW, section, number)
                        for section in self.SECTIONS
                        for number in range(1, self.SEATS_PER_SECTION + 1)]
        if not events.exists(self.SHOW):
            events.create(self.SHOW, self.SECTIONS)

    def hold(self, section: str, number: int, user: str) -> Hold:
        return self._seats.hold(self._seat_id(section, number), user, self.HOLD_SECONDS)

    def buy(self, section: str, number: int, user: str, hold_id: str) -> None:
        """The seat is the source of truth, so it's sold first. The totals follow."""
        seat_id = self._seat_id(section, number)
        self._seats.buy(Hold(seat_id, user, hold_id))
        self._events.record_sale(seat_id)

    def cancel(self, section: str, number: int, user: str, hold_id: str) -> None:
        self._seats.cancel(Hold(self._seat_id(section, number), user, hold_id))

    def seat_map(self) -> list[Seat]:
        return self._seats.get_many(self._layout)

    def stats(self) -> EventStats:
        return self._events.stats(self.SHOW)

    def reset(self) -> None:
        self._seats.clear(self._layout)
        self._events.create(self.SHOW, self.SECTIONS)

    def _seat_id(self, section: str, number: int) -> SeatId:
        seat_id = SeatId(self.SHOW, section, number)
        if seat_id not in self._layout:
            raise ValueError(f"No such seat: {seat_id}")
        return seat_id
