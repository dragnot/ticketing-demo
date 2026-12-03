"""How long we wait for Aerospike, and what we retry."""
from datetime import timedelta

from aerospike_sdk import Behavior
from aerospike_sdk.policy import Settings


def ms(value: int) -> timedelta:
    return timedelta(milliseconds=value)


# SDK defaults: total timeout 1s, socket timeout 30s, reads retry twice, writes never retry.
BOOKING = Behavior.DEFAULT.derive_with_changes(
    "booking",
    # A 30s socket timeout lets one stuck node use up the whole second.
    # At 150ms, a read has time to try again within its 500ms total.
    reads=Settings(total_timeout=ms(500), socket_timeout=ms(150)),
    # Writes stay at zero retries: a repeated insert would report "taken"
    # to the very person who got the seat. See AerospikeSeatRepository.hold().
    writes=Settings(total_timeout=ms(1000), max_retries=0),
)
