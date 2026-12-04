"""The booking rules. Works with any database that implements the repositories."""
from booking.models import EventStats, Hold, Seat, SeatId
from booking.repositories import EventRepository, SeatRepository


class BookingService:
    PRICES = {"A": 180, "B": 140, "C": 95, "D": 65}
    SEATS_PER_SECTION = 8
    MAX_SEATS = 2
    HOLD_SECONDS = 20

    def __init__(self, seats: SeatRepository, events: EventRepository, show: str = "show1"):
        self._seats = seats
        self._events = events
        self.show = show
        layout = [SeatId(self.show, section, number)
                  for section in self.PRICES
                  for number in range(1, self.SEATS_PER_SECTION + 1)]
        self._layout = {seat_id.label: seat_id for seat_id in layout}
        if not events.exists(self.show):
            events.create(self.show)

    def hold(self, labels: list[str], user: str) -> Hold:
        """Reserve 1 or 2 seats for a short time."""
        return self._seats.hold(self._find(labels), user, self.HOLD_SECONDS)

    def buy(self, labels: list[str], user: str, hold_id: str) -> None:
        """Seats first, then the money. Both steps are safe to repeat."""
        order = self._order(labels, user, hold_id)
        self._seats.buy(order)
        self._events.add_order(order, self._total(order))

    def cancel(self, labels: list[str], user: str, hold_id: str) -> None:
        """Let go of seats that aren't paid for yet."""
        self._seats.cancel(self._order(labels, user, hold_id))

    def refund(self, labels: list[str], user: str, hold_id: str) -> None:
        """Money first, then the seats, so nobody can rebuy a seat that's still in the totals."""
        order = self._order(labels, user, hold_id)
        self._events.remove_order(order, self._total(order))
        self._seats.refund(order)

    def import_order(self, labels: list[str], user: str, order_id: str) -> bool:
        """Backfill a past order. Returns False if a live buyer already has one of the seats."""
        order = self._order(labels, user, order_id)
        imported = self._seats.import_sold(order)
        if imported:
            self._events.add_order(order, self._total(order))
        return imported

    def seat_map(self) -> list[Seat]:
        return self._seats.get_many(list(self._layout.values()))

    def stats(self) -> EventStats:
        return self._events.stats(self.show)

    def reset(self) -> None:
        """Free every seat and start the totals again."""
        self._seats.clear(list(self._layout.values()))
        self._events.create(self.show)

    def _find(self, labels: list[str]) -> list[SeatId]:
        """Turn "A3" into a seat, and reject seats that don't exist."""
        labels = sorted(set(labels))
        if not 1 <= len(labels) <= self.MAX_SEATS or not all(label in self._layout for label in labels):
            raise ValueError(f"Choose 1 to {self.MAX_SEATS} seats")
        return [self._layout[label] for label in labels]

    def _order(self, labels: list[str], user: str, hold_id: str) -> Hold:
        return Hold(tuple(self._find(labels)), user, hold_id)

    def _total(self, order: Hold) -> int:
        """Prices come from here, never from the page."""
        return sum(self.PRICES[seat_id.section] for seat_id in order.seat_ids)
