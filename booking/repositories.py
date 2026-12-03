"""What every database has to provide. To add one, implement these two classes."""
from abc import ABC, abstractmethod

from booking.models import EventStats, Hold, Seat, SeatId


class SeatRepository(ABC):
    @abstractmethod
    def hold(self, seat_id: SeatId, user: str, seconds: int) -> Hold: ...

    @abstractmethod
    def buy(self, hold: Hold) -> None: ...

    @abstractmethod
    def cancel(self, hold: Hold) -> None: ...

    @abstractmethod
    def clear(self, seat_ids: list[SeatId]) -> None: ...

    @abstractmethod
    def get_many(self, seat_ids: list[SeatId]) -> list[Seat]: ...

    def get(self, seat_id: SeatId) -> Seat:
        return self.get_many([seat_id])[0]


class EventRepository(ABC):
    @abstractmethod
    def create(self, show: str, sections: list[str]) -> None: ...

    @abstractmethod
    def exists(self, show: str) -> bool: ...

    @abstractmethod
    def record_sale(self, seat_id: SeatId) -> None: ...

    @abstractmethod
    def stats(self, show: str) -> EventStats: ...
