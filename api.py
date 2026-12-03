"""Thin web layer: turns HTTP requests into BookingService calls."""
from pathlib import Path
from time import perf_counter

import uvicorn
from aerospike_sdk import AerospikeError
from aerospike_sdk.sync import ClusterDefinition
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from models import HoldLost, SeatTaken
from policies import BOOKING
from repository import EventRepository, SeatRepository
from service import BookingService


app = FastAPI()


class SeatRequest(BaseModel):
    section: str
    number: int
    user: str
    hold_id: str = ""


def run(commands: list[str], action) -> JSONResponse:
    """Run one booking action. Report the result, the commands and the time taken."""
    body, status, started = {"result": "OK"}, 200, perf_counter()
    try:
        hold = action()
        if hold:
            body["hold_id"] = hold.hold_id
    except SeatTaken:
        body, status = {"result": "Seat is taken"}, 409
    except HoldLost:
        body, status = {"result": "Hold has expired"}, 409
    except ValueError as error:
        body, status = {"result": str(error)}, 400
    except AerospikeError:
        body, status = {"result": "Aerospike didn't answer, try again"}, 503
    body.update(commands=commands, ms=round((perf_counter() - started) * 1000, 1))
    return JSONResponse(body, status)


@app.get("/")
def page():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/api/show")
def show():
    booking = app.state.booking
    # hold_id stays private: whoever has it can buy the seat
    seats = [{"id": s.id, "status": s.status, "user": s.user} for s in booking.seat_map()]
    return {"seats": seats, "stats": booking.stats(), "hold_seconds": booking.HOLD_SECONDS}


@app.post("/api/hold")
def hold(r: SeatRequest):
    booking = app.state.booking
    return run([f"insert seat, expires in {booking.HOLD_SECONDS}s"],
               lambda: booking.hold(r.section, r.number, r.user))


@app.post("/api/buy")
def buy(r: SeatRequest):
    return run(["update seat if hold_id matches, never expire",
                "update event: map +1, list append, list trim"],
               lambda: app.state.booking.buy(r.section, r.number, r.user, r.hold_id))


@app.post("/api/cancel")
def cancel(r: SeatRequest):
    return run(["delete seat if hold_id matches and it's not sold"],
               lambda: app.state.booking.cancel(r.section, r.number, r.user, r.hold_id))


@app.post("/api/reset")
def reset():
    return run(["delete all seats in one batch", "reset event totals"], app.state.booking.reset)


if __name__ == "__main__":
    # Connect before the web server starts: the sync client can't connect inside its event loop.
    with ClusterDefinition("127.0.0.1", 3100).connect() as cluster:
        session = cluster.create_session(BOOKING)
        app.state.booking = BookingService(SeatRepository(session), EventRepository(session))
        uvicorn.run(app, host="127.0.0.1", port=8000)
