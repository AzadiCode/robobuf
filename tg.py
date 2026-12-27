"""کلاینت Bot API تلگرام (async) و ساخت ReplyMarkup."""
import html
import logging

import httpx

import config

log = logging.getLogger("studio.tg")


class TelegramError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def esc(text):
    return html.escape(str(text or ""), quote=False)


def build_reply_markup(buttons=None, reply_keyboard=None, resize=True, one_time=False):
    if reply_keyboard:
        keyboard = [[{"text": str(cell)} for cell in row] for row in reply_keyboard if row]
        if not keyboard:
            return None
        return {"keyboard": keyboard, "resize_keyboard": bool(resize), "one_time_keyboard": bool(one_time)}
    if buttons:
        rows = []
        for row in buttons:
            crow = []
            for btn in row if isinstance(row, list) else [row]:
                if not isinstance(btn, dict) or not btn.get("text"):
                    continue
                if btn.get("action") == "url":
                    crow.append({"text": str(btn["text"])[:128], "url": str(btn.get("value", ""))})
                else:
                    crow.append({"text": str(btn["text"])[:128],
                                 "callback_data": str(btn.get("value", ""))[:64] or "noop"})
            if crow:
                rows.append(crow)
        return {"inline_keyboard": rows} if rows else None
    return None


class Bot:
    def __init__(self, token):
        self.token = token

    async def call(self, method, params=None, timeout=30):
        url = f"{config.TG_API}/bot{self.token}/{method}"
        payload = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise TelegramError(f"ارتباط با تلگرام برقرار نشد: {exc.__class__.__name__}")
        try:
            data = resp.json()
        except ValueError:
            raise TelegramError(f"پاسخ نامعتبر از تلگرام (HTTP {resp.status_code})")
        if not data.get("ok"):
            desc = data.get("description") or f"HTTP {resp.status_code}"
            code = data.get("error_code")
            if code == 401:
                desc = "توکن ربات نامعتبر است."
            elif code == 403:
                desc = "ربات دسترسی لازم را ندارد یا کاربر ربات را بلاک کرده است."
            elif code == 429:
                retry = (data.get("parameters") or {}).get("retry_after")
                desc = f"محدودیت نرخ تلگرام؛ لطفاً {retry or 'چند'} ثانیه بعد دوباره تلاش کنید."
            raise TelegramError(desc, code)
        return data.get("result")

    async def get_me(self):
        return await self.call("getMe")

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode="HTML", disable_preview=False):
        params = {"chat_id": chat_id, "text": text[:4096] if text else "-",
                  "link_preview_options": {"is_disabled": True} if disable_preview else None}
        if parse_mode:
            params["parse_mode"] = parse_mode
        if reply_markup:
            params["reply_markup"] = reply_markup
        return await self.call("sendMessage", params)

    async def send_media(self, method, chat_id, params, reply_markup=None, parse_mode=None):
        payload = {"chat_id": chat_id}
        payload.update(params)
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return await self.call(method, payload)


def parse_update(update):
    """تبدیل Update تلگرام به Event داخلی موتور."""
    if not isinstance(update, dict):
        return None
    from_user = {}
    chat_id = None
    event = {}
    if "message" in update and isinstance(update["message"], dict):
        msg = update["message"]
        from_user = msg.get("from") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        text = msg.get("text") or msg.get("caption") or ""
        event = {"type": "message", "text": text, "message_id": msg.get("message_id"),
                 "chat_id": chat_id, "from": from_user, "message": msg}
        if msg.get("new_chat_members"):
            members = msg["new_chat_members"]
            first = members[0] if members else {}
            event.update({"type": "member_joined", "new_user_id": first.get("id"),
                          "new_first_name": first.get("first_name", ""),
                          "new_username": first.get("username", "")})
        elif msg.get("left_chat_member"):
            left = msg["left_chat_member"]
            event.update({"type": "member_left", "left_user_id": left.get("id"),
                          "left_first_name": left.get("first_name", "")})
        elif msg.get("successful_payment"):
            event["payment"] = msg["successful_payment"]
            event["type"] = "message"
        elif (msg.get("chat") or {}).get("type") == "private" and text.startswith("/"):
            first = text.split()[0]
            command = first[1:].split("@")[0].lower()
            if command == "start":
                event["type"] = "start"
                event["command"] = "start"
            else:
                event["type"] = "command"
                event["command"] = command
        else:
            for kind in ("photo", "document", "video", "audio"):
                if msg.get(kind):
                    payload = msg[kind]
                    if isinstance(payload, list) and payload:
                        payload = payload[-1]
                    if isinstance(payload, dict):
                        event["file_id"] = payload.get("file_id", "")
                        event["file_type"] = kind
                        event["file_name"] = payload.get("file_name", "")
                    break
    elif "callback_query" in update and isinstance(update["callback_query"], dict):
        cb = update["callback_query"]
        from_user = cb.get("from") or {}
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        event = {"type": "callback", "callback_data": cb.get("data", ""), "callback_id": cb.get("id", ""),
                 "message_id": msg.get("message_id"), "chat_id": chat_id, "from": from_user, "message": msg}
    elif "pre_checkout_query" in update:
        pc = update["pre_checkout_query"]
        event = {"type": "pre_checkout", "pre_checkout_id": pc.get("id"), "from": pc.get("from") or {},
                 "payload": pc.get("invoice_payload", "")}
    else:
        return None

    from_user = event.get("from") or from_user or {}
    event["from"] = {
        "id": from_user.get("id", ""), "first_name": from_user.get("first_name", ""),
        "last_name": from_user.get("last_name", ""), "username": from_user.get("username", ""),
        "language_code": from_user.get("language_code", ""),
    }
    event["tg_update_id"] = update.get("update_id")
    return event


def event_user(event):
    src = event.get("from") or {}
    return {"id": str(src.get("id", "") or "0"), "first_name": src.get("first_name", ""),
            "last_name": src.get("last_name", ""), "username": src.get("username", ""),
            "tags": [], "status": "active", "is_admin": False, "blocked": False,
            "profile": {}, "state": {}}
