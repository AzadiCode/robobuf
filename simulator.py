"""شبیه‌ساز: اجرای Workflow با IO مجازی؛ هیچ پیام واقعی به تلگرام فرستاده نمی‌شود."""
import copy
import datetime as dt
import time

import config
import db
import editor
from engine import run_workflow
from expr import stringify
from models import FlowRun, utcnow
from node_schemas import ConfigError
from validator import validate

SIM_CHAT = "sim"
SIM_USER_ID = "1001"
MAX_TRANSCRIPT = 200


class SimIO:
    """IO مجازی شبیه‌ساز: پیام‌ها فقط در Transcript ثبت می‌شوند."""

    def __init__(self, project_id, workflow, user, transcript=None, snapshot=None):
        self.project_id = project_id
        self.workflow = workflow
        self.transcript = list(transcript or [])
        snap = snapshot or {}
        self.users = copy.deepcopy(snap.get("users") or {})
        self.records = copy.deepcopy(snap.get("records") or {})
        self.workflow_vars = copy.deepcopy(snap.get("workflow_vars") or {})
        self.tasks = set(snap.get("tasks") or [])
        self.message_seq = int(snap.get("message_seq") or 100)
        uid = stringify(user.get("id", SIM_USER_ID))
        if uid not in self.users:
            self.users[uid] = {
                "id": uid, "first_name": user.get("first_name", "کاربر آزمایشی"),
                "last_name": user.get("last_name", ""), "username": user.get("username", "test_user"),
                "tags": list(user.get("tags") or []), "status": "active", "is_admin": False,
                "blocked": False, "profile": {}, "state": {}, "_vars": {},
            }
        self.current_uid = uid
        self.record_seq = int(snap.get("record_seq") or 0)

    def snapshot(self):
        return {"users": self.users, "records": self.records, "workflow_vars": self.workflow_vars,
                "tasks": sorted(self.tasks), "message_seq": self.message_seq, "record_seq": self.record_seq}

    def _add(self, entry):
        entry["ts"] = time.time()
        self.transcript.append(entry)
        if len(self.transcript) > MAX_TRANSCRIPT:
            self.transcript = self.transcript[-MAX_TRANSCRIPT:]

    def _next_mid(self):
        self.message_seq += 1
        return self.message_seq

    # --- پیام‌رسانی ---
    async def send_message(self, chat_id, text, buttons=None, parse_mode="HTML", disable_preview=False,
                           reply_keyboard=None, resize=True, one_time=False):
        mid = self._next_mid()
        self._add({"role": "bot", "type": "message", "text": stringify(text), "buttons": buttons or None,
                   "reply_keyboard": reply_keyboard or None, "message_id": mid, "chat_id": stringify(chat_id),
                   "parse_mode": parse_mode})
        return {"message_id": mid}

    async def edit_message(self, chat_id, message_id, text, buttons=None, parse_mode="HTML"):
        if not reply_keyboard_safe(message_id):
            raise ConfigError("شناسه پیام برای ویرایش نامعتبر است.")
        self._add({"role": "bot", "type": "edit", "text": stringify(text), "buttons": buttons or None,
                   "message_id": to_int(message_id), "chat_id": stringify(chat_id)})
        return {"message_id": message_id}

    async def delete_message(self, chat_id, message_id):
        if not reply_keyboard_safe(message_id):
            raise ConfigError("شناسه پیام برای حذف نامعتبر است.")
        self._add({"role": "system", "type": "delete", "text": f"پیام {message_id} حذف شد.", "message_id": to_int(message_id)})
        return True

    async def forward_message(self, chat_id, from_chat_id, message_id):
        self._add({"role": "system", "type": "forward", "text": f"پیام {message_id} به چت {chat_id} هدایت شد."})
        return {"message_id": self._next_mid()}

    async def copy_message(self, chat_id, from_chat_id, message_id, caption=None):
        self._add({"role": "system", "type": "copy", "text": f"پیام {message_id} به چت {chat_id} کپی شد."})
        return {"message_id": self._next_mid()}

    async def send_media(self, chat_id, kind, media, caption="", buttons=None, parse_mode="HTML", extra=None):
        if not reply_keyboard_safe(media) and kind not in ("media_group", "invoice"):
            raise ConfigError("آدرس فایل رسانه نامعتبر است.")
        mid = self._next_mid()
        entry = {"role": "bot", "type": "media", "media_kind": kind, "media": media,
                 "text": stringify(caption), "buttons": buttons or None, "message_id": mid,
                 "chat_id": stringify(chat_id)}
        if extra:
            entry["extra"] = extra
        self._add(entry)
        return {"message_id": mid}

    async def answer_callback(self, callback_id, text="", show_alert=False):
        if text:
            self._add({"role": "system", "type": "callback_answer", "text": stringify(text)})
        return True

    async def pin_message(self, chat_id, message_id, disable_notification=False):
        self._add({"role": "system", "type": "pin", "text": f"پیام {message_id} سنجاق شد."})
        return True

    async def unpin_message(self, chat_id, message_id):
        self._add({"role": "system", "type": "unpin", "text": f"سنجاق پیام {message_id} برداشته شد."})
        return True

    async def delay(self, seconds, task_name=""):
        if task_name:
            self.tasks.add(task_name)
        self._add({"role": "system", "type": "delay",
                   "text": f"مکث {int(float(seconds))} ثانیه (در شبیه‌ساز بدون توقف)" +
                           (f" — کار «{task_name}» زمان‌بندی شد." if task_name else "")})
        return True

    async def cancel_task(self, name):
        if name in self.tasks:
            self.tasks.discard(name)
            self._add({"role": "system", "type": "cancel", "text": f"کار زمان‌بندی‌شده «{name}» لغو شد."})
            return True
        return False

    async def notify_admin(self, text, chat_ids=None, buttons=None):
        self._add({"role": "admin", "type": "message", "text": stringify(text), "buttons": buttons or None})
        return 1

    async def broadcast(self, text, recipients, buttons=None, parse_mode="HTML", rate=15):
        self._add({"role": "system", "type": "broadcast",
                   "text": f"پیام همگانی به {len(recipients)} کاربر ارسال می‌شود:\n{stringify(text)}",
                   "count": len(recipients)})
        return {"sent": len(recipients), "failed": 0}

    async def ai_complete(self, messages, temperature=0.7, max_tokens=800, json_mode=False):
        from ai_planner import chat_completion
        return await chat_completion(messages, temperature=temperature, max_tokens=max_tokens, json_mode=json_mode)

    # --- کاربران ---
    async def list_users(self):
        return [self._public_user(u) for u in self.users.values()]

    @staticmethod
    def _public_user(user):
        return {k: copy.deepcopy(v) for k, v in user.items() if k != "_vars"}

    async def get_user(self, uid):
        user = self.users.get(stringify(uid))
        return self._public_user(user) if user else None

    async def save_user(self, uid, patch=None):
        uid = stringify(uid)
        patch = patch or {}
        user = self.users.setdefault(uid, {
            "id": uid, "first_name": "کاربر", "last_name": "", "username": "", "tags": [],
            "status": "active", "is_admin": False, "blocked": False, "profile": {}, "state": {}, "_vars": {}})
        for key in ("first_name", "last_name", "username", "status", "is_admin", "blocked"):
            if key in patch:
                user[key] = patch[key]
        if "tags" in patch and isinstance(patch["tags"], list):
            user["tags"] = list(dict.fromkeys(str(t) for t in patch["tags"]))
        if isinstance(patch.get("profile"), dict):
            user.setdefault("profile", {}).update(patch["profile"])
        if isinstance(patch.get("state"), dict):
            user.setdefault("state", {}).update(patch["state"])
        return self._public_user(user)

    # --- رکوردها ---
    async def record_create(self, table, uid, data):
        table_def = next((t for t in self.workflow.get("tables", []) if t.get("name") == table), None)
        if not table_def:
            raise ConfigError(f"جدول «{table}» تعریف نشده است.")
        bucket = self.records.setdefault(table, {})
        if len(bucket) >= config.MAX_RECORDS_PER_TABLE:
            raise ConfigError(f"سقف رکوردهای جدول «{table}» پر شده است.")
        self.record_seq += 1
        rid = f"r{self.record_seq:04d}"
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        rec = {"id": rid, "table": table, "created_by": stringify(uid), "data": copy.deepcopy(data or {}),
               "created_at": now, "updated_at": now}
        bucket[rid] = rec
        return copy.deepcopy(rec)

    async def record_get(self, table, rid):
        rec = (self.records.get(table) or {}).get(rid)
        return copy.deepcopy(rec) if rec else None

    async def record_update(self, table, rid, patch):
        bucket = self.records.get(table) or {}
        rec = bucket.get(rid)
        if not rec:
            return None
        rec["data"].update(patch or {})
        rec["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        return copy.deepcopy(rec)

    async def record_delete(self, table, rid):
        bucket = self.records.get(table) or {}
        if rid in bucket:
            del bucket[rid]
            return True
        return False

    async def record_list(self, table, filters=None, search="", sort="created_at", order="desc", limit=50, offset=0):
        records = list((self.records.get(table) or {}).values())
        return db.filter_records(records, filters=filters, search=search, sort=sort, order=order,
                                 limit=limit, offset=offset)

    # --- متغیرها و گزارش ---
    async def load_vars(self):
        user = self.users.get(self.current_uid) or {}
        return {"user_vars": copy.deepcopy(user.get("_vars") or {}),
                "workflow_vars": copy.deepcopy(self.workflow_vars),
                "global_vars": copy.deepcopy(db.get_global_vars())}

    async def persist_var(self, scope, name, value):
        if scope == "user":
            user = self.users.setdefault(self.current_uid, {"id": self.current_uid, "_vars": {}})
            user.setdefault("_vars", {})[name] = value
        elif scope == "workflow":
            self.workflow_vars[name] = value
        elif scope == "global":
            pass  # شبیه‌ساز متغیرهای سراسری را در دیتابیس تغییر نمی‌دهد

    async def log(self, level, message):
        self._add({"role": "system", "type": "log", "level": level, "text": stringify(message)})


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def reply_keyboard_safe(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        return bool(value.strip())
    return False


def build_event(payload):
    """ساخت Event شبیه‌سازی از ورودی UI."""
    payload = payload or {}
    etype = str(payload.get("event_type") or "start")
    user_in = payload.get("user") or {}
    user = {"id": stringify(user_in.get("id") or SIM_USER_ID),
            "first_name": stringify(user_in.get("first_name") or "کاربر آزمایشی"),
            "last_name": stringify(user_in.get("last_name") or ""),
            "username": stringify(user_in.get("username") or "test_user"),
            "language_code": "fa"}
    chat_id = stringify(payload.get("chat_id") or user["id"])
    event = {"type": etype, "from": user, "chat_id": chat_id, "message_id": 5001}
    if etype == "start":
        event["text"] = "/start"
    elif etype == "command":
        command = stringify(payload.get("command") or "start").lstrip("/")
        args = stringify(payload.get("args") or "")
        event.update({"type": "command", "command": command, "text": f"/{command} {args}".strip()})
    elif etype == "message":
        event.update({"type": "message", "text": stringify(payload.get("text") or "سلام")})
        if payload.get("file_id"):
            event.update({"file_id": payload["file_id"], "file_type": payload.get("file_type") or "document",
                          "file_name": payload.get("file_name") or "sample.pdf"})
    elif etype == "callback":
        event.update({"type": "callback", "callback_data": stringify(payload.get("callback_data") or ""),
                      "callback_id": "sim-callback", "message_id": 5000})
    elif etype == "member_joined":
        event.update({"type": "member_joined", "new_user_id": user["id"], "new_first_name": user["first_name"],
                      "new_username": user["username"], "text": ""})
    elif etype == "member_left":
        event.update({"type": "member_left", "left_user_id": user["id"], "left_first_name": user["first_name"],
                      "text": ""})
    elif etype == "scheduled":
        event.update({"type": "scheduled", "run_time": time.time(), "text": ""})
    elif etype == "webhook":
        event.update({"type": "webhook", "payload": payload.get("payload") or {"test": True},
                      "body": db.dumps(payload.get("payload") or {"test": True}), "text": ""})
    return event, user


def _delete_sim_runs(session, project_id):
    session.query(FlowRun).filter(FlowRun.project_id == project_id, FlowRun.mode == "sim").delete()
    session.commit()


def simulate(project, workflow, payload):
    """اجرای شبیه‌سازی از ابتدا. project: آبجکت Project دیتابیس."""
    workflow = editor.normalize_workflow(workflow)
    session = db.Session()
    try:
        _delete_sim_runs(session, project.id)
        event, user = build_event(payload)
        run_id = "sim" + db.new_id(10)
        trigger_id = payload.get("trigger_node_id") if isinstance(payload, dict) else None
        if isinstance(payload, dict) and payload.get("node_id"):
            trigger_id = trigger_id or payload.get("node_id")
        if event.get("type") == "scheduled":
            candidates = [n for n in workflow.get("nodes", []) if n.get("type") == "scheduled"]
            target = next((n for n in candidates if n["id"] == trigger_id), candidates[0] if candidates else None)
            chat = stringify((payload or {}).get("chat_id") or ((target or {}).get("config") or {}).get("chat_id") or user["id"])
            event["chat_id"] = chat
            event["from"]["id"] = chat
            user["id"] = chat
            if target:
                trigger_id = trigger_id or target["id"]
        io = SimIO(project.id, workflow, user)
        result = None
        # ثبت پیام کاربر در Transcript
        io._add({"role": "user", "type": "message", "text": _event_text(event), "chat_id": stringify(event.get("chat_id"))})
        result = _run(workflow, io, event, user, project.id, run_id, trigger_id)
        diag = validate(workflow)
        if result.status in ("waiting", "paused"):
            _save_sim_run(session, project.id, run_id, result, io)
        else:
            _delete_sim_runs(session, project.id)
        return _response(result, io, diag)
    finally:
        db.Session.remove()


def _run(workflow, io, event, user, project_id, run_id, trigger_id=None, resume_checkpoint=None, input_data=None, state=None):
    import asyncio
    coro = run_workflow(workflow, io, event, user, project_id=project_id, run_id=run_id, state=state,
                        trigger_node_id=trigger_id, resume_checkpoint=resume_checkpoint, input_data=input_data)
    return _run_coro(coro)


def _run_coro(coro):
    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        # در محیط async (FastAPI) نباید اینجا باشیم؛ از simulate_async استفاده می‌شود
        raise RuntimeError("simulate باید در ترد جدا اجرا شود.")
    return asyncio.run(coro)


def _event_text(event):
    etype = event.get("type")
    if etype == "callback":
        return f"👆 کلیک دکمه: {event.get('callback_data', '')}"
    if etype == "start":
        return "/start"
    if etype == "scheduled":
        return "⏰ اجرای زمان‌بندی‌شده"
    if etype == "member_joined":
        return "👤 عضو جدید به گروه اضافه شد"
    if etype == "member_left":
        return "👋 عضو از گروه خارج شد"
    if etype == "webhook":
        return f"🌐 درخواست Webhook: {event.get('body', '')[:120]}"
    return stringify(event.get("text") or "پیام")


def _save_sim_run(session, project_id, run_id, result, io):
    cp = result.checkpoint or {}
    row = FlowRun(
        id=run_id, project_id=project_id, chat_id=SIM_CHAT, tg_user_id=stringify(io.current_uid),
        mode="sim", status=result.status,
        state=db.dumps({"checkpoint": cp, "sim": io.snapshot(), "transcript": io.transcript}),
        wait=db.dumps(result.wait) if result.wait else None,
        resume_at=dt.datetime.fromtimestamp(result.resume_at, tz=dt.timezone.utc) if result.resume_at else None,
        version_no=0, created_at=utcnow(), updated_at=utcnow())
    session.add(row)
    session.commit()


def _response(result, io, diag=None):
    payload = {
        "status": result.status, "transcript": io.transcript, "wait": result.wait,
        "error": result.error, "message": result.message, "steps": result.steps,
        "visited": result.visited, "vars": result.vars, "outputs": result.outputs,
        "diagnostics": diag or {"errors": [], "warnings": [], "ok": True},
        "sim_user": io._public_user(io.users.get(io.current_uid) or {}),
        "user_vars": copy.deepcopy((io.users.get(io.current_uid) or {}).get("_vars") or {}),
        "workflow_vars": copy.deepcopy(io.workflow_vars),
        "tables": {name: list(bucket.values()) for name, bucket in io.records.items()},
    }
    return payload


def resume_sim(project, workflow, input_payload):
    workflow = editor.normalize_workflow(workflow)
    payload = input_payload or {}
    session = db.Session()
    try:
        row = (session.query(FlowRun).filter(FlowRun.project_id == project.id, FlowRun.mode == "sim")
               .order_by(FlowRun.created_at.desc()).first())
        if not row:
            return {"error": "اجرای در انتظار شبیه‌سازی وجود ندارد. دوباره «اجرا» را بزنید.", "status": "idle",
                    "transcript": [], "diagnostics": validate(workflow)}
        wait = db.loads(row.wait, {}) or {}
        state = db.loads(row.state, {}) or {}
        checkpoint = state.get("checkpoint") or {}
        io = SimIO(project.id, workflow, checkpoint.get("user") or {"id": SIM_USER_ID},
                   transcript=state.get("transcript"), snapshot=state.get("sim"))
        io.current_uid = stringify(checkpoint.get("user", {}).get("id") or SIM_USER_ID)
        if payload.get("kind"):
            kind = payload["kind"]
        elif stringify(payload.get("callback_data", "")).strip() != "":
            kind = "callback"
        elif payload.get("file_id"):
            kind = "file"
        else:
            kind = "message"
        input_data = {"kind": kind, "text": stringify(payload.get("text", "")),
                      "data": stringify(payload.get("callback_data", "")),
                      "message_id": io.message_seq,
                      "file_id": stringify(payload.get("file_id", ""))}
        if kind == "photo":
            input_data["file_type"] = "photo"
        elif kind == "document":
            input_data["file_type"] = "document"
        elif kind == "video":
            input_data["file_type"] = "video"
        elif kind == "audio":
            input_data["file_type"] = "audio"
        display = stringify(payload.get("text") or payload.get("callback_data") or "📎 فایل")
        if kind == "callback":
            data = stringify(payload.get("callback_data", ""))
            label = ""
            for btn_row in (wait.get("buttons") or []):
                for btn in (btn_row if isinstance(btn_row, list) else [btn_row]):
                    if isinstance(btn, dict) and stringify(btn.get("value", "")) == data:
                        label = stringify(btn.get("text", ""))
            display = f"👆 {label or display}"
        io._add({"role": "user", "type": "message", "text": display})
        event = checkpoint.get("event") or {}
        user = checkpoint.get("user") or {"id": SIM_USER_ID, "first_name": "کاربر آزمایشی", "tags": [], "status": "active"}
        result = _run(workflow, io, event, user, project.id, row.id, resume_checkpoint=checkpoint, input_data=input_data)
        session.delete(row)
        session.commit()
        if result.status in ("waiting", "paused"):
            _save_sim_run(session, project.id, row.id, result, io)
        return _response(result, io, validate(workflow))
    finally:
        db.Session.remove()


def reset_sim(project):
    session = db.Session()
    try:
        _delete_sim_runs(session, project.id)
        return {"ok": True}
    finally:
        db.Session.remove()
