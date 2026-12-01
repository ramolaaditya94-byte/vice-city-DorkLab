"""Helpers shared by the route modules."""
from functools import wraps

from flask import abort, request
from flask_login import current_user

from database import db
from models import Engagement, Query
from utils.dorks import operators_in
from utils.playbooks_data import PLAYBOOKS

CATEGORIES = ["Custom"] + sorted({p["category"] for p in PLAYBOOKS})


def owned(model, obj_id: int):
    """Return the row only if it belongs to the signed-in user; otherwise 404 (stops IDOR)."""
    obj = db.session.get(model, obj_id)
    if obj is None or obj.user_id != current_user.id:
        abort(404)
    return obj


def page_num() -> int:
    try:
        return max(1, int(request.args.get("page", 1)))
    except ValueError:
        return 1


def my_engagements():
    return (Engagement.query.filter_by(user_id=current_user.id)
            .order_by(Engagement.status, Engagement.created_at.desc()).all())


def engagement_or_none(value):
    """An engagement id from a form or JSON body, accepted only if it is the user's own."""
    try:
        eid = int(value)
    except (TypeError, ValueError):
        return None
    eng = db.session.get(Engagement, eid)
    return eng if eng and eng.user_id == current_user.id else None


def log_query(dork: str, source: str, action: str, category: str = "Custom", engagement_id=None,
              pinned: bool = False, label: str = "", notes: str = "") -> Query:
    row = Query(user_id=current_user.id, engagement_id=engagement_id, dork=dork[:2000],
                category=category if category in CATEGORIES else "Custom", operators=operators_in(dork),
                source=source, action=action, pinned=pinned, label=label[:160], notes=notes[:2000])
    db.session.add(row)
    db.session.commit()
    return row


def developer_required(view):
    """Allow the view only in Developer mode (AI features). Others get 403 Forbidden."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_developer:
            abort(403)
        return view(*args, **kwargs)
    return wrapper
