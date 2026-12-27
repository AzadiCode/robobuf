"""اتصال ربات، انتشار نسخه، تنظیم Webhook و فرمان‌ها، توقف ربات."""
import logging
import re
import secrets

import config
import db
import editor
import runtime
import tg
from models import Bot, Project, Version, utcnow
from validator import validate

log = logging.getLogger("studio.publisher")

TOKEN_RE = re.compile(r"^\d{6,}:[A-Za-z0-9_-]{20,}$")


class PublishError(Exception):
    pass


async def connect_bot(project_id, token):
    token = str(token or "").strip()
    if not TOKEN_RE.match(token):
        raise PublishError("قالب توکن ربات نامعتبر است. توکن را از BotFather کامل کپی کنید.")
    bot_api = tg.Bot(token)
    try:
        me = await bot_api.get_me()
    except tg.TelegramError as exc:
        raise PublishError(str(exc))
    if not me or not me.get("is_bot"):
        raise PublishError("این توکن متعلق به یک ربات تلگرام نیست.")
    username = str(me.get("username", ""))
    session = db.Session()
    try:
        other = session.query(Bot).filter(Bot.username == username).first()
        existing = session.query(Bot).filter(Bot.project_id == project_id).first()
        if other and other.project_id != project_id:
            raise PublishError(f"ربات @{username} به پروژه دیگری وصل است.")
        if existing:
            existing.token_enc = db.encrypt(token)
            existing.username = username
            session.commit()
        else:
            session.add(Bot(id=db.new_id(12), project_id=project_id, token_enc=db.encrypt(token),
                            username=username, hid=secrets.token_urlsafe(18),
                            secret=secrets.token_urlsafe(32), active_version=0, created_at=utcnow()))
            session.commit()
        active = existing.active_version if existing else 0
    finally:
        db.Session.remove()
    db.log_event(project_id, "info", f"ربات @{username} وصل شد.")
    return {"username": username, "bot_id": str(me.get("id", "")), "active_version": active}


def bot_status(project_id):
    info = runtime._get_bot_by_project(project_id)
    if not info:
        return {"connected": False}
    session = db.Session()
    try:
        project = session.get(Project, project_id)
        active_version = info.get("active_version") or 0
        active_note = ""
        if active_version:
            ver = session.get(Version, f"{project_id}:{active_version}")
            active_note = ver.note if ver else ""
        return {"connected": True, "username": info.get("username", ""), "active_version": active_version,
                "active_note": active_note, "owner_id": project.owner_id if project else ""}
    finally:
        db.Session.remove()


def build_webhooks(project_id, workflow):
    """ساخت آدرس Webhook ورودی برای گره‌های webhook و تولید کلید محرمانه در صورت نیاز."""
    base = config.BASE_URL
    changed = False
    items = []
    for node in workflow.get("nodes", []):
        if node.get("type") != "webhook":
            continue
        cfg = node.setdefault("config", {})
        if not cfg.get("secret"):
            cfg["secret"] = secrets.token_urlsafe(16)
            changed = True
        items.append({
            "node_id": node["id"], "title": node.get("title") or "وب‌هوک ورودی",
            "url": f"{base}/webhook/in/{project_id}/{node['id']}" if base else "",
            "secret": cfg["secret"],
        })
    return items, changed


async def _set_webhook(bot_info, workflow):
    if not config.BASE_URL:
        raise PublishError("متغیر BASE_URL تنظیم نشده است؛ برای تنظیم Webhook آدرس عمومی سرویس لازم است.")
    token = db.decrypt(bot_info["token_enc"])
    if not token:
        raise PublishError("توکن ربات قابل خواندن نیست؛ دوباره توکن را وصل کنید.")
    bot_api = tg.Bot(token)
    try:
        await bot_api.call("setWebhook", {
            "url": f"{config.BASE_URL}/webhook/telegram/{bot_info['hid']}",
            "secret_token": bot_info["secret"],
            "allowed_updates": ["message", "callback_query", "pre_checkout_query"],
            "drop_pending_updates": False,
        })
    except tg.TelegramError as exc:
        raise PublishError(f"تنظیم Webhook ناموفق بود: {exc}")
    commands, seen = [], set()
    for node in workflow.get("nodes", []):
        if node.get("type") == "command":
            cmd = str((node.get("config") or {}).get("command", "")).strip().lstrip("/").lower()
            if cmd and cmd not in seen and re.fullmatch(r"[a-z0-9_]{1,32}", cmd):
                seen.add(cmd)
                desc = str((node.get("config") or {}).get("description") or cmd)[:256]
                commands.append({"command": cmd, "description": desc})
    try:
        if commands:
            await bot_api.call("setMyCommands", {"commands": commands[:100]})
        else:
            await bot_api.call("deleteMyCommands", {})
    except tg.TelegramError as exc:
        log.warning("setMyCommands failed: %s", exc)
    return bot_api


async def publish(project_id, workflow=None, note=""):
    """اعتبارسنجی، ذخیره نسخه جدید و فعال‌سازی آن."""
    session = db.Session()
    try:
        project = session.get(Project, project_id)
        if not project:
            raise PublishError("پروژه پیدا نشد.")
        wf = editor.normalize_workflow(workflow if workflow is not None else (db.loads(project.workflow, {}) or {}))
        check = validate(wf)
        if check["errors"]:
            first = "؛ ".join(e["message"] for e in check["errors"][:3])
            raise PublishError(f"انتشار متوقف شد: {len(check['errors'])} خطا در اعتبارسنجی وجود دارد. {first}")
        bot_row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if not bot_row:
            raise PublishError("ابتدا توکن ربات تلگرام را وصل کنید.")
        bot_info = {"id": bot_row.id, "project_id": project_id, "token_enc": bot_row.token_enc,
                    "username": bot_row.username, "hid": bot_row.hid, "secret": bot_row.secret,
                    "active_version": bot_row.active_version}
        webhooks, changed = build_webhooks(project_id, wf)
        project.workflow = db.dumps(wf)
        project.updated_at = utcnow()
        last = session.query(Version).filter(Version.project_id == project_id).order_by(Version.no.desc()).first()
        version_no = (last.no + 1) if last else 1
        version = Version(id=f"{project_id}:{version_no}", project_id=project_id, no=version_no,
                          workflow=db.dumps(wf), note=str(note or "")[:300], created_at=utcnow())
        session.add(version)
        session.commit()
    finally:
        db.Session.remove()

    try:
        await _set_webhook(bot_info, wf)
    except PublishError:
        _delete_version(project_id, version_no)
        raise

    session = db.Session()
    try:
        bot_row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if bot_row:
            bot_row.active_version = version_no
        old = (session.query(Version).filter(Version.project_id == project_id)
               .order_by(Version.no.desc()).offset(config.MAX_VERSIONS).all())
        for row in old:
            session.delete(row)
        session.commit()
        owner_id = (session.get(Project, project_id).owner_id if session.get(Project, project_id) else "")
    finally:
        db.Session.remove()
    runtime.sync_schedules(project_id, wf, enabled=True)
    db.log_event(project_id, "info", f"نسخه {version_no} منتشر شد.", {"version": version_no})
    runtime.notify_owner(owner_id, f"✅ ربات @{bot_info['username']} منتشر شد (نسخه {version_no}).")
    return {"version": version_no, "username": bot_info["username"],
            "webhooks": [{"node_id": w["node_id"], "title": w["title"], "url": w["url"], "secret": w["secret"]}
                         for w in webhooks]}


def _delete_version(project_id, version_no):
    session = db.Session()
    try:
        row = session.get(Version, f"{project_id}:{version_no}")
        if row:
            session.delete(row)
            session.commit()
    finally:
        db.Session.remove()


async def stop_bot(project_id):
    bot_info = runtime._get_bot_by_project(project_id)
    if not bot_info:
        raise PublishError("رباتی به این پروژه وصل نیست.")
    token = db.decrypt(bot_info["token_enc"])
    if token and config.BASE_URL:
        try:
            await tg.Bot(token).call("deleteWebhook", {"drop_pending_updates": True})
        except tg.TelegramError as exc:
            log.warning("deleteWebhook failed: %s", exc)
    session = db.Session()
    try:
        row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if row:
            row.active_version = 0
        session.commit()
    finally:
        db.Session.remove()
    runtime.sync_schedules(project_id, {"nodes": []}, enabled=False)
    db.log_event(project_id, "info", "ربات متوقف شد.")
    return {"stopped": True}


async def disconnect_bot(project_id):
    bot_info = runtime._get_bot_by_project(project_id)
    if not bot_info:
        return {"disconnected": True}
    try:
        await stop_bot(project_id)
    except PublishError:
        pass
    session = db.Session()
    try:
        row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if row:
            session.delete(row)
        session.commit()
    finally:
        db.Session.remove()
    db.log_event(project_id, "info", "اتصال ربات قطع شد.")
    return {"disconnected": True}
