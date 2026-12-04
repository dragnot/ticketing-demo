"""What every database has to provide. To add one, implement these two classes."""
from abc import ABC, abstractmethod

from booking.models import EventStats, Hold, Seat, SeatId


class SeatRepository(ABC):
    @abstractmethod
    def hold(self, seat_ids: list[SeatId], user: str, seconds: int) -> Hold: ...

    @abstractmethod
    def buy(self, hold: Hold) -> None: ...

    @abstractmethod
    def cancel(self, hold: Hold) -> None: ...

    @abstractmethod
    def refund(self, order: Hold) -> None: ...

    @abstractmethod
    def import_sold(self, order: Hold) -> bool: ...

    @abstractmethod
    def clear(self, seat_ids: list[SeatId]) -> None: ...

    @abstractmethod
    def get_many(self, seat_ids: list[SeatId]) -> list[Seat]: ...


class EventRepository(ABC):
    @abstractmethod
    def create(self, show: str) -> None: ...

    @abstractmethod
    def exists(self, show: str) -> bool: ...

    @abstractmethod
    def add_order(self, order: Hold, total: int) -> None: ...

    @abstractmethod
    def remove_order(self, order: Hold, total: int) -> None: ...

    @abstractmethod
    def stats(self, show: str) -> EventStats: ...
