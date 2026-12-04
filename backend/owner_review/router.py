"""Owner-only read endpoints (docs/SZSD_OWNER_REVIEW_CENTER_V1.md section 5.4, RC-2). Nothing here writes.

Every route is behind require_owner, none appears in OpenAPI, every response is no-store, and text typed by the owner
is only ever accepted in a JSON body so it cannot reach an access log or a URL."""

from __future__ import annotations

import re
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from database import get_session_factory
from identity.dependencies import require_owner
from identity.schemas import AuthenticatedUser
from owner_review import cursor
from owner_review.queries import FILTER_FIELDS, MAX_LIMIT, OwnerQueries, normalise_query
from owner_review.schemas import EntryDetail, HistoryItem, SenseDetail, SenseHistory, SensePage, SearchRequest, Summary
from settings import get_settings

ID = re.compile(r"^(ZD|ZS|ZE)-[0-9]{6,}$")
LIST_PARAMS = frozenset({*FILTER_FIELDS, "limit", "cursor"})

router = APIRouter(prefix="/owner/dictionary", tags=["owner"], dependencies=[Depends(require_owner)], include_in_schema=False)


def get_session() -> Iterator[Session]:
    factory = get_session_factory()
    if factory is None:
        raise HTTPException(status_code=503, detail="The database is unavailable.")
    with factory() as session:
        session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
        yield session


def only_known_params(request: Request) -> None:
    """Unknown query parameters are refused, and never echoed back."""
    if set(request.query_params) - LIST_PARAMS:
        raise HTTPException(status_code=422, detail="The request contains an unsupported parameter.")


def _secret() -> bytes:
    return get_settings().owner_cursor_secret.get_secret_value().encode("utf-8")


def _page(session: Session, user: AuthenticatedUser, filters: dict[str, str], text: str | None, token: str | None, limit: int) -> SensePage:
    filter_print, query_print = cursor.fingerprint(filters), cursor.fingerprint(text)
    after = None
    if token:
        try:
            after = cursor.read(_secret(), token, user_id=str(user.user_id), filters=filter_print, query=query_print)
        except cursor.InvalidCursor:
            raise HTTPException(status_code=422, detail="The cursor is not valid.") from None
    rows, more = OwnerQueries(session).page(filters, text, after, limit)
    next_cursor = (
        cursor.issue(_secret(), last_id=rows[-1]["id"], user_id=str(user.user_id), filters=filter_print, query=query_print)
        if more and rows else None)
    return SensePage(items=rows, next_cursor=next_cursor)


def _filters(request: Request) -> dict[str, str]:
    values = {name: request.query_params[name] for name in FILTER_FIELDS if name in request.query_params}
    if any(not value or len(value) > 64 for value in values.values()):
        raise HTTPException(status_code=422, detail="A filter value is not valid.")
    return values


def _id(value: str) -> str:
    if not ID.match(value):
        raise HTTPException(status_code=404, detail="Not found.")
    return value


@router.get("/summary", response_model=Summary)
def summary(session: Session = Depends(get_session)):
    return OwnerQueries(session).summary()


@router.get("/senses", response_model=SensePage, dependencies=[Depends(only_known_params)])
def list_senses(
    request: Request,
    limit: int = Query(50, ge=1, le=MAX_LIMIT),
    cursor_token: str | None = Query(None, alias="cursor", max_length=600),
    session: Session = Depends(get_session),
    user: AuthenticatedUser = Depends(require_owner),
):
    return _page(session, user, _filters(request), None, cursor_token, limit)


@router.post("/senses/search", response_model=SensePage, dependencies=[Depends(only_known_params)])
def search_senses(
    body: SearchRequest,
    request: Request,
    limit: int = Query(50, ge=1, le=MAX_LIMIT),
    cursor_token: str | None = Query(None, alias="cursor", max_length=600),
    session: Session = Depends(get_session),
    user: AuthenticatedUser = Depends(require_owner),
):
    text = normalise_query(body.q)
    if len(text) < 2:
        raise HTTPException(status_code=422, detail="The search text is too short.")
    return _page(session, user, _filters(request), text, cursor_token, limit)


@router.get("/senses/{sense_id}", response_model=SenseDetail)
def sense_detail(sense_id: str, session: Session = Depends(get_session)):
    found = OwnerQueries(session).sense(_id(sense_id))
    if found is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return found


@router.get("/senses/{sense_id}/history", response_model=SenseHistory)
def sense_history(sense_id: str, session: Session = Depends(get_session)):
    items = OwnerQueries(session).history(_id(sense_id))
    if items is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return SenseHistory(sense_id=sense_id, items=[HistoryItem(**i) for i in items])


@router.get("/entries/{entry_id}", response_model=EntryDetail)
def entry_detail(entry_id: str, session: Session = Depends(get_session)):
    found = OwnerQueries(session).entry(_id(entry_id))
    if found is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return found
