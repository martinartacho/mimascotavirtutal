"""Collects what each player does and the ratos that move, for the administration only (nothing here is shown to players)."""
from __future__ import annotations

from contextvars import ContextVar

from sqlalchemy import event

import db

_current: ContextVar[dict | None] = ContextVar("activity", default=None)

NOT_ACTIONS = ("/api/register", "/api/verify", "/api/account", "/api/resend", "/api/forgot", "/api/reset", "/api/login", "/api/logout",
               "/api/test", "/api/dev", "/api/push", "/api/notifications", "/api/admin", "/api/usage")


def begin() -> dict:
    state = {"uid": None, "tag": None, "ratos": {}}
    _current.set(state)
    return state


def who(user_id: int) -> None:
    state = _current.get()
    if state is not None and state["uid"] is None:
        state["uid"] = user_id


def tag(name: str) -> None:
    state = _current.get()
    if state is not None:
        state["tag"] = name


def counts_as_action(method: str, path: str) -> bool:
    return method == "POST" and path.startswith("/api/") and not path.startswith(NOT_ACTIONS) and not path.endswith("/move")


@event.listens_for(db.User.ratos, "set")
def _ratos_changed(target, value, old, initiator) -> None:
    state = _current.get()
    if state is None or target.id is None or not isinstance(old, int) or not isinstance(value, int) or value == old:
        return
    slot = state["ratos"].setdefault(target.id, [0, 0])
    slot[0 if value > old else 1] += abs(value - old)


def rows_for(state: dict, route_path: str, at) -> list[db.ActivityLog]:
    kind = route_path.removeprefix("/api/")[:60]
    out = []
    uid = state["uid"]
    if uid is not None:
        gained, spent = state["ratos"].get(uid, [0, 0])
        out.append(db.ActivityLog(user_id=uid, at=at, kind=kind, tag=state["tag"], is_action=True, ratos_in=gained, ratos_out=spent))
    for other, (gained, spent) in state["ratos"].items():
        if other != uid and (gained or spent):
            out.append(db.ActivityLog(user_id=other, at=at, kind=kind, tag="received", is_action=False, ratos_in=gained, ratos_out=spent))
    return out
