"""نقطه ورود FastAPI: API استودیو، Webhookها و سرو فایل‌های Mini App."""
import asyncio
import contextlib
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager

from mdb import IntegrityError

import ai_copilot
import ai_planner
from web import (App, FileResponse, HTMLResponse, HTTPException, JSONResponse, Request,
                 run_in_threadpool)
import hashlib
import tg
import config
import db
import editor
import jobs
import publisher
import rollback
import runtime
import simulator
import studio
import templates
import worker
from models import Bot, Project, UpdateLog, Version, utcnow
from node_registry import public_catalog
from node_schemas import ConfigError

log = logging.getLogger("studio.app")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def studio_secret():
    return hashlib.sha256(f"studio:{config.SECRET_KEY}:{config.STUDIO_BOT_TOKEN}".encode()).hexdigest()[:40]


async def register_studio_webhook():
    """بدون این ثبت، ربات استودیو /start را دریافت نمی‌کند."""
    if not (config.STUDIO_BOT_TOKEN and config.BASE_URL.startswith("https://")):
        return
    try:
        await tg.Bot(config.STUDIO_BOT_TOKEN).call("setWebhook", {
            "url": f"{config.BASE_URL}/webhook/studio", "secret_token": studio_secret(),
            "allowed_updates": ["message", "callback_query"]})
        log.info("Studio webhook registered.")
    except Exception as exc:
        log.error("ثبت Webhook استودیو ناموفق بود: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_app):
    missing = config.missing_env()
    if missing:
        raise RuntimeError("متغیرهای محیطی ضروری تنظیم نشده‌اند: " + ", ".join(missing))
    db.init()
    await register_studio_webhook()
    stop_event, task = None, None
    if config.INLINE_WORKER and not os.getenv("DISABLE_INLINE_WORKER"):
        stop_event = asyncio.Event()
        task = asyncio.create_task(worker.loop_forever(stop_event))
        log.info("Inline worker started (development).")
    try:
        yield
    finally:
        if stop_event is not None:
            stop_event.set()
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


app = App(title="Telegram Bot Studio", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
if config.DEBUG:
    app.add_middleware(None, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ======================= خطاها =======================
@app.exception_handler(studio.StudioError)
async def _studio_error(_request, exc):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.exception_handler(ConfigError)
async def _config_error(_request, exc):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(publisher.PublishError)
async def _publish_error(_request, exc):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


def current_user(request: Request):
    return studio.resolve_user(request.headers)


async def read_body(request: Request):
    raw = await request.body()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="بدنه درخواست باید JSON معتبر باشد.")
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="بدنه درخواست باید یک شیء JSON باشد.")
    return data


def owned_row(owner_id, project_id):
    session = db.Session()
    try:
        row = session.get(Project, project_id)
        if not row:
            raise studio.NotFound("پروژه پیدا نشد.")
        if row.owner_id != owner_id:
            raise studio.Denied("به این پروژه دسترسی ندارید.")
        return row
    finally:
        db.Session.remove()


def project_with_workflow(owner_id, project_id):
    row = owned_row(owner_id, project_id)
    wf = editor.normalize_workflow(db.loads(row.workflow, {}) or {})
    return row, wf


# ======================= سلامت و احراز هویت =======================
@app.get("/api/health")
async def health():
    return {"ok": True, "db": db.healthcheck(), "ai": ai_planner.ai_configured(),
            "env": config.ENV, "missing_env": config.missing_env(), "queue": jobs.queue_depth()}


@app.get("/api/auth/me")
async def me(request: Request):
    user = current_user(request)
    return {**user, "ai_configured": ai_planner.ai_configured(), "base_url": config.BASE_URL,
            "dev_auth": config.DEV_AUTH, "env": config.ENV}


@app.get("/api/catalog")
async def catalog(request: Request):
    current_user(request)
    return public_catalog()


@app.get("/api/templates")
async def list_templates(request: Request):
    current_user(request)
    return {"templates": templates.public_templates()}


# ======================= پروژه‌ها =======================
@app.get("/api/projects")
async def projects_list(request: Request):
    user = current_user(request)
    return {"projects": studio.list_projects(user["id"])}


@app.post("/api/projects")
async def projects_create(request: Request):
    user = current_user(request)
    payload = await read_body(request)
    project = studio.create_project(user["id"], name=payload.get("name"),
                                    template_id=payload.get("template_id"),
                                    workflow=payload.get("workflow"))
    return {"project": project}


@app.get("/api/projects/{pid}")
async def project_get(pid: str, request: Request):
    user = current_user(request)
    project = studio.get_project(user["id"], pid)
    project["bot"] = publisher.bot_status(pid)
    project["validation"] = studio.validate_workflow(project["workflow"])
    return {"project": project}


@app.put("/api/projects/{pid}")
async def project_save(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    project = studio.save_project(user["id"], pid, payload)
    project["validation"] = studio.validate_workflow(project["workflow"])
    return {"project": project}


@app.delete("/api/projects/{pid}")
async def project_delete(pid: str, request: Request):
    user = current_user(request)
    studio.get_project(user["id"], pid)
    with contextlib.suppress(Exception):
        await publisher.disconnect_bot(pid)
    return studio.delete_project(user["id"], pid)


@app.post("/api/projects/{pid}/validate")
async def project_validate(pid: str, request: Request):
    user = current_user(request)
    owned_row(user["id"], pid)
    payload = await read_body(request)
    wf = payload.get("workflow")
    if wf is None:
        _, wf = project_with_workflow(user["id"], pid)
    return studio.validate_workflow(wf)


# ======================= شبیه‌ساز و پیش‌نمایش =======================
@app.post("/api/projects/{pid}/simulate")
async def project_simulate(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    row, wf = project_with_workflow(user["id"], pid)
    result = await run_in_threadpool(simulator.simulate, row, wf, payload)
    return result


@app.post("/api/projects/{pid}/simulate/resume")
async def project_simulate_resume(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    row, wf = project_with_workflow(user["id"], pid)
    result = await run_in_threadpool(simulator.resume_sim, row, wf, payload)
    return result


@app.post("/api/projects/{pid}/simulate/reset")
async def project_simulate_reset(pid: str, request: Request):
    user = current_user(request)
    row, _ = project_with_workflow(user["id"], pid)
    return simulator.reset_sim(row)


@app.post("/api/projects/{pid}/live-test")
async def project_live_test(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    row, wf = project_with_workflow(user["id"], pid)
    check = studio.validate_workflow(wf)
    if check["errors"]:
        raise ConfigError("قبل از تست زنده، خطاهای اعتبارسنجی را برطرف کنید: " + check["errors"][0]["message"])
    return await runtime.live_test(row, wf, payload)


# ======================= ربات، انتشار، نسخه‌ها =======================
@app.get("/api/projects/{pid}/bot")
async def bot_get(pid: str, request: Request):
    user = current_user(request)
    studio.get_project(user["id"], pid)
    return publisher.bot_status(pid)


@app.post("/api/projects/{pid}/bot")
async def bot_connect(pid: str, request: Request):
    user = current_user(request)
    studio.get_project(user["id"], pid)
    payload = await read_body(request)
    info = await publisher.connect_bot(pid, payload.get("token", ""))
    return {**info, **publisher.bot_status(pid)}


@app.delete("/api/projects/{pid}/bot")
async def bot_disconnect(pid: str, request: Request):
    user = current_user(request)
    studio.get_project(user["id"], pid)
    return await publisher.disconnect_bot(pid)


@app.post("/api/projects/{pid}/stop")
async def bot_stop(pid: str, request: Request):
    user = current_user(request)
    studio.get_project(user["id"], pid)
    return await publisher.stop_bot(pid)


@app.post("/api/projects/{pid}/publish")
async def project_publish(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    studio.get_project(user["id"], pid)
    result = await publisher.publish(pid, None, payload.get("note", ""))
    return {**result, "bot": publisher.bot_status(pid), "versions": rollback.list_versions(pid)}


@app.get("/api/projects/{pid}/versions")
async def project_versions(pid: str, request: Request):
    user = current_user(request)
    studio.get_project(user["id"], pid)
    return {"versions": rollback.list_versions(pid), "bot": publisher.bot_status(pid)}


@app.post("/api/projects/{pid}/rollback")
async def project_rollback(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    studio.get_project(user["id"], pid)
    try:
        version_no = int(payload.get("version", 0))
    except (TypeError, ValueError):
        raise ConfigError("شماره نسخه نامعتبر است.")
    result = await rollback.rollback(pid, version_no)
    return {**result, "versions": rollback.list_versions(pid)}


# ======================= Data Studio =======================
@app.get("/api/projects/{pid}/tables")
async def tables_list(pid: str, request: Request):
    user = current_user(request)
    return {"tables": studio.tables_with_counts(user["id"], pid)}


@app.put("/api/projects/{pid}/tables")
async def tables_save(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    tables = studio.save_tables(user["id"], pid, payload.get("tables", []))
    return {"tables": studio.tables_with_counts(user["id"], pid), "saved": tables}


@app.get("/api/projects/{pid}/data/{table}")
async def data_list(pid: str, table: str, request: Request):
    user = current_user(request)
    q = request.query_params
    filters = {}
    if q.get("filter_key"):
        filters[q["filter_key"]] = q.get("filter_value", "")
    return studio.list_table_records(
        user["id"], pid, table, search=q.get("search", ""), sort=q.get("sort", "created_at"),
        order=q.get("order", "desc"), limit=int(q.get("limit", "50") or 50),
        offset=int(q.get("offset", "0") or 0), filters=filters)


@app.post("/api/projects/{pid}/data/{table}")
async def data_create(pid: str, table: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    return {"record": studio.create_table_record(user["id"], pid, table, payload.get("data", payload))}


@app.put("/api/projects/{pid}/data/{table}/{rid}")
async def data_update(pid: str, table: str, rid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    return {"record": studio.update_table_record(user["id"], pid, table, rid, payload.get("data", payload))}


@app.delete("/api/projects/{pid}/data/{table}/{rid}")
async def data_delete(pid: str, table: str, rid: str, request: Request):
    user = current_user(request)
    return studio.delete_table_record(user["id"], pid, table, rid)


# ======================= گزارش‌ها و Copilot =======================
@app.get("/api/projects/{pid}/logs")
async def logs_list(pid: str, request: Request):
    user = current_user(request)
    return {"logs": studio.list_logs(user["id"], pid, int(request.query_params.get("limit", "80") or 80))}


@app.post("/api/projects/{pid}/copilot")
async def copilot_chat(pid: str, request: Request):
    user = current_user(request)
    payload = await read_body(request)
    row = owned_row(user["id"], pid)
    return await ai_copilot.propose(user["id"], row, payload.get("request", ""), payload.get("mode", "build"))


@app.get("/api/projects/{pid}/copilot/proposals")
async def copilot_history(pid: str, request: Request):
    user = current_user(request)
    return {"proposals": ai_copilot.list_proposals(user["id"], pid)}


@app.post("/api/copilot/proposals/{proposal_id}/apply")
async def copilot_apply(proposal_id: str, request: Request):
    user = current_user(request)
    return ai_copilot.apply_proposal(user["id"], proposal_id)


@app.post("/api/copilot/proposals/{proposal_id}/reject")
async def copilot_reject(proposal_id: str, request: Request):
    user = current_user(request)
    return ai_copilot.reject_proposal(user["id"], proposal_id)


# ======================= Webhookها =======================
@app.post("/webhook/telegram/{hid}")
async def telegram_webhook(hid: str, request: Request):
    session = db.Session()
    try:
        bot = session.query(Bot).filter(Bot.hid == hid).first()
        if not bot:
            raise HTTPException(status_code=404, detail="not found")
        secret = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not bot.secret or not hmac.compare_digest(secret, bot.secret):
            raise HTTPException(status_code=403, detail="forbidden")
        try:
            update = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="bad update")
        if not isinstance(update, dict):
            raise HTTPException(status_code=400, detail="bad update")
        update_id = update.get("update_id")
        if update_id is not None:
            key = f"{bot.id}:{update_id}"
            if session.get(UpdateLog, key):
                return {"ok": True, "duplicate": True}
            session.add(UpdateLog(id=key, bot_id=bot.id, received_at=utcnow()))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                return {"ok": True, "duplicate": True}
            if update_id % 50 == 0:
                session.query(UpdateLog).filter(UpdateLog.received_at < utcnow()).delete(synchronize_session=False)
                session.commit()
        bot_id = bot.id
    finally:
        db.Session.remove()
    jobs.enqueue("run_update", {"bot_id": bot_id, "update": update})
    return {"ok": True}


@app.post("/webhook/studio")
async def studio_webhook(request: Request):
    if not config.STUDIO_BOT_TOKEN:
        raise HTTPException(status_code=404, detail="studio bot is not configured")
    given = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not hmac.compare_digest(given.encode(), studio_secret().encode()):
        raise HTTPException(status_code=403, detail="forbidden")
    try:
        update = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="bad update")
    if isinstance(update, dict):
        jobs.enqueue("studio_update", {"update": update})
    return {"ok": True}


@app.post("/webhook/in/{pid}/{node_id}")
async def incoming_webhook(pid: str, node_id: str, request: Request):
    secret = request.headers.get("x-webhook-secret") or request.query_params.get("secret") or ""
    session = db.Session()
    try:
        bot = session.query(Bot).filter(Bot.project_id == pid).first()
        if not bot or not bot.active_version:
            raise HTTPException(status_code=404, detail="robot is not active")
        version = session.get(Version, f"{pid}:{bot.active_version}")
        if not version:
            raise HTTPException(status_code=404, detail="active version not found")
        wf = db.loads(version.workflow, {}) or {}
    finally:
        db.Session.remove()
    node = next((n for n in wf.get("nodes", []) if n.get("id") == node_id and n.get("type") == "webhook"), None)
    if not node:
        raise HTTPException(status_code=404, detail="webhook trigger not found")
    expected = str((node.get("config") or {}).get("secret") or "")
    if not expected or not hmac.compare_digest(str(secret), expected):
        raise HTTPException(status_code=403, detail="invalid secret")
    raw = await request.body()
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {"text": raw.decode("utf-8", "replace")[:10000]}
    jobs.enqueue("run_webhook", {"project_id": pid, "node_id": node_id, "payload": payload})
    return {"ok": True}


# ======================= سرو Mini App =======================
@app.get("/api/healthz")
async def healthz():
    return {"ok": True}


# رابط ساخته‌شده در ریشه است؛ فقط همین سه فایل سرو می‌شوند (نه سورس‌ها).
def _ui(name):
    async def serve():
        return FileResponse(os.path.join(BASE_DIR, name), headers={"Cache-Control": "no-cache"})
    return serve


# "/" و "/v7" رابط جدید (استودیوی نمونه)؛ "/classic" رابط کلاسیک React.
for _path, _file in (("/", "v7.html"), ("/v7", "v7.html"), ("/classic", "ui.html"),
                     ("/ui.js", "ui.js"), ("/ui.css", "ui.css")):
    app.get(_path, include_in_schema=False)(_ui(_file))
