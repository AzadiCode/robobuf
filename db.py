"""دسترسی به دیتابیس، رمزنگاری توکن، گزارش و ابزارهای JSON."""
import json
import logging
import uuid

from cryptography.fernet import Fernet, InvalidToken

import config
import mongo
import mdb
from mdb import IntegrityError
from pymongo.errors import DuplicateKeyError
from models import Base, utcnow

log = logging.getLogger("studio.db")



def init(database_url=None):
    """اتصال و ساخت ایندکس‌های یکتا."""
    mongo.get()
    mdb.create_indexes()
    Session.remove()


Session = mdb.Scoped()


def new_id(n=12):
    return uuid.uuid4().hex[:n]


def loads(raw, default=None):
    if raw is None or raw == "":
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def dumps(value):
    return json.dumps(value, ensure_ascii=False, default=str)


# --- رمزنگاری توکن ربات ---

def encrypt(plain):
    if not plain:
        return ""
    return Fernet(config.fernet_key()).encrypt(plain.encode("utf-8")).decode("utf-8")


def decrypt(cipher):
    if not cipher:
        return ""
    try:
        return Fernet(config.fernet_key()).decrypt(cipher.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        log.error("رمزگشایی توکن ناموفق بود (SECRET_KEY تغییر کرده؟)")
        return ""


# --- گزارش رویداد ---

def log_event(project_id, level, message, data=None):
    try:
        mongo.get().logs.insert_one({"_id": new_id(16), "project_id": project_id, "level": level,
                                     "message": str(message)[:2000], "data": dumps(data or {}),
                                     "created_at": utcnow()})
    except Exception:
        log.warning("ثبت گزارش ناموفق بود")


# --- متغیرهای سراسری/workflow برای موتور ---

def get_workflow_vars(project_id):
    return {r["key"]: loads(r["value"]) for r in mongo.get().workflow_vars.find({"project_id": project_id})}


def set_workflow_var(project_id, key, value):
    mongo.get().workflow_vars.update_one(
        {"_id": f"{project_id}:{key}"},
        {"$set": {"project_id": project_id, "key": key, "value": dumps(value)}}, upsert=True)


def get_global_vars():
    return {r["_id"]: loads(r["value"]) for r in mongo.get().global_vars.find({})}


def set_global_var(key, value):
    mongo.get().global_vars.update_one({"_id": key}, {"$set": {"value": dumps(value)}}, upsert=True)


def filter_records(records, filters=None, search="", sort="created_at", order="desc", limit=50, offset=0):
    """فیلتر/جست‌وجو/مرتب‌سازی/صفحه‌بندی روی فهرست رکوردها (مشترک بین Runtime و شبیه‌ساز)."""
    from expr import stringify

    items = list(records or [])
    for key, expected in (filters or {}).items():
        exp = stringify(expected).strip().lower()
        items = [r for r in items if stringify((r.get("data") or {}).get(key, "")).strip().lower() == exp]
    needle = str(search or "").strip().lower()
    if needle:
        def matches(rec):
            data = rec.get("data") or {}
            return needle in stringify(data).lower() or needle in str(rec.get("id", "")).lower()
        items = [r for r in items if matches(r)]

    def sort_key(rec):
        if sort in ("created_at", "updated_at", "id") and sort in rec:
            return stringify(rec.get(sort))
        value = (rec.get("data") or {}).get(sort)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return (0, float(value))
        try:
            return (0, float(stringify(value)))
        except ValueError:
            return (1, stringify(value).lower())

    try:
        items.sort(key=sort_key, reverse=(order != "asc"))
    except TypeError:
        items.sort(key=lambda r: stringify(sort_key(r)[1]), reverse=(order != "asc"))
    total = len(items)
    page = items[max(0, offset): max(0, offset) + max(1, limit)]
    return page, total


def healthcheck():
    try:
        mongo.get().logs.find_one({"_id": "health"})
        return True
    except Exception:
        return False
