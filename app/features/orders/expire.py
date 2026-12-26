"""Drain due orders once, or poll continuously as a separate worker."""

import argparse
from time import sleep

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.database import build_engine

from .service import expire_one


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    engine = build_engine(Settings())
    try:
        while True:
            with Session(engine) as db, db.begin():
                processed = expire_one(db)
            if not processed:
                if not args.watch:
                    break
                sleep(30)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
