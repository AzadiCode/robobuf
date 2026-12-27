"""مدل‌های داده (PostgreSQL در Production، SQLite در توسعه)."""
import datetime as dt



from mdb import (Boolean, Column, DateTime, DeclarativeBase, Float, ForeignKey, Index, Integer, JSON, String,
                 Text, UniqueConstraint)


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(String(64), primary_key=True)  # telegram user id
    username = Column(String(128), default="")
    first_name = Column(String(256), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Project(Base):
    __tablename__ = "projects"
    id = Column(String(32), primary_key=True)
    owner_id = Column(String(64), index=True)
    name = Column(String(160), default="پروژه بدون نام")
    description = Column(Text, default="")
    workflow = Column(Text, default="{}")  # JSON: nodes, edges, subflows
    var_defs = Column(Text, default="[]")  # JSON: [{name, type, scope, default}]
    tables = Column(Text, default="[]")  # JSON: [{name, label, fields:[{key,label,type}]}]
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow)


class Bot(Base):
    __tablename__ = "bots"
    id = Column(String(32), primary_key=True)
    project_id = Column(String(32), ForeignKey("projects.id"), unique=True, index=True)
    token_enc = Column(Text)
    username = Column(String(128), default="")
    hid = Column(String(64), unique=True)  # شناسه تصادفی مسیر Webhook
    secret = Column(String(128))  # X-Telegram-Bot-Api-Secret-Token
    active_version = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Version(Base):
    __tablename__ = "versions"
    id = Column(String(48), primary_key=True)
    project_id = Column(String(32), ForeignKey("projects.id"), index=True)
    no = Column(Integer)
    workflow = Column(Text)
    var_defs = Column(Text, default="[]")
    tables = Column(Text, default="[]")
    note = Column(String(300), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("project_id", "no", name="uq_version_no"),)


class FlowRun(Base):
    """اجرای در انتظار (پیام کاربر، مکث زمان‌دار یا شبیه‌ساز)."""
    __tablename__ = "flow_runs"
    id = Column(String(40), primary_key=True)
    project_id = Column(String(32), index=True)
    chat_id = Column(String(64))
    tg_user_id = Column(String(64), default="")
    mode = Column(String(16), default="live")  # live | sim
    status = Column(String(16), default="waiting")  # waiting | paused | done | failed
    state = Column(Text, default="{}")
    wait = Column(Text)  # JSON توصیف انتظار
    resume_at = Column(DateTime(timezone=True))
    task_name = Column(String(128), default="")
    version_no = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (Index("ix_run_lookup", "project_id", "chat_id", "mode"),)


class EndUser(Base):
    __tablename__ = "end_users"
    id = Column(String(48), primary_key=True)  # project_id:tg_id
    project_id = Column(String(32), index=True)
    tg_id = Column(String(64))
    username = Column(String(128), default="")
    first_name = Column(String(256), default="")
    last_name = Column(String(256), default="")
    tags = Column(Text, default="[]")
    status = Column(String(64), default="active")
    is_admin = Column(Boolean, default=False)
    blocked = Column(Boolean, default=False)
    profile = Column(Text, default="{}")
    state = Column(Text, default="{}")
    vars = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    last_seen = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("project_id", "tg_id", name="uq_enduser"),)


class Record(Base):
    __tablename__ = "records"
    id = Column(String(32), primary_key=True)
    project_id = Column(String(32), index=True)
    table = Column(String(64), index=True)
    created_by = Column(String(64), default="")
    data = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow)


class UpdateLog(Base):
    __tablename__ = "telegram_updates"
    id = Column(String(64), primary_key=True)  # bot_id:update_id
    bot_id = Column(String(32), index=True)
    received_at = Column(DateTime(timezone=True), default=utcnow)


class AIProposal(Base):
    __tablename__ = "ai_proposals"
    id = Column(String(32), primary_key=True)
    project_id = Column(String(32), index=True)
    user_id = Column(String(64))
    mode = Column(String(16), default="build")
    request = Column(Text, default="")
    message = Column(Text, default="")
    questions = Column(Text, default="[]")
    operations = Column(Text, default="[]")
    diff = Column(Text, default="{}")
    base_updated_at = Column(String(64), default="")
    status = Column(String(16), default="pending")  # pending | applied | rejected
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Schedule(Base):
    __tablename__ = "schedules"
    id = Column(String(48), primary_key=True)  # project_id:node_id
    project_id = Column(String(32), index=True)
    node_id = Column(String(32))
    kind = Column(String(16), default="interval")
    config = Column(Text, default="{}")
    next_run_at = Column(DateTime(timezone=True))
    enabled = Column(Boolean, default=True)


class Job(Base):
    """صف پشتیبان زمانی که Redis تنظیم نشده باشد (توسعه/تست)."""
    __tablename__ = "jobs"
    id = Column(String(40), primary_key=True)
    kind = Column(String(32), index=True)
    payload = Column(Text, default="{}")
    run_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    status = Column(String(16), default="pending", index=True)
    attempts = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow)
