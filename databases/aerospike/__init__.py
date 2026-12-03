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
    "hold": ["insert the seats in one batch, only if free, with an expiry (TTL)"],
    "buy": ["update the seats if hold_id matches, never expire",
            "update event once per order: revenue +, map put, list append"],
    "cancel": ["delete the seats if hold_id matches and they're not sold"],
    "refund": ["update event if the order exists: revenue -, map remove, list remove",
               "delete the sold seats if hold_id matches"],
    "reset": ["delete all seats in one batch", "reset the event record"],
}


@contextmanager
def connect():
    """One connection and one session, shared by both repositories."""
    with ClusterDefinition("127.0.0.1", 3100).connect() as cluster:
        session = cluster.create_session(BOOKING)
        yield AerospikeSeatRepository(session), AerospikeEventRepository(session)
