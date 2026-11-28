from typing import Iterator
from fastapi import Request
from sqlalchemy.orm import Session


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as s:
        yield s


def get_fetcher(request: Request):
    return request.app.state.fetcher_factory()
