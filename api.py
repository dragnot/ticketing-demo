"""Thin web layer: turns HTTP requests into BookingService calls."""
from pathlib import Path
from time import perf_counter

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from booking.models import HoldLost, SeatTaken
from booking.service import BookingService
from databases import aerospike as database  # change this line to use another database

app = FastAPI()


class SeatRequest(BaseModel):
    seats: list[str]
    user: str
    hold_id: str = ""


def run(name: str, action) -> JSONResponse:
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
    except database.Error:
        body, status = {"result": "The database didn't answer, try again"}, 503
    body.update(commands=database.COMMANDS[name], ms=round((perf_counter() - started) * 1000, 1))
    return JSONResponse(body, status)


@app.get("/")
def page():
    return FileResponse(Path(__file__).parent / "web" / "index.html")


@app.get("/api/show")
def show():
    booking = app.state.booking
    # hold_id stays private: whoever has it can buy the seat
    seats = [{"id": s.id, "status": s.status, "user": s.user} for s in booking.seat_map()]
    return {"database": database.NAME, "seats": seats, "stats": booking.stats(),
            "hold_seconds": booking.HOLD_SECONDS, "max_seats": booking.MAX_SEATS, "prices": booking.PRICES}


@app.post("/api/hold")
def hold(r: SeatRequest):
    return run("hold", lambda: app.state.booking.hold(r.seats, r.user))


@app.post("/api/buy")
def buy(r: SeatRequest):
    return run("buy", lambda: app.state.booking.buy(r.seats, r.user, r.hold_id))


@app.post("/api/cancel")
def cancel(r: SeatRequest):
    return run("cancel", lambda: app.state.booking.cancel(r.seats, r.user, r.hold_id))


@app.post("/api/refund")
def refund(r: SeatRequest):
    return run("refund", lambda: app.state.booking.refund(r.seats, r.user, r.hold_id))


@app.post("/api/reset")
def reset():
    return run("reset", app.state.booking.reset)


if __name__ == "__main__":
    # Connect before the web server starts: Aerospike's sync client can't connect inside its event loop.
    with database.connect() as (seats, events):
        app.state.booking = BookingService(seats, events)
        uvicorn.run(app, host="127.0.0.1", port=8000)
