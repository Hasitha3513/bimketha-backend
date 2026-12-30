from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session


def transaction(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as db, db.begin():
        db.info["read"] = request.method in {"GET", "HEAD"}
        yield db


DB = Annotated[Session, Depends(transaction, scope="function")]
