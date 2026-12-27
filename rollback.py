"""نسخه‌های منتشرشده و بازگشت امن به نسخه قبلی."""
import config
import db
import runtime
from models import Bot, Project, Version
from publisher import PublishError, _set_webhook


def list_versions(project_id):
    session = db.Session()
    try:
        bot = session.query(Bot).filter(Bot.project_id == project_id).first()
        active = bot.active_version if bot else 0
        rows = (session.query(Version).filter(Version.project_id == project_id)
                .order_by(Version.no.desc()).all())
        out = []
        for row in rows:
            wf = db.loads(row.workflow, {}) or {}
            out.append({
                "no": row.no, "note": row.note or "", "active": row.no == active,
                "created_at": row.created_at.isoformat() if row.created_at else "",
                "nodes": len(wf.get("nodes", [])), "edges": len(wf.get("edges", [])),
            })
        return out
    finally:
        db.Session.remove()


async def rollback(project_id, version_no):
    session = db.Session()
    try:
        project = session.get(Project, project_id)
        version = session.get(Version, f"{project_id}:{version_no}")
        bot_row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if not project:
            raise PublishError("پروژه پیدا نشد.")
        if not version:
            raise PublishError(f"نسخه {version_no} پیدا نشد.")
        if not bot_row:
            raise PublishError("رباتی به این پروژه وصل نیست.")
        bot_info = {"id": bot_row.id, "project_id": project_id, "token_enc": bot_row.token_enc,
                    "username": bot_row.username, "hid": bot_row.hid, "secret": bot_row.secret,
                    "active_version": bot_row.active_version}
        wf = db.loads(version.workflow, {}) or {}
        owner_id = project.owner_id
    finally:
        db.Session.remove()

    if config.BASE_URL:
        await _set_webhook(bot_info, wf)

    session = db.Session()
    try:
        bot_row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if bot_row:
            bot_row.active_version = int(version_no)
        session.commit()
    finally:
        db.Session.remove()
    runtime.sync_schedules(project_id, wf, enabled=True)
    db.log_event(project_id, "info", f"بازگشت به نسخه {version_no} انجام شد.", {"version": version_no})
    runtime.notify_owner(owner_id, f"↩️ ربات @{bot_info['username']} به نسخه {version_no} برگشت.")
    return {"active_version": int(version_no), "username": bot_info["username"]}
