"""The logic model: seats, holds and events. No Aerospike code in here."""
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
    """Proof that a user holds a seat. Needed to buy it or cancel."""
    seat_id: SeatId
    user: str
    hold_id: str

    def __post_init__(self):
        UUID(self.hold_id)  # rejects anything unsafe to put in a filter


@dataclass(frozen=True)
class EventStats:
    sold: dict[str, int]
    recent: list[str]


class SeatTaken(Exception):
    """Someone else holds or owns this seat."""


class HoldLost(Exception):
    """The hold expired, was cancelled, or belongs to someone else."""
