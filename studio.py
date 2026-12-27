"""لایه استودیو: احراز هویت Mini App، مدیریت پروژه‌ها، Data Studio و گزارش‌ها."""
import hashlib
import hmac
import json
import logging
import time
from urllib.parse import parse_qsl

import config
import db
import editor
import templates
from expr import is_truthy, to_number
from models import (AIProposal, Bot, EndUser, FlowRun, Project, Record,
                    Schedule, User, Version, utcnow)
from validator import validate

log = logging.getLogger("studio")


class StudioError(Exception):
    status_code = 400


class NotFound(StudioError):
    status_code = 404


class Denied(StudioError):
    status_code = 403


class AuthError(StudioError):
    status_code = 401


# ======================= احراز هویت =======================
def verify_init_data(init_data, bot_token, max_age=86400):
    """اعتبارسنجی Telegram WebApp initData طبق مستندات تلگرام."""
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    except ValueError:
        return None
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        return None
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if auth_date <= 0 or time.time() - auth_date > max_age:
        return None
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calculated = hmac.new(secret, data_check.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        return None
    try:
        tg_user = json.loads(pairs.get("user", "{}"))
    except ValueError:
        return None
    if not isinstance(tg_user, dict) or not tg_user.get("id"):
        return None
    return {"id": str(tg_user["id"]), "first_name": str(tg_user.get("first_name", ""))[:128],
            "username": str(tg_user.get("username", ""))[:128]}


def resolve_user(headers):
    """کاربر فعلی از initData تلگرام یا حالت توسعه."""
    init_data = headers.get("x-telegram-init-data", "") if headers else ""
    if init_data:
        info = verify_init_data(init_data, config.STUDIO_BOT_TOKEN)
        if not info:
            raise AuthError("اطلاعات ورود تلگرام معتبر نیست یا منقضی شده است. Mini App را دوباره باز کنید.")
        return _ensure_user(info)
    if config.DEV_AUTH:
        raw = (headers.get("x-dev-user", "") if headers else "") or "dev"
        uid = "".join(ch for ch in raw if ch.isalnum() or ch in ("_", "-"))[:32] or "dev"
        return _ensure_user({"id": f"dev-{uid}", "first_name": "کاربر آزمایشی", "username": uid})
    raise AuthError("برای استفاده از استودیو، آن را از داخل تلگرام باز کنید.")


def _ensure_user(info):
    session = db.Session()
    try:
        user = session.get(User, info["id"])
        if user is None:
            user = User(id=info["id"], username=info.get("username", ""),
                        first_name=info.get("first_name", ""), created_at=utcnow())
            session.add(user)
            session.commit()
        elif info.get("username") and user.username != info["username"]:
            user.username = info["username"]
            session.commit()
        return {"id": str(user.id), "first_name": user.first_name or "", "username": user.username or "",
                "dev": config.DEV_AUTH and not config.STUDIO_BOT_TOKEN,
                "studio_bot": bool(config.STUDIO_BOT_TOKEN)}
    finally:
        db.Session.remove()


# ======================= پروژه‌ها =======================
def _iso(value):
    return value.isoformat() if value else ""


def project_to_dict(row, workflow=None):
    wf = workflow if workflow is not None else (db.loads(row.workflow, {}) or {})
    return {"id": row.id, "name": row.name, "description": row.description or "",
            "workflow": editor.normalize_workflow(wf), "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at)}


def list_projects(owner_id):
    session = db.Session()
    try:
        rows = (session.query(Project).filter(Project.owner_id == owner_id)
                .order_by(Project.updated_at.desc()).all())
        out = []
        for row in rows:
            wf = db.loads(row.workflow, {}) or {}
            out.append({"id": row.id, "name": row.name, "description": row.description or "",
                        "nodes": len(wf.get("nodes", [])), "updated_at": _iso(row.updated_at),
                        "created_at": _iso(row.created_at)})
        return out
    finally:
        db.Session.remove()


def create_project(owner_id, name=None, template_id=None, workflow=None):
    session = db.Session()
    try:
        count = session.query(Project).filter(Project.owner_id == owner_id).count()
        if count >= config.MAX_PROJECTS_PER_USER:
            raise StudioError(f"سقف تعداد پروژه‌ها ({config.MAX_PROJECTS_PER_USER}) پر شده است.")
        title = (name or "").strip()[:160]
        if template_id:
            tpl = templates.get_template(template_id)
            if not tpl:
                raise StudioError("قالب انتخاب‌شده پیدا نشد.")
            wf = tpl["workflow"]
            title = title or tpl["name"]
        elif workflow is not None:
            wf = editor.normalize_workflow(workflow)
        else:
            wf = editor.new_workflow()
        title = title or "پروژه بدون نام"
        row = Project(id=db.new_id(12), owner_id=owner_id, name=title, description="",
                      workflow=db.dumps(wf), var_defs="[]", tables="[]", created_at=utcnow(), updated_at=utcnow())
        session.add(row)
        session.commit()
        return project_to_dict(row, wf)
    finally:
        db.Session.remove()


def _owned_project(session, owner_id, project_id):
    row = session.get(Project, project_id)
    if not row:
        raise NotFound("پروژه پیدا نشد.")
    if row.owner_id != owner_id:
        raise Denied("به این پروژه دسترسی ندارید.")
    return row


def get_project(owner_id, project_id):
    session = db.Session()
    try:
        row = _owned_project(session, owner_id, project_id)
        return project_to_dict(row)
    finally:
        db.Session.remove()


def save_project(owner_id, project_id, payload):
    payload = payload or {}
    session = db.Session()
    try:
        row = _owned_project(session, owner_id, project_id)
        if "name" in payload and str(payload["name"]).strip():
            row.name = str(payload["name"]).strip()[:160]
        if "description" in payload:
            row.description = str(payload["description"] or "")[:2000]
        wf = None
        if "workflow" in payload and payload["workflow"] is not None:
            wf = editor.normalize_workflow(payload["workflow"])
            row.workflow = db.dumps(wf)
        row.updated_at = utcnow()
        session.commit()
        return project_to_dict(row, wf)
    finally:
        db.Session.remove()


def delete_project(owner_id, project_id):
    session = db.Session()
    try:
        row = _owned_project(session, owner_id, project_id)
        for model in (AIProposal, EndUser, Record, Version, Schedule, FlowRun):
            session.query(model).filter(model.project_id == project_id).delete(synchronize_session=False)
        session.query(Bot).filter(Bot.project_id == project_id).delete(synchronize_session=False)
        session.delete(row)
        session.commit()
        for coll in (db.mongo.get().logs, db.mongo.get().workflow_vars):
            coll.delete_many({"project_id": project_id})
        return {"deleted": True}
    finally:
        db.Session.remove()


# ======================= اعتبارسنجی =======================
def validate_workflow(workflow):
    return validate(editor.normalize_workflow(workflow or {}))


# ======================= Data Studio =======================
def _project_workflow(session, owner_id, project_id):
    row = _owned_project(session, owner_id, project_id)
    return row, editor.normalize_workflow(db.loads(row.workflow, {}) or {})


def tables_with_counts(owner_id, project_id):
    session = db.Session()
    try:
        row, wf = _project_workflow(session, owner_id, project_id)
        out = []
        for table in wf["tables"]:
            count = session.query(Record).filter(Record.project_id == project_id, Record.table == table["name"]).count()
            out.append({**table, "count": count})
        return out
    finally:
        db.Session.remove()


def save_tables(owner_id, project_id, tables):
    session = db.Session()
    try:
        row, wf = _project_workflow(session, owner_id, project_id)
        wf["tables"] = tables if isinstance(tables, list) else []
        normalized = editor.normalize_workflow(wf)
        row.workflow = db.dumps(normalized)
        row.updated_at = utcnow()
        session.commit()
        return normalized["tables"]
    finally:
        db.Session.remove()


def _table_meta(wf, table_name):
    table = next((t for t in wf.get("tables", []) if t.get("name") == table_name), None)
    if not table:
        raise NotFound(f"جدول «{table_name}» پیدا نشد.")
    return table


def _clean_record_data(table, data):
    data = data if isinstance(data, dict) else {}
    fields = {f["key"]: f for f in table.get("fields", [])}
    clean = {}
    for key, value in data.items():
        if key not in fields:
            continue
        ftype = fields[key].get("type", "text")
        if ftype == "number":
            if value in (None, ""):
                clean[key] = None
            else:
                num = to_number(value, 0)
                clean[key] = int(num) if float(num).is_integer() else num
        elif ftype == "boolean":
            clean[key] = is_truthy(value)
        else:
            clean[key] = "" if value is None else str(value)[:4000]
    return clean


def list_table_records(owner_id, project_id, table_name, search="", sort="created_at", order="desc",
                       limit=50, offset=0, filters=None):
    session = db.Session()
    try:
        _, wf = _project_workflow(session, owner_id, project_id)
        _table_meta(wf, table_name)
        rows = (session.query(Record).filter(Record.project_id == project_id, Record.table == table_name).all())
        records = [{"id": r.id, "data": db.loads(r.data, {}) or {}, "created_by": r.created_by,
                    "created_at": _iso(r.created_at), "updated_at": _iso(r.updated_at)} for r in rows]
    finally:
        db.Session.remove()
    page, total = db.filter_records(records, filters=filters or {}, search=search, sort=sort or "created_at",
                                    order=order, limit=min(max(int(limit or 50), 1), 200), offset=max(int(offset or 0), 0))
    return {"records": page, "total": total, "limit": limit, "offset": offset}


def create_table_record(owner_id, project_id, table_name, data):
    session = db.Session()
    try:
        row, wf = _project_workflow(session, owner_id, project_id)
        table = _table_meta(wf, table_name)
        count = session.query(Record).filter(Record.project_id == project_id, Record.table == table_name).count()
        if count >= config.MAX_RECORDS_PER_TABLE:
            raise StudioError("سقف رکوردهای این جدول پر شده است.")
        clean = _clean_record_data(table, data)
        now = utcnow()
        rec = Record(id=db.new_id(12), project_id=project_id, table=table_name, created_by="studio",
                     data=db.dumps(clean), created_at=now, updated_at=now)
        session.add(rec)
        session.commit()
        return {"id": rec.id, "data": clean, "created_by": "studio", "created_at": _iso(now), "updated_at": _iso(now)}
    finally:
        db.Session.remove()


def update_table_record(owner_id, project_id, table_name, record_id, data):
    session = db.Session()
    try:
        _, wf = _project_workflow(session, owner_id, project_id)
        table = _table_meta(wf, table_name)
        rec = session.get(Record, record_id)
        if not rec or rec.project_id != project_id or rec.table != table_name:
            raise NotFound("رکورد پیدا نشد.")
        merged = dict(db.loads(rec.data, {}) or {})
        merged.update(_clean_record_data(table, data))
        rec.data = db.dumps(merged)
        rec.updated_at = utcnow()
        session.commit()
        return {"id": rec.id, "data": merged, "created_by": rec.created_by,
                "created_at": _iso(rec.created_at), "updated_at": _iso(rec.updated_at)}
    finally:
        db.Session.remove()


def delete_table_record(owner_id, project_id, table_name, record_id):
    session = db.Session()
    try:
        _owned_project(session, owner_id, project_id)
        rec = session.get(Record, record_id)
        if not rec or rec.project_id != project_id or rec.table != table_name:
            raise NotFound("رکورد پیدا نشد.")
        session.delete(rec)
        session.commit()
        return {"deleted": True}
    finally:
        db.Session.remove()


# ======================= گزارش‌ها =======================
def list_logs(owner_id, project_id, limit=80):
    session = db.Session()
    try:
        _owned_project(session, owner_id, project_id)
        rows = db.mongo.get().logs.find({"project_id": project_id}).sort("created_at", -1).limit(
            min(max(int(limit or 80), 1), 300))
        return [{"id": r["_id"], "level": r["level"], "message": r["message"], "data": db.loads(r["data"], {}) or {},
                 "created_at": _iso(r["created_at"])} for r in rows]
    finally:
        db.Session.remove()


def project_owner(project_id):
    session = db.Session()
    try:
        row = session.get(Project, project_id)
        return row.owner_id if row else ""
    finally:
        db.Session.remove()
