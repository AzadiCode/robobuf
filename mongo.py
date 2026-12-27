"""اتصال MongoDB؛ بدون MONGO_URI دیتابیس موقت (حافظه). مهاجرت مرحله‌ای از SQL."""
import os

_db = None


def get():
    global _db
    if _db is None:
        uri = os.getenv("MONGO_URI", "").strip()
        if uri:
            from pymongo import MongoClient
            _db = MongoClient(uri, serverSelectionTimeoutMS=8000, tz_aware=True)[os.getenv("DB_NAME", "bot_studio")]
        else:
            import memory_db
            _db = memory_db.Database()
        _db.logs.create_index([("project_id", 1), ("created_at", -1)])
    return _db
