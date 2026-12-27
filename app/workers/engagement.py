"""Run one bounded sweep for one outlet from a local scheduler."""

import argparse

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.database import build_engine
from app.features.engagement.jobs import dispatch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outlet", required=True)
    args = parser.parse_args()
    engine = build_engine(Settings())
    try:
        for _ in range(100):
            with Session(engine) as db, db.begin():
                if not dispatch(db, args.outlet):
                    break
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
