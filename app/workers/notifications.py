"""Dispatch a bounded batch, or poll until the supervisor stops the worker."""

import argparse
import time

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.database import build_engine
from app.features.delivery import collection
from app.features.orders import mail
from app.features.orders.notifications import dispatch
from app.features.partners import trade


def drain(engine: Engine, limit: int = 100, outlet: str | None = None) -> int:
    for i in range(limit):
        with Session(engine) as db, db.begin():
            reminder = collection.remind(db, outlet) or trade.remind(db, outlet)
            db.flush()
            inbox = dispatch(db, outlet)
        with Session(engine) as db, db.begin():
            captured = mail.dispatch(db, outlet)
            if not inbox and not captured and not reminder:
                return i
    return limit


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    engine = build_engine(Settings())
    try:
        while True:
            count = drain(engine)
            if args.once:
                return
            if count < 100:
                time.sleep(2)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
