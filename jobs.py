"""صف کار: Redis در Production و جدول Job دیتابیس به‌عنوان جایگزین توسعه/تست."""
import json
import logging
import time

import config
import db
from models import Job, utcnow

log = logging.getLogger("studio.jobs")

REDIS_KEY = "studio:jobs"
_redis = None
_redis_failed = False


def _redis_client():
    global _redis, _redis_failed
    if not config.REDIS_URL or _redis_failed:
        return None
    if _redis is None:
        try:
            import redis
            _redis = redis.Redis.from_url(config.REDIS_URL, decode_responses=True, socket_timeout=5)
            _redis.ping()
        except Exception as exc:  # اتصال ناموفق → جایگزین دیتابیس
            log.warning("اتصال Redis ناموفق بود؛ صف دیتابیس استفاده می‌شود: %s", exc.__class__.__name__)
            _redis_failed = True
            _redis = None
    return _redis


def reset_for_tests():
    global _redis, _redis_failed
    _redis = None
    _redis_failed = False


def enqueue(kind, payload, run_at=None):
    """افزودن کار به صف. خروجی: شناسه کار."""
    job_id = db.new_id(16)
    run_at = float(run_at) if run_at else time.time()
    body = db.dumps({"id": job_id, "kind": kind, "payload": payload, "run_at": run_at})
    client = _redis_client()
    if client is not None:
        try:
            client.zadd(REDIS_KEY, {body: run_at})
            return job_id
        except Exception as exc:
            log.warning("ثبت کار در Redis ناموفق بود: %s", exc.__class__.__name__)
    import datetime as dt
    session = db.Session()
    try:
        session.add(Job(id=job_id, kind=kind, payload=db.dumps(payload),
                        run_at=dt.datetime.fromtimestamp(run_at, tz=dt.timezone.utc), status="pending"))
        session.commit()
    finally:
        db.Session.remove()
    return job_id


def _decode(raw):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


def dequeue(limit=10):
    """برداشتن کارهای آماده اجرا. خروجی: [(job_id, kind, payload)]."""
    now = time.time()
    jobs = []
    client = _redis_client()
    if client is not None:
        try:
            items = client.zrangebyscore(REDIS_KEY, "-inf", now, start=0, num=limit)
            for raw in items:
                if client.zrem(REDIS_KEY, raw):
                    data = _decode(raw)
                    if data:
                        jobs.append((data["id"], data["kind"], data.get("payload") or {}))
            return jobs
        except Exception as exc:
            log.warning("خواندن صف Redis ناموفق بود: %s", exc.__class__.__name__)
    session = db.Session()
    try:
        rows = (session.query(Job).filter(Job.status == "pending", Job.run_at <= utcnow())
                .order_by(Job.run_at.asc()).limit(limit).all())
        for row in rows:
            updated = (session.query(Job).filter(Job.id == row.id, Job.status == "pending")
                       .update({"status": "running", "attempts": Job.attempts + 1}))
            session.commit()
            if updated:
                jobs.append((row.id, row.kind, db.loads(row.payload, {}) or {}))
        return jobs
    finally:
        db.Session.remove()


def finish(job_id, ok=True):
    session = db.Session()
    try:
        session.query(Job).filter(Job.id == job_id).update({"status": "done" if ok else "failed"})
        session.commit()
    finally:
        db.Session.remove()


def queue_depth():
    client = _redis_client()
    if client is not None:
        try:
            return int(client.zcard(REDIS_KEY))
        except Exception:
            pass
    session = db.Session()
    try:
        return int(session.query(Job).filter(Job.status == "pending").count())
    finally:
        db.Session.remove()
