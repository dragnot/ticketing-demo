"""Everything the app needs to run on Aerospike."""
from contextlib import contextmanager

from aerospike_sdk import AerospikeError
from aerospike_sdk.sync import ClusterDefinition

from databases.aerospike.policies import BOOKING
from databases.aerospike.repository import AerospikeEventRepository, AerospikeSeatRepository

NAME = "Aerospike"
Error = AerospikeError

# Shown on the page next to each action
COMMANDS = {
    "hold": ["insert seat if it's free, with an expiry (TTL)"],
    "buy": ["update seat if hold_id matches, never expire",
            "update event: map +1, list append, list trim"],
    "cancel": ["delete seat if hold_id matches and it's not sold"],
    "reset": ["delete all seats in one batch", "reset event totals"],
}


@contextmanager
def connect():
    with ClusterDefinition("127.0.0.1", 3100).connect() as cluster:
        session = cluster.create_session(BOOKING)
        yield AerospikeSeatRepository(session), AerospikeEventRepository(session)
