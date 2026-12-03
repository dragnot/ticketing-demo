"""The logic model: seats, holds and events. No database code in here."""
from dataclasses import dataclass
from enum import Enum
from uuid import UUID


class SeatStatus(str, Enum):
    FREE = "free"
    HELD = "held"
    SOLD = "sold"


@dataclass(frozen=True)
class SeatId:
    show: str
    section: str
    number: int

    @property
    def label(self) -> str:
        return f"{self.section}{self.number}"

    def __str__(self) -> str:
        return f"{self.show}:{self.section}:{self.number}"


@dataclass(frozen=True)
class Seat:
    id: SeatId
    status: SeatStatus = SeatStatus.FREE
    user: str | None = None
    hold_id: str | None = None


@dataclass(frozen=True)
class Hold:
    """Proof that a user holds these seats. Once bought, it's the order."""
    seat_ids: tuple[SeatId, ...]
    user: str
    hold_id: str

    def __post_init__(self):
        UUID(self.hold_id)  # rejects anything unsafe to put in a filter

    @property
    def label(self) -> str:
        return " ".join(seat_id.label for seat_id in self.seat_ids)


@dataclass(frozen=True)
class EventStats:
    revenue: int
    orders: dict[str, str]
    recent: list[str]


class SeatTaken(Exception):
    """Someone else holds or owns one of these seats."""


class HoldLost(Exception):
    """The hold expired, was cancelled, or belongs to someone else."""
