"""Runtime ربات‌های منتشرشده: LiveIO، پردازش Update، ادامه اجرای منتظر و زمان‌بندی."""
import asyncio
import copy
import datetime as dt
import logging
import time

import config
import db
import jobs
import tg
from engine import PauseFlow, run_workflow
from expr import stringify
from models import Bot, EndUser, FlowRun, Record, Schedule, Version, utcnow
from node_executors import parse_parse_mode
from node_schemas import ConfigError
from validator import validate

log = logging.getLogger("studio.runtime")


# ======================= ابزارهای دیتابیس =======================
def _user_to_dict(row):
    if not row:
        return None
    return {
        "id": stringify(row.tg_id), "first_name": row.first_name or "", "last_name": row.last_name or "",
        "username": row.username or "", "tags": list(db.loads(row.tags, []) or []),
        "status": row.status or "active", "is_admin": bool(row.is_admin), "blocked": bool(row.blocked),
        "profile": dict(db.loads(row.profile, {}) or {}), "state": dict(db.loads(row.state, {}) or {}),
    }


def _record_to_dict(row):
    return {"id": row.id, "table": row.table, "created_by": row.created_by,
            "data": dict(db.loads(row.data, {}) or {}),
            "created_at": row.created_at.isoformat() if row.created_at else "",
            "updated_at": row.updated_at.isoformat() if row.updated_at else ""}


def _ensure_end_user(session, project_id, uid, event_from=None):
    uid = stringify(uid)
    row = session.get(EndUser, f"{project_id}:{uid}")
    if row is None:
        src = event_from or {}
        row = EndUser(id=f"{project_id}:{uid}", project_id=project_id, tg_id=uid,
                      username=src.get("username", "") or "", first_name=src.get("first_name", "") or "",
                      last_name=src.get("last_name", "") or "", tags="[]", status="active",
                      is_admin=False, blocked=False, profile="{}", state="{}", vars="{}",
                      created_at=utcnow(), last_seen=utcnow())
        session.add(row)
        session.flush()
    return row


def load_user_dict(project_id, uid, create=False, event_from=None):
    session = db.Session()
    try:
        row = session.get(EndUser, f"{project_id}:{stringify(uid)}")
        if row is None and create:
            row = _ensure_end_user(session, project_id, uid, event_from)
            session.commit()
        return _user_to_dict(row)
    finally:
        db.Session.remove()


def _get_bot_row(bot_id):
    session = db.Session()
    try:
        row = session.get(Bot, bot_id)
        if not row:
            return None
        return {"id": row.id, "project_id": row.project_id, "token_enc": row.token_enc,
                "username": row.username, "hid": row.hid, "secret": row.secret,
                "active_version": row.active_version}
    finally:
        db.Session.remove()


def _get_bot_by_project(project_id):
    session = db.Session()
    try:
        row = session.query(Bot).filter(Bot.project_id == project_id).first()
        if not row:
            return None
        return {"id": row.id, "project_id": row.project_id, "token_enc": row.token_enc,
                "username": row.username, "hid": row.hid, "secret": row.secret,
                "active_version": row.active_version}
    finally:
        db.Session.remove()


def _get_version(project_id, no):
    session = db.Session()
    try:
        row = session.get(Version, f"{project_id}:{no}")
        if not row:
            return None
        return {"no": row.no, "workflow": db.loads(row.workflow, {}) or {}, "note": row.note or ""}
    finally:
        db.Session.remove()


# ======================= LiveIO =======================
class LiveIO:
    """IO واقعی: Telegram Bot API + PostgreSQL."""

    def __init__(self, bot, project_id, workflow, event, user, run_id="", version_no=0, transcript=None):
        self.bot = bot
        self.project_id = project_id
        self.workflow = workflow
        self.event = event or {}
        self.user = user or {}
        self.run_id = run_id
        self.version_no = version_no
        self.transcript = list(transcript or [])
        self.chat_id = stringify(self.event.get("chat_id", ""))
        self.current_uid = stringify(self.user.get("id", ""))

    def _add(self, entry):
        entry["ts"] = time.time()
        self.transcript.append(entry)

    # --- پیام‌رسانی ---
    async def send_message(self, chat_id, text, buttons=None, parse_mode="HTML", disable_preview=False,
                           reply_keyboard=None, resize=True, one_time=False):
        markup = tg.build_reply_markup(buttons=buttons, reply_keyboard=reply_keyboard,
                                       resize=resize, one_time=one_time)
        res = await self.bot.send_message(chat_id, stringify(text), reply_markup=markup,
                                          parse_mode=parse_mode, disable_preview=disable_preview)
        mid = (res or {}).get("message_id")
        self._add({"role": "bot", "type": "message", "text": stringify(text), "buttons": buttons or None,
                   "reply_keyboard": reply_keyboard or None, "message_id": mid, "chat_id": stringify(chat_id)})
        return {"message_id": mid}

    async def edit_message(self, chat_id, message_id, text, buttons=None, parse_mode="HTML"):
        try:
            mid = int(message_id)
        except (TypeError, ValueError):
            raise ConfigError("شناسه پیام برای ویرایش نامعتبر است.")
        markup = tg.build_reply_markup(buttons=buttons)
        params = {"chat_id": chat_id, "message_id": mid, "text": stringify(text)[:4096],
                  "reply_markup": markup, "link_preview_options": {"is_disabled": True}}
        if parse_mode:
            params["parse_mode"] = parse_mode
        try:
            await self.bot.call("editMessageText", params)
        except tg.TelegramError as exc:
            if "not modified" not in str(exc).lower():
                raise
        self._add({"role": "bot", "type": "edit", "text": stringify(text), "buttons": buttons or None,
                   "message_id": mid, "chat_id": stringify(chat_id)})
        return {"message_id": mid}

    async def delete_message(self, chat_id, message_id):
        try:
            mid = int(message_id)
        except (TypeError, ValueError):
            raise ConfigError("شناسه پیام برای حذف نامعتبر است.")
        await self.bot.call("deleteMessage", {"chat_id": chat_id, "message_id": mid})
        self._add({"role": "system", "type": "delete", "text": f"پیام {mid} حذف شد."})
        return True

    async def forward_message(self, chat_id, from_chat_id, message_id):
        try:
            mid = int(message_id)
        except (TypeError, ValueError):
            raise ConfigError("شناسه پیام برای هدایت نامعتبر است.")
        res = await self.bot.call("forwardMessage", {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": mid})
        new_id = (res or {}).get("message_id")
        self._add({"role": "system", "type": "forward", "text": f"پیام {mid} هدایت شد.", "message_id": new_id})
        return {"message_id": new_id}

    async def copy_message(self, chat_id, from_chat_id, message_id, caption=None):
        try:
            mid = int(message_id)
        except (TypeError, ValueError):
            raise ConfigError("شناسه پیام برای کپی نامعتبر است.")
        params = {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": mid}
        if caption:
            params["caption"] = stringify(caption)[:1024]
        res = await self.bot.call("copyMessage", params)
        new_id = (res or {}).get("message_id")
        self._add({"role": "system", "type": "copy", "text": f"پیام {mid} کپی شد.", "message_id": new_id})
        return {"message_id": new_id}

    async def send_media(self, chat_id, kind, media, caption="", buttons=None, parse_mode="HTML", extra=None):
        extra = extra or {}
        markup = tg.build_reply_markup(buttons=buttons) if buttons else None
        caption = stringify(caption)[:1024]
        if kind in ("photo", "video", "document", "audio"):
            methods = {"photo": "sendPhoto", "video": "sendVideo", "document": "sendDocument", "audio": "sendAudio"}
            params = {kind: stringify(media), "caption": caption or None,
                      "link_preview_options": {"is_disabled": True}}
            res = await self.bot.send_media(methods[kind], chat_id, params, reply_markup=markup, parse_mode=parse_mode)
        elif kind == "media_group":
            media_type = extra.get("kind", "photo")
            items = []
            for i, item in enumerate(media if isinstance(media, list) else [media]):
                entry = {"type": media_type, "media": stringify(item)}
                if i == 0 and caption:
                    entry["caption"] = caption
                    if parse_mode:
                        entry["parse_mode"] = parse_mode
                items.append(entry)
            res = await self.bot.call("sendMediaGroup", {"chat_id": chat_id, "media": items})
            res = (res or [{}])[0]
        elif kind == "location":
            res = await self.bot.call("sendLocation", {"chat_id": chat_id, "latitude": extra.get("latitude"),
                                                       "longitude": extra.get("longitude")})
        elif kind == "contact":
            res = await self.bot.call("sendContact", {"chat_id": chat_id, "phone_number": extra.get("phone_number", ""),
                                                      "first_name": extra.get("first_name", ""),
                                                      "last_name": extra.get("last_name", "") or None})
        elif kind == "invoice":
            params = {"chat_id": chat_id, "title": extra.get("title", ""), "description": extra.get("description", ""),
                      "payload": extra.get("payload", ""), "currency": extra.get("currency", "XTR"),
                      "prices": extra.get("prices", [])}
            if extra.get("provider_token"):
                params["provider_token"] = extra["provider_token"]
            res = await self.bot.call("sendInvoice", params)
        else:
            raise ConfigError(f"نوع رسانه «{kind}» پشتیبانی نمی‌شود.")
        mid = (res or {}).get("message_id")
        entry = {"role": "bot", "type": "media", "media_kind": kind, "media": media, "text": caption,
                 "buttons": buttons or None, "message_id": mid, "chat_id": stringify(chat_id)}
        if extra:
            entry["extra"] = extra
        self._add(entry)
        return {"message_id": mid}

    async def answer_callback(self, callback_id, text="", show_alert=False):
        await self.bot.call("answerCallbackQuery", {"callback_query_id": callback_id,
                                                    "text": stringify(text)[:200] or None,
                                                    "show_alert": bool(show_alert)})
        if text:
            self._add({"role": "system", "type": "callback_answer", "text": stringify(text)})
        return True

    async def pin_message(self, chat_id, message_id, disable_notification=False):
        try:
            mid = int(message_id)
        except (TypeError, ValueError):
            raise ConfigError("شناسه پیام برای سنجاق نامعتبر است.")
        await self.bot.call("pinChatMessage", {"chat_id": chat_id, "message_id": mid,
                                               "disable_notification": bool(disable_notification)})
        self._add({"role": "system", "type": "pin", "text": f"پیام {mid} سنجاق شد."})
        return True

    async def unpin_message(self, chat_id, message_id):
        try:
            mid = int(message_id)
        except (TypeError, ValueError):
            raise ConfigError("شناسه پیام برای برداشتن سنجاق نامعتبر است.")
        await self.bot.call("unpinChatMessage", {"chat_id": chat_id, "message_id": mid})
        self._add({"role": "system", "type": "unpin", "text": f"سنجاق پیام {mid} برداشته شد."})
        return True

    async def delay(self, seconds, task_name=""):
        raise PauseFlow(time.time() + max(0.0, float(seconds)), task_name)

    async def cancel_task(self, name):
        session = db.Session()
        try:
            rows = (session.query(FlowRun).filter(
                FlowRun.project_id == self.project_id, FlowRun.chat_id == self.chat_id, FlowRun.mode == "live",
                FlowRun.status == "paused", FlowRun.task_name == name).all())
            for row in rows:
                row.status = "cancelled"
                row.updated_at = utcnow()
            session.commit()
            return bool(rows)
        finally:
            db.Session.remove()

    async def notify_admin(self, text, chat_ids=None, buttons=None):
        targets = []
        for cid in (chat_ids or []):
            if stringify(cid).strip():
                targets.append(stringify(cid).strip())
        for aid in config.ADMIN_IDS:
            targets.append(str(aid))
        session = db.Session()
        try:
            rows = session.query(EndUser).filter(EndUser.project_id == self.project_id, EndUser.is_admin == True).all()  # noqa: E712
            for row in rows:
                if not row.blocked:
                    targets.append(stringify(row.tg_id))
        finally:
            db.Session.remove()
        targets = list(dict.fromkeys(t for t in targets if t))
        markup = tg.build_reply_markup(buttons=buttons) if buttons else None
        sent = 0
        for target in targets:
            try:
                await self.bot.send_message(target, stringify(text), reply_markup=markup)
                sent += 1
            except Exception as exc:
                log.warning("notify_admin to %s failed: %s", target, exc.__class__.__name__)
        self._add({"role": "admin", "type": "message", "text": stringify(text), "buttons": buttons or None,
                   "count": sent})
        return sent

    async def broadcast(self, text, recipients, buttons=None, parse_mode="HTML", rate=15):
        markup = tg.build_reply_markup(buttons=buttons) if buttons else None
        sent, failed = 0, 0
        interval = 1.0 / max(1, int(rate or 1))
        for index, recipient in enumerate(recipients):
            try:
                await self.bot.send_message(recipient, stringify(text), reply_markup=markup, parse_mode=parse_mode)
                sent += 1
            except Exception:
                failed += 1
            if index + 1 < len(recipients):
                await asyncio.sleep(interval)
        self._add({"role": "system", "type": "broadcast",
                   "text": f"پیام همگانی: {sent} ارسال، {failed} ناموفق", "sent": sent, "failed": failed})
        return {"sent": sent, "failed": failed}

    async def ai_complete(self, messages, temperature=0.7, max_tokens=800, json_mode=False):
        from ai_planner import chat_completion
        return await chat_completion(messages, temperature=temperature, max_tokens=max_tokens, json_mode=json_mode)

    # --- کاربران ---
    async def list_users(self):
        session = db.Session()
        try:
            rows = session.query(EndUser).filter(EndUser.project_id == self.project_id).all()
            return [_user_to_dict(r) for r in rows]
        finally:
            db.Session.remove()

    async def get_user(self, uid):
        return load_user_dict(self.project_id, uid)

    async def save_user(self, uid, patch=None):
        patch = patch or {}
        session = db.Session()
        try:
            row = _ensure_end_user(session, self.project_id, uid)
            for key in ("first_name", "last_name", "username", "status"):
                if key in patch:
                    setattr(row, key, str(patch[key])[:256])
            for key in ("is_admin", "blocked"):
                if key in patch:
                    setattr(row, key, bool(patch[key]))
            if "tags" in patch and isinstance(patch["tags"], list):
                row.tags = db.dumps(list(dict.fromkeys(str(t) for t in patch["tags"])))
            if isinstance(patch.get("profile"), dict):
                merged = dict(db.loads(row.profile, {}) or {})
                merged.update(patch["profile"])
                row.profile = db.dumps(merged)
            if isinstance(patch.get("state"), dict):
                merged = dict(db.loads(row.state, {}) or {})
                merged.update(patch["state"])
                row.state = db.dumps(merged)
            row.last_seen = utcnow()
            session.commit()
            return _user_to_dict(row)
        finally:
            db.Session.remove()

    # --- رکوردها ---
    def _table_exists(self, table):
        return any(t.get("name") == table for t in self.workflow.get("tables", []))

    async def record_create(self, table, uid, data):
        if not self._table_exists(table):
            raise ConfigError(f"جدول «{table}» تعریف نشده است.")
        session = db.Session()
        try:
            count = session.query(Record).filter(Record.project_id == self.project_id, Record.table == table).count()
            if count >= config.MAX_RECORDS_PER_TABLE:
                raise ConfigError(f"سقف رکوردهای جدول «{table}» پر شده است.")
            now = utcnow()
            row = Record(id=db.new_id(12), project_id=self.project_id, table=table,
                         created_by=stringify(uid), data=db.dumps(data or {}), created_at=now, updated_at=now)
            session.add(row)
            session.commit()
            return _record_to_dict(row)
        finally:
            db.Session.remove()

    async def record_get(self, table, rid):
        session = db.Session()
        try:
            row = session.get(Record, rid)
            if not row or row.project_id != self.project_id or row.table != table:
                return None
            return _record_to_dict(row)
        finally:
            db.Session.remove()

    async def record_update(self, table, rid, patch):
        session = db.Session()
        try:
            row = session.get(Record, rid)
            if not row or row.project_id != self.project_id or row.table != table:
                return None
            data = dict(db.loads(row.data, {}) or {})
            data.update(patch or {})
            row.data = db.dumps(data)
            row.updated_at = utcnow()
            session.commit()
            return _record_to_dict(row)
        finally:
            db.Session.remove()

    async def record_delete(self, table, rid):
        session = db.Session()
        try:
            row = session.get(Record, rid)
            if not row or row.project_id != self.project_id or row.table != table:
                return False
            session.delete(row)
            session.commit()
            return True
        finally:
            db.Session.remove()

    async def record_list(self, table, filters=None, search="", sort="created_at", order="desc", limit=50, offset=0):
        session = db.Session()
        try:
            rows = session.query(Record).filter(Record.project_id == self.project_id, Record.table == table).all()
            records = [_record_to_dict(r) for r in rows]
        finally:
            db.Session.remove()
        return db.filter_records(records, filters=filters, search=search, sort=sort, order=order,
                                 limit=limit, offset=offset)

    # --- متغیرها و گزارش ---
    async def load_vars(self):
        session = db.Session()
        try:
            row = session.get(EndUser, f"{self.project_id}:{self.current_uid}")
            user_vars = dict(db.loads(row.vars, {}) or {}) if row else {}
        finally:
            db.Session.remove()
        return {"user_vars": user_vars, "workflow_vars": db.get_workflow_vars(self.project_id),
                "global_vars": db.get_global_vars()}

    async def persist_var(self, scope, name, value):
        if scope == "user":
            session = db.Session()
            try:
                row = _ensure_end_user(session, self.project_id, self.current_uid)
                data = dict(db.loads(row.vars, {}) or {})
                data[name] = value
                row.vars = db.dumps(data)
                session.commit()
            finally:
                db.Session.remove()
        elif scope == "workflow":
            db.set_workflow_var(self.project_id, name, value)
        elif scope == "global":
            db.set_global_var(name, value)

    async def log(self, level, message):
        db.log_event(self.project_id, level if level in ("info", "warn", "error") else "info",
                     stringify(message), {"user": self.current_uid, "run": self.run_id})
        self._add({"role": "system", "type": "log", "level": level, "text": stringify(message)})


# ======================= پردازش Update =======================
def _input_from_event(event):
    etype = event.get("type")
    if etype == "callback":
        return {"kind": "callback", "text": "", "data": stringify(event.get("callback_data", "")),
                "callback_id": event.get("callback_id", ""), "message_id": event.get("message_id")}
    if event.get("file_id"):
        return {"kind": "message", "text": stringify(event.get("text", "")),
                "message_id": event.get("message_id"), "file_id": event.get("file_id", ""),
                "file_type": event.get("file_type", "document"), "file_name": event.get("file_name", ""),
                "caption": stringify(event.get("text", ""))}
    return {"kind": "message", "text": stringify(event.get("text", "")), "message_id": event.get("message_id")}


def _save_run(run_id, project_id, chat_id, uid, mode, status, result, io, version_no, event=None):
    session = db.Session()
    try:
        row = session.get(FlowRun, run_id)
        if row is None:
            row = FlowRun(id=run_id, project_id=project_id, chat_id=stringify(chat_id), tg_user_id=stringify(uid),
                          mode=mode, version_no=version_no, created_at=utcnow())
            session.add(row)
        cp = result.checkpoint or {}
        if event is not None:
            cp["event"] = event
        if result.status == "paused":
            cp["wait"] = None
        state = {"checkpoint": cp}
        if result.status in ("waiting", "paused"):
            state["user"] = cp.get("user") or io.user
        row.status = status
        row.state = db.dumps(state)
        row.wait = db.dumps(result.wait) if result.wait else None
        row.resume_at = (dt.datetime.fromtimestamp(result.resume_at, tz=dt.timezone.utc)
                         if result.resume_at else None)
        row.task_name = (cp.get("task_name") or "") if result.status == "paused" else ""
        row.updated_at = utcnow()
        session.commit()
    finally:
        db.Session.remove()


def _delete_run(run_id):
    session = db.Session()
    try:
        row = session.get(FlowRun, run_id)
        if row:
            session.delete(row)
            session.commit()
    finally:
        db.Session.remove()


async def _after_run(project_id, run_id, version_no, result, io, chat_id, uid, event=None):
    if result.status == "waiting":
        _save_run(run_id, project_id, chat_id, uid, "live", "waiting", result, io, version_no, event)
    elif result.status == "paused":
        _save_run(run_id, project_id, chat_id, uid, "live", "paused", result, io, version_no, event)
        jobs.enqueue("resume_run", {"run_id": run_id}, run_at=result.resume_at)
    else:
        _delete_run(run_id)
        if result.status == "failed":
            db.log_event(project_id, "error", f"اجرای ربات ناموفق بود: {result.error}",
                         {"run": run_id, "chat": stringify(chat_id), "user": stringify(uid),
                          "version": version_no})


async def _active_context(project_id, version_no=None):
    """(bot_dict, version_no, workflow) نسخه فعال یا نسخه مشخص."""
    bot_info = _get_bot_by_project(project_id)
    if not bot_info:
        return None
    if version_no is None:
        version_no = bot_info.get("active_version") or 0
    if not version_no:
        return None
    version = _get_version(project_id, version_no)
    if not version:
        return None
    return bot_info, version_no, version["workflow"]


async def process_update(bot_id, update):
    """پردازش Update + پاسخ خودکار به CallbackQuery (تا دکمه در تلگرام معطل نماند)."""
    result = await _process_update(bot_id, update)
    try:
        cb = (update or {}).get("callback_query") or {}
        if cb.get("id"):
            bot_info = _get_bot_row(bot_id)
            token = db.decrypt(bot_info["token_enc"]) if bot_info else None
            if token:
                await tg.Bot(token).call("answerCallbackQuery", {"callback_query_id": cb["id"]})
    except Exception as exc:  # بهترین تلاش؛ خطای پاسخ کال‌بک اجرای اصلی را خراب نمی‌کند
        log.warning("answerCallbackQuery failed: %s", exc.__class__.__name__)
    return result


async def _process_update(bot_id, update):
    bot_info = _get_bot_row(bot_id)
    if not bot_info or not bot_info.get("active_version"):
        return {"skipped": "inactive"}
    token = db.decrypt(bot_info["token_enc"])
    if not token:
        return {"skipped": "token"}
    bot_api = tg.Bot(token)
    event = tg.parse_update(update)
    if not event:
        return {"skipped": "unsupported"}
    if event.get("type") == "pre_checkout":
        try:
            await bot_api.call("answerPreCheckoutQuery", {"pre_checkout_query_id": event.get("pre_checkout_id"), "ok": True})
        except tg.TelegramError as exc:
            log.warning("pre_checkout answer failed: %s", exc)
        return {"ok": True}
    chat_id = stringify(event.get("chat_id", ""))
    src = event.get("from") or {}
    uid = stringify(src.get("id", ""))
    if not chat_id or not uid:
        return {"skipped": "no_chat"}
    project_id = bot_info["project_id"]
    user = load_user_dict(project_id, uid, create=True, event_from=src)
    if user and user.get("blocked"):
        return {"skipped": "blocked"}
    # به‌روزرسانی اطلاعات پایه کاربر
    session = db.Session()
    try:
        row = _ensure_end_user(session, project_id, uid, src)
        if src.get("first_name"):
            row.first_name = src["first_name"][:256]
        if src.get("username"):
            row.username = src["username"][:128]
        if src.get("last_name"):
            row.last_name = src["last_name"][:256]
        row.last_seen = utcnow()
        session.commit()
        user = _user_to_dict(row)
    finally:
        db.Session.remove()

    # اجرای در انتظار؟
    session = db.Session()
    try:
        waiting = (session.query(FlowRun).filter(
            FlowRun.project_id == project_id, FlowRun.chat_id == chat_id, FlowRun.mode == "live",
            FlowRun.status == "waiting").order_by(FlowRun.updated_at.desc()).first())
        waiting_info = None
        if waiting:
            waiting_info = {"id": waiting.id, "wait": db.loads(waiting.wait, {}) or {},
                            "version_no": waiting.version_no}
    finally:
        db.Session.remove()
    if waiting_info:
        accept = waiting_info["wait"].get("accept", "any")
        etype = event.get("type")
        if etype == "callback":
            if accept in ("callback", "any"):
                return await resume_run(waiting_info["id"], _input_from_event(event))
            # منتظر پیام بود؛ کلیک دکمه نادیده گرفته نمی‌شود و روی Triggerها می‌رود
        else:
            if accept in ("message", "any"):
                return await resume_run(waiting_info["id"], _input_from_event(event))
            return {"skipped": "not_waiting_for_message"}

    ctx_info = await _active_context(project_id)
    if not ctx_info:
        return {"skipped": "no_active_version"}
    bot_info, version_no, workflow = ctx_info
    run_id = "run" + db.new_id(12)
    io = LiveIO(bot_api, project_id, workflow, event, user, run_id=run_id, version_no=version_no)
    result = await run_workflow(workflow, io, event, user, project_id=project_id, run_id=run_id, version_no=version_no)
    await _after_run(project_id, run_id, version_no, result, io, chat_id, uid, event)
    return {"status": result.status, "error": result.error}


async def resume_run(run_id, input_data=None):
    session = db.Session()
    try:
        row = session.get(FlowRun, run_id)
        if not row or row.status not in ("waiting", "paused"):
            return {"skipped": "not_waiting"}
        project_id, chat_id, uid = row.project_id, row.chat_id, row.tg_user_id
        version_no = row.version_no
        state = db.loads(row.state, {}) or {}
        mode = row.mode
    finally:
        db.Session.remove()
    ctx_info = await _active_context(project_id, version_no if mode == "live" else None)
    if not ctx_info and mode == "sim":
        project_id_sim = project_id
        bot_info = _get_bot_by_project(project_id_sim)
        version = _get_version(project_id_sim, version_no) if version_no else None
        if not bot_info or not version:
            return {"skipped": "no_context"}
        ctx_info = (bot_info, version_no, version["workflow"])
    if not ctx_info:
        _delete_run(run_id)
        return {"skipped": "no_context"}
    bot_info, active_no, workflow = ctx_info
    token = db.decrypt(bot_info["token_enc"])
    if not token:
        _delete_run(run_id)
        return {"skipped": "token"}
    checkpoint = state.get("checkpoint") or {}
    event = checkpoint.get("event") or {}
    user = load_user_dict(project_id, uid) or checkpoint.get("user") or tg.event_user(event)
    io = LiveIO(tg.Bot(token), project_id, workflow, event, user, run_id=run_id,
                version_no=version_no or active_no)
    _delete_run(run_id)
    result = await run_workflow(workflow, io, event, user, project_id=project_id, run_id=run_id,
                                resume_checkpoint=checkpoint, input_data=input_data,
                                version_no=version_no or active_no)
    await _after_run(project_id, run_id, version_no or active_no, result, io, chat_id, uid, event)
    return {"status": result.status, "error": result.error}


# ======================= زمان‌بندی =======================
def next_occurrence(cfg, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    kind = cfg.get("kind", "interval")
    if kind == "daily":
        try:
            hour, minute = [int(x) for x in str(cfg.get("time", "09:00")).split(":")]
        except ValueError:
            hour, minute = 9, 0
        target = now.replace(hour=min(max(hour, 0), 23), minute=min(max(minute, 0), 59), second=0, microsecond=0)
        if target <= now:
            target += dt.timedelta(days=1)
        return target
    try:
        minutes = max(1, int(float(cfg.get("interval_minutes", 60))))
    except (TypeError, ValueError):
        minutes = 60
    return now + dt.timedelta(minutes=minutes)


def sync_schedules(project_id, workflow, enabled=True):
    """همگام‌سازی زمان‌بندی‌ها با نسخه منتشرشده."""
    now = dt.datetime.now(dt.timezone.utc)
    session = db.Session()
    try:
        wanted = {}
        for node in workflow.get("nodes", []):
            if node.get("type") != "scheduled":
                continue
            cfg = node.get("config") or {}
            sid = f"{project_id}:{node['id']}"
            wanted[sid] = (node["id"], cfg)
        existing = {r.id: r for r in session.query(Schedule).filter(Schedule.project_id == project_id).all()}
        for sid, row in existing.items():
            if sid not in wanted:
                session.delete(row)
        for sid, (node_id, cfg) in wanted.items():
            row = existing.get(sid)
            if row is None:
                row = Schedule(id=sid, project_id=project_id, node_id=node_id)
                session.add(row)
            row.kind = cfg.get("kind", "interval")
            row.config = db.dumps({"kind": cfg.get("kind", "interval"),
                                   "interval_minutes": cfg.get("interval_minutes", 60),
                                   "time": cfg.get("time", "09:00"), "chat_id": cfg.get("chat_id", "")})
            row.enabled = bool(enabled)
            row.next_run_at = next_occurrence(cfg, now)
        session.commit()
    finally:
        db.Session.remove()


async def run_webhook(project_id, node_id, payload=None):
    """اجرای گره webhook با داده دریافتی از سرویس بیرونی."""
    ctx_info = await _active_context(project_id)
    if not ctx_info:
        return {"skipped": "inactive"}
    bot_info, version_no, workflow = ctx_info
    node = next((n for n in workflow.get("nodes", []) if n.get("id") == node_id and n.get("type") == "webhook"), None)
    if not node:
        return {"skipped": "no_trigger"}
    token = db.decrypt(bot_info["token_enc"])
    if not token:
        return {"skipped": "token"}
    payload = payload if isinstance(payload, (dict, list)) else {"value": payload}
    event = {"type": "webhook", "payload": payload, "body": db.dumps(payload), "chat_id": "",
             "from": {"id": "webhook", "first_name": "Webhook", "last_name": "", "username": ""},
             "message_id": None, "text": ""}
    user = {"id": "webhook", "first_name": "Webhook", "last_name": "", "username": "", "tags": [],
            "status": "active", "is_admin": False, "blocked": False, "profile": {}, "state": {}}
    run_id = "run" + db.new_id(12)
    io = LiveIO(tg.Bot(token), project_id, workflow, event, user, run_id=run_id, version_no=version_no)
    result = await run_workflow(workflow, io, event, user, project_id=project_id, run_id=run_id,
                                trigger_node_id=node_id, version_no=version_no)
    await _after_run(project_id, run_id, version_no, result, io, "webhook", "webhook", event)
    return {"status": result.status, "error": result.error}


async def run_scheduled(project_id, node_id):
    ctx_info = await _active_context(project_id)
    if not ctx_info:
        return {"skipped": "inactive"}
    bot_info, version_no, workflow = ctx_info
    node = next((n for n in workflow.get("nodes", []) if n.get("id") == node_id and n.get("type") == "scheduled"), None)
    if not node:
        return {"skipped": "no_trigger"}
    cfg = node.get("config") or {}
    chat_id = stringify(cfg.get("chat_id", "")).strip()
    if not chat_id:
        return {"skipped": "no_chat_id"}
    token = db.decrypt(bot_info["token_enc"])
    if not token:
        return {"skipped": "token"}
    event = {"type": "scheduled", "run_time": time.time(), "chat_id": chat_id,
             "from": {"id": chat_id, "first_name": "زمان‌بندی", "last_name": "", "username": ""},
             "message_id": None, "text": ""}
    user = load_user_dict(project_id, chat_id, create=True, event_from=event["from"])
    if user and user.get("blocked"):
        return {"skipped": "blocked"}
    run_id = "run" + db.new_id(12)
    io = LiveIO(tg.Bot(token), project_id, workflow, event, user, run_id=run_id, version_no=version_no)
    result = await run_workflow(workflow, io, event, user, project_id=project_id, run_id=run_id,
                                trigger_node_id=node_id, version_no=version_no)
    await _after_run(project_id, run_id, version_no, result, io, chat_id, chat_id, event)
    return {"status": result.status, "error": result.error}


def process_schedules():
    now = dt.datetime.now(dt.timezone.utc)
    session = db.Session()
    due = []
    try:
        rows = session.query(Schedule).filter(Schedule.enabled == True, Schedule.next_run_at <= now).all()  # noqa: E712
        for row in rows:
            cfg = db.loads(row.config, {}) or {}
            row.next_run_at = next_occurrence(cfg, now)
            due.append((row.project_id, row.node_id))
        session.commit()
    finally:
        db.Session.remove()
    for project_id, node_id in due:
        jobs.enqueue("run_scheduled", {"project_id": project_id, "node_id": node_id})
    return len(due)


# ======================= Live Test (ارسال واقعی به چت مشخص) =======================
async def live_test(project, workflow, payload):
    bot_info = _get_bot_by_project(project.id)
    if not bot_info:
        raise ConfigError("برای تست زنده ابتدا توکن ربات را وصل کنید.")
    token = db.decrypt(bot_info["token_enc"])
    if not token:
        raise ConfigError("توکن ربات قابل خواندن نیست؛ دوباره توکن را وصل کنید.")
    from simulator import build_event
    payload = dict(payload or {})
    target_chat = stringify(payload.get("chat_id", "")).strip()
    if not target_chat:
        raise ConfigError("شناسه چت مقصد برای تست زنده را وارد کنید.")
    event, user_stub = build_event(payload)
    event["chat_id"] = target_chat
    if event.get("type") == "scheduled":
        event["from"] = {"id": target_chat, "first_name": "تست زنده", "last_name": "", "username": ""}
    uid = stringify(event["from"].get("id") or target_chat)
    user = load_user_dict(project.id, uid, create=True, event_from=event["from"]) or user_stub
    run_id = "live" + db.new_id(10)
    io = LiveIO(tg.Bot(token), project.id, workflow, event, user, run_id=run_id)
    result = await run_workflow(workflow, io, event, user, project_id=project.id, run_id=run_id)
    return {"status": result.status, "transcript": io.transcript, "wait": result.wait,
            "error": result.error, "steps": result.steps, "visited": result.visited, "vars": result.vars,
            "note": "پیام‌ها واقعاً به تلگرام ارسال شدند." if result.status != "waiting" else
                    "پیام‌ها ارسال شدند؛ برای ادامه انتظار ورودی، ربات را منتشر کنید تا پاسخ کاربر دریافت شود."}


# ======================= ربات همراه استودیو =======================
async def studio_bot_update(update):
    if not config.STUDIO_BOT_TOKEN:
        return {"skipped": "no_studio_bot"}
    event = tg.parse_update(update)
    if not event:
        return {"skipped": "unsupported"}
    bot_api = tg.Bot(config.STUDIO_BOT_TOKEN)
    src = event.get("from") or {}
    text = stringify(event.get("text", "")).strip()
    try:
        if text.startswith("/id"):
            await bot_api.send_message(src.get("id"), f"🆔 شناسه تلگرام شما: <code>{src.get('id')}</code>")
            return {"ok": True}
        # Open the configured Main Mini App through a Telegram deep link so
        # mode=compact is honored. A regular inline web_app button cannot request
        # Main Mini App compact mode.
        bot_info = await bot_api.get_me()
        bot_username = stringify((bot_info or {}).get("username", "")).lstrip("@")
        open_url = f"https://t.me/{bot_username}?startapp&mode=compact" if bot_username else ""
        markup = None
        if open_url:
            markup = {"inline_keyboard": [[{"text": "🚀 باز کردن استودیو", "url": open_url}]]}
        await bot_api.send_message(
            src.get("id"),
            "سلام 👋\nبه <b>Telegram Bot Studio</b> خوش آمدید.\n"
            "از دکمه زیر استودیو را باز کنید و بدون کد ربات تلگرام بسازید.",
            reply_markup=markup)
    except tg.TelegramError as exc:
        log.warning("studio bot send failed: %s", exc)
    return {"ok": True}


def notify_owner(owner_id, text):
    """اعلان متنی از طرف ربات همراه (در صورت تنظیم STUDIO_BOT_TOKEN)."""
    if not config.STUDIO_BOT_TOKEN or not stringify(owner_id).lstrip("-").isdigit():
        return
    async def _send():
        try:
            await tg.Bot(config.STUDIO_BOT_TOKEN).send_message(owner_id, text)
        except Exception as exc:
            log.warning("notify_owner failed: %s", exc.__class__.__name__)
    try:
        asyncio.get_running_loop().create_task(_send())
    except RuntimeError:
        try:
            asyncio.run(_send())
        except Exception:
            pass


# ======================= پردازش کارهای صف =======================
async def process_job(kind, payload):
    payload = payload or {}
    if kind == "run_update":
        return await process_update(payload.get("bot_id"), payload.get("update") or {})
    if kind == "resume_input":
        return await resume_run(payload.get("run_id"), payload.get("input"))
    if kind == "resume_run":
        return await resume_run(payload.get("run_id"), None)
    if kind == "run_scheduled":
        return await run_scheduled(payload.get("project_id"), payload.get("node_id"))
    if kind == "run_webhook":
        return await run_webhook(payload.get("project_id"), payload.get("node_id"), payload.get("payload"))
    if kind == "studio_update":
        return await studio_bot_update(payload.get("update") or {})
    log.warning("نوع کار ناشناخته: %s", kind)
    return {"skipped": "unknown_job"}
