"""Executors واقعی همه Nodeها. منطق تلگرام/دیتابیس از طریق ctx.io انجام می‌شود."""
import datetime as dt
import json
import re

import config
from engine import JumpTo, PauseFlow, ReturnFrom, StopFlow
from expr import compare_values, evaluate_conditions, is_truthy, stringify, to_number
from node_schemas import ConfigError

# ======================= ابزارهای مشترک =======================


def need(cfg, key, label):
    value = cfg.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ConfigError(f"فیلد «{label}» الزامی است.")
    return value


def parse_kv(value):
    """فیلد keyvalue → دیکشنری. ورودی: [{key, value}] یا dict."""
    result = {}
    if isinstance(value, dict):
        return {str(k).strip(): v for k, v in value.items() if str(k).strip()}
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            key = stringify(item.get("key", "")).strip()
            if key:
                result[key] = item.get("value")
    return result


def get_buttons(cfg):
    """نرمال‌سازی دکمه‌ها به ساختار [[{text, action, value}]]."""
    raw = cfg.get("buttons") or []
    rows = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                rows.append([item])
            elif isinstance(item, list):
                rows.append([b for b in item if isinstance(b, dict)])
    clean = []
    for row in rows:
        crow = []
        for btn in row:
            text = stringify(btn.get("text", "")).strip()
            if not text:
                continue
            action = stringify(btn.get("action", "callback") or "callback").strip().lower()
            if action not in ("callback", "url"):
                action = "callback"
            value = stringify(btn.get("value", ""))
            crow.append({"text": text[:128], "action": action, "value": value})
        if crow:
            clean.append(crow)
    return clean


def reply_keyboard_rows(cfg):
    raw = cfg.get("buttons") or []
    rows = []
    if isinstance(raw, list):
        for row in raw:
            if isinstance(row, str):
                row = [x.strip() for x in re.split(r"[,،|]", row) if x.strip()]
            if isinstance(row, list):
                clean = [stringify(x).strip()[:64] for x in row if stringify(x).strip()]
                if clean:
                    rows.append(clean)
    return rows


def parse_list_value(value):
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, dict):
        return list(value.values())
    if value is None:
        return []
    text = stringify(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return parsed
        except ValueError:
            pass
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) == 1 and ("\n" not in text) and ("," in text or "،" in text):
        return [part.strip() for part in re.split(r"[,،]", lines[0]) if part.strip()]
    return lines


def parse_parse_mode(value):
    value = stringify(value or "html").strip().lower()
    return "HTML" if value in ("html", "htm") else None


def parse_datetime(value):
    """تبدیل متن/عدد/تاریخ به datetime با منطقه UTC."""
    if isinstance(value, dt.datetime):
        return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return dt.datetime.fromtimestamp(float(value), tz=dt.timezone.utc)
    text = stringify(value).strip()
    if not text:
        raise ConfigError("مقدار تاریخ خالی است.")
    if re.fullmatch(r"\d{10}(\.\d+)?", text):
        return dt.datetime.fromtimestamp(float(text), tz=dt.timezone.utc)
    iso = text.replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(iso)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d %H:%M", "%Y/%m/%d",
                "%d-%m-%Y %H:%M", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text, fmt).replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
    raise ConfigError(f"قالب تاریخ نامعتبر است: {text}")


def format_datetime(value, fmt="YYYY-MM-DD HH:mm"):
    value = parse_datetime(value)
    fmt = stringify(fmt or "YYYY-MM-DD HH:mm")
    tokens = [("YYYY", "%Y"), ("YY", "%y"), ("MM", "%m"), ("DD", "%d"),
              ("HH", "%H"), ("mm", "%M"), ("ss", "%S")]
    out, i = [], 0
    while i < len(fmt):
        for src, dst in tokens:
            if fmt.startswith(src, i):
                out.append(value.strftime(dst))
                i += len(src)
                break
        else:
            out.append(fmt[i])
            i += 1
    return "".join(out)


def valid_email(text):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text or ""))


def valid_phone(text):
    cleaned = re.sub(r"[\s\-()]", "", text or "")
    return bool(re.fullmatch(r"\+?\d{7,15}", cleaned.translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))))


def table_def(ctx, name):
    for t in ctx.workflow.get("tables", []):
        if t.get("name") == name:
            return t
    raise ConfigError(f"جدول «{name}» تعریف نشده است. آن را در تب «داده‌ها» بسازید.")


def record_data_from_cfg(ctx, table, cfg_data):
    values = parse_kv(cfg_data)
    tdef = table_def(ctx, table)
    fields = [f.get("key") for f in tdef.get("fields", [])]
    if fields:
        known = set(fields)
        unknown = [k for k in values if k not in known]
        if unknown:
            raise ConfigError(f"فیلد «{unknown[0]}» در جدول «{table}» وجود ندارد.")
    cleaned = {}
    for k, v in values.items():
        ftype = next((f.get("type") for f in tdef.get("fields", []) if f.get("key") == k), "text")
        if ftype == "number" and v not in (None, ""):
            num = to_number(v, 0)
            cleaned[k] = int(num) if float(num).is_integer() else num
        elif ftype == "boolean":
            cleaned[k] = is_truthy(v)
        else:
            cleaned[k] = v
    return cleaned


# ======================= A. Triggers (فقط خروجی؛ منطق در Engine) =======================
async def ex_trigger(ctx, cfg, node):
    return {}


async def ex_error_handler(ctx, cfg, node):
    return {"error": ctx.vars.get("error") or {}}


# ======================= B. Messaging =======================
async def ex_send_message(ctx, cfg, node):
    text = stringify(need(cfg, "text", "متن پیام"))
    res = await ctx.io.send_message(
        ctx.chat_id(cfg), text, buttons=get_buttons(cfg),
        parse_mode=parse_parse_mode(cfg.get("parse_mode")),
        disable_preview=is_truthy(cfg.get("disable_preview")))
    return {"message_id": res.get("message_id"), "ok": True}


async def ex_edit_message(ctx, cfg, node):
    mid = ctx.message_id(cfg)
    if mid in (None, ""):
        raise ConfigError("شناسه پیام برای ویرایش مشخص نیست. خروجی «ارسال پیام» را به ورودی شناسه پیام وصل کنید.")
    await ctx.io.edit_message(ctx.chat_id(cfg), mid, stringify(need(cfg, "text", "متن جدید")),
                              buttons=get_buttons(cfg), parse_mode=parse_parse_mode(cfg.get("parse_mode")))
    return {"ok": True}


async def ex_delete_message(ctx, cfg, node):
    mid = ctx.message_id(cfg)
    if mid in (None, ""):
        raise ConfigError("شناسه پیام برای حذف مشخص نیست.")
    await ctx.io.delete_message(ctx.chat_id(cfg), mid)
    return {"ok": True}


async def ex_forward_message(ctx, cfg, node):
    mid = ctx.message_id(cfg)
    if mid in (None, ""):
        raise ConfigError("شناسه پیام برای Forward مشخص نیست.")
    from_chat = stringify(cfg.get("from_chat_id") or "").strip() or ctx.chat_id({})
    to_chat = stringify(cfg.get("to_chat_id") or "").strip() or ctx.chat_id({})
    res = await ctx.io.forward_message(to_chat, from_chat, mid)
    return {"message_id": res.get("message_id")}


async def ex_copy_message(ctx, cfg, node):
    mid = ctx.message_id(cfg)
    if mid in (None, ""):
        raise ConfigError("شناسه پیام برای کپی مشخص نیست.")
    from_chat = stringify(cfg.get("from_chat_id") or "").strip() or ctx.chat_id({})
    to_chat = stringify(cfg.get("to_chat_id") or "").strip() or ctx.chat_id({})
    res = await ctx.io.copy_message(to_chat, from_chat, mid, caption=cfg.get("caption") or None)
    return {"message_id": res.get("message_id")}


async def _send_media_node(ctx, cfg, node, kind):
    media = stringify(need(cfg, kind, "فایل رسانه")).strip()
    res = await ctx.io.send_media(
        ctx.chat_id(cfg), kind, media, caption=stringify(cfg.get("caption", "")),
        buttons=get_buttons(cfg), parse_mode=parse_parse_mode(cfg.get("parse_mode")))
    return {"message_id": res.get("message_id")}


async def ex_send_photo(ctx, cfg, node):
    return await _send_media_node(ctx, cfg, node, "photo")


async def ex_send_video(ctx, cfg, node):
    return await _send_media_node(ctx, cfg, node, "video")


async def ex_send_document(ctx, cfg, node):
    return await _send_media_node(ctx, cfg, node, "document")


async def ex_send_audio(ctx, cfg, node):
    return await _send_media_node(ctx, cfg, node, "audio")


async def ex_send_location(ctx, cfg, node):
    lat, lon = to_number(need(cfg, "latitude", "عرض جغرافیایی"), 999), to_number(need(cfg, "longitude", "طول جغرافیایی"), 999)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ConfigError("مختصات جغرافیایی نامعتبر است.")
    res = await ctx.io.send_media(ctx.chat_id(cfg), "location", "",
                                  extra={"latitude": lat, "longitude": lon})
    return {"message_id": res.get("message_id")}


async def ex_send_contact(ctx, cfg, node):
    res = await ctx.io.send_media(ctx.chat_id(cfg), "contact", "", extra={
        "phone_number": stringify(need(cfg, "phone_number", "شماره تلفن")),
        "first_name": stringify(need(cfg, "first_name", "نام")),
        "last_name": stringify(cfg.get("last_name", "")),
    })
    return {"message_id": res.get("message_id")}


async def ex_send_media(ctx, cfg, node):
    kind = stringify(need(cfg, "kind", "نوع رسانه"))
    if kind not in ("photo", "video", "document", "audio"):
        raise ConfigError("نوع رسانه نامعتبر است.")
    items = [x for x in parse_list_value(need(cfg, "media", "فایل‌ها")) if stringify(x).strip()]
    if not items:
        raise ConfigError("حداقل یک فایل وارد کنید.")
    first_mid = None
    count = 0
    if len(items) > 1 and kind in ("photo", "video"):
        res = await ctx.io.send_media(ctx.chat_id(cfg), "media_group", items,
                                      caption=stringify(cfg.get("caption", "")),
                                      parse_mode=parse_parse_mode(cfg.get("parse_mode")), extra={"kind": kind})
        first_mid = res.get("message_id")
        count = len(items)
    else:
        for index, item in enumerate(items):
            caption = stringify(cfg.get("caption", "")) if index == 0 else ""
            res = await ctx.io.send_media(ctx.chat_id(cfg), kind, stringify(item), caption=caption,
                                          buttons=get_buttons(cfg) if index == 0 else None,
                                          parse_mode=parse_parse_mode(cfg.get("parse_mode")))
            first_mid = first_mid or res.get("message_id")
            count += 1
    return {"message_id": first_mid, "count": count}


async def ex_answer_callback(ctx, cfg, node):
    cb_id = ctx.event.get("callback_id") or ""
    if cb_id:
        await ctx.io.answer_callback(cb_id, stringify(cfg.get("text", "")),
                                     is_truthy(cfg.get("show_alert")))
    return {"ok": True}


async def ex_pin_message(ctx, cfg, node):
    mid = ctx.message_id(cfg)
    if mid in (None, ""):
        raise ConfigError("شناسه پیام برای سنجاق مشخص نیست.")
    await ctx.io.pin_message(ctx.chat_id(cfg), mid, is_truthy(cfg.get("disable_notification")))
    return {"ok": True}


async def ex_unpin_message(ctx, cfg, node):
    mid = ctx.message_id(cfg)
    if mid in (None, ""):
        raise ConfigError("شناسه پیام برای برداشتن سنجاق مشخص نیست.")
    await ctx.io.unpin_message(ctx.chat_id(cfg), mid)
    return {"ok": True}


async def ex_send_invoice(ctx, cfg, node):
    prices_raw = parse_kv(need(cfg, "prices", "قیمت‌ها"))
    if not prices_raw:
        raise ConfigError("حداقل یک قلم قیمت وارد کنید.")
    prices = []
    for label, amount in prices_raw.items():
        value = int(to_number(amount, -1))
        if value < 0:
            raise ConfigError(f"مبلغ «{label}» باید عدد صحیح نامنفی باشد.")
        prices.append({"label": label[:32], "amount": value})
    currency = stringify(need(cfg, "currency", "ارز")).upper()
    provider = stringify(cfg.get("provider_token", "")).strip()
    if currency != "XTR" and not provider:
        raise ConfigError("برای ارز غیر XTR، توکن درگاه پرداخت (provider_token) لازم است.")
    res = await ctx.io.send_media(ctx.chat_id(cfg), "invoice", "", extra={
        "title": stringify(need(cfg, "title", "عنوان"))[:32],
        "description": stringify(need(cfg, "description", "توضیح"))[:255],
        "payload": stringify(need(cfg, "payload", "شناسه داخلی سفارش")),
        "provider_token": provider, "currency": currency, "prices": prices,
    })
    return {"message_id": res.get("message_id")}
# ======================= C. Logic =======================
async def ex_if_else(ctx, cfg, node):
    conditions = cfg.get("conditions") or []
    if not conditions:
        raise ConfigError("حداقل یک شرط برای «اگر/وگرنه» وارد کنید.")
    result = evaluate_conditions(conditions, stringify(cfg.get("mode", "all")), ctx)
    return {"result": result, "_branch": "true" if result else "false"}


async def ex_switch(ctx, cfg, node):
    value = stringify(need(cfg, "value", "مقدار")).strip()
    matched = None
    branch = "default"
    for i in range(1, 5):
        candidate = stringify(cfg.get(f"match_{i}", "")).strip()
        if candidate == "":
            continue
        if value.lower() == candidate.lower():
            branch = f"case_{i}"
            matched = candidate
            break
    return {"branch": branch, "matched": matched, "_branch": branch}


async def ex_compare(ctx, cfg, node):
    data = dict(cfg)
    left, right = data.get("left", ""), data.get("right", "")
    if isinstance(left, str):
        left = ctx_resolve_extra(left, ctx)
    if isinstance(right, str):
        right = ctx_resolve_extra(right, ctx)
    try:
        result = compare_values(stringify(cfg.get("op", "eq")), left, right, cfg.get("value_type") or "auto")
    except ValueError as exc:
        raise ConfigError(str(exc))
    return {"result": result}


def ctx_resolve_extra(value, ctx):
    """برای مقادیری که بعد از وصل داده تازه به متن تبدیل شده‌اند."""
    from expr import resolve_templates
    return resolve_templates(value, ctx)


async def ex_logic_gate(ctx, cfg, node):
    conditions = cfg.get("conditions") or []
    result = evaluate_conditions(conditions, stringify(cfg.get("mode", "all")), ctx)
    return {"result": result}


async def ex_delay(ctx, cfg, node):
    seconds = to_number(need(cfg, "seconds", "مدت (ثانیه)"), -1)
    if seconds < 0:
        raise ConfigError("مدت مکث نمی‌تواند منفی باشد.")
    await ctx.io.delay(seconds, "")
    return {}


async def ex_loop(ctx, cfg, node):
    max_iter = int(min(max(to_number(cfg.get("max_iterations", 100), 100), 1), config.MAX_LOOP_ITERATIONS))
    item_var = stringify(cfg.get("item_var", "item")).strip() or "item"
    state = ctx.loops.get(node["id"])
    if state is None:
        items = parse_list_value(cfg.get("items"))
        state = {"items": items, "index": 0}
    else:
        state["index"] = int(state.get("index", 0)) + 1
    index = state["index"]
    items = state.get("items") or []
    if index < len(items) and index < max_iter:
        ctx.loops[node["id"]] = state
        ctx.set_var("execution", item_var, items[index])
        return {"_branch": "body", "index": index}
    ctx.loops.pop(node["id"], None)
    count = min(len(items), max_iter)
    if len(items) > max_iter:
        await ctx.io.log("warn", f"سقف تکرار حلقه ({max_iter}) اعمال شد.")
    return {"_branch": "done", "count": count}


async def ex_stop_flow(ctx, cfg, node):
    status = "completed" if cfg.get("status", "success") == "success" else "error"
    raise StopFlow(status=status, message=stringify(cfg.get("message", "")))


async def ex_call_subflow(ctx, cfg, node):
    await _jump_subflow(ctx, cfg, node)
    return {}


async def _jump_subflow(ctx, cfg, node):
    subflow_id = stringify(need(cfg, "subflow", "زیرگردش‌کار"))
    subflows = ctx.workflow.get("subflows") or []
    sub = next((s for s in subflows if s.get("id") == subflow_id), None)
    if not sub:
        raise ConfigError("زیرگردش‌کار انتخاب‌شده پیدا نشد.")
    entry = sub.get("entry_node_id")
    if not entry or entry not in ctx.nodes:
        raise ConfigError(f"گره شروع زیرگردش‌کار «{sub.get('name')}» تعیین نشده یا حذف شده است.")
    raise JumpTo(entry, parse_kv(cfg.get("args")))


async def ex_custom_module(ctx, cfg, node):
    await _jump_subflow(ctx, cfg, node)
    return {}


async def ex_return(ctx, cfg, node):
    raise ReturnFrom(cfg.get("value"))


async def ex_wait_input(ctx, cfg, node):
    accept = stringify(cfg.get("accept", "any"))
    if ctx.resume_input is None:
        prompt = stringify(cfg.get("prompt", "")).strip()
        message_id = None
        if prompt:
            res = await ctx.io.send_message(ctx.chat_id(cfg), prompt)
            message_id = res.get("message_id")
        ctx.wait_spec = {"kind": "input", "accept": "any" if accept == "any" else accept,
                         "node_id": node["id"], "prompt": prompt, "message_id": message_id}
        return None
    inp = ctx.resume_input
    kind = inp.get("kind", "message")
    if accept == "message" and kind == "callback":
        res = await ctx.io.send_message(ctx.chat_id(cfg), "لطفاً پاسخ خود را به‌صورت پیام بنویسید.")
        ctx.wait_spec = {"kind": "text", "accept": "message", "node_id": node["id"],
                         "prompt": "", "message_id": res.get("message_id")}
        return None
    if accept == "callback" and kind != "callback":
        res = await ctx.io.send_message(ctx.chat_id(cfg), "لطفاً یکی از دکمه‌ها را انتخاب کنید.")
        ctx.wait_spec = {"kind": "callback", "accept": "callback", "node_id": node["id"],
                         "prompt": "", "message_id": res.get("message_id")}
        return None
    text = stringify(inp.get("text", ""))
    data = inp.get("data", "") if kind == "callback" else text
    return {"text": text, "callback": stringify(inp.get("data", "")),
            "data": stringify(data), "message_id": inp.get("message_id"),
            "file_id": stringify(inp.get("file_id", ""))}
# ======================= D. User & Data =======================
async def _merge_context_user(ctx, user):
    if isinstance(user, dict):
        merged = dict(ctx.user or {})
        merged.update(user)
        ctx.user = merged
    return user


async def ex_create_record(ctx, cfg, node):
    table = stringify(need(cfg, "table", "جدول داده"))
    data = record_data_from_cfg(ctx, table, cfg.get("data"))
    record = await ctx.io.record_create(table, ctx.target_user_id({}), data)
    return {"id": record.get("id"), "record": record}


async def ex_get_record(ctx, cfg, node):
    table = stringify(need(cfg, "table", "جدول داده"))
    table_def(ctx, table)
    rid = stringify(need(cfg, "record_id", "شناسه رکورد")).strip()
    record = await ctx.io.record_get(table, rid)
    return {"record": record, "found": bool(record)}


async def ex_update_record(ctx, cfg, node):
    table = stringify(need(cfg, "table", "جدول داده"))
    data = record_data_from_cfg(ctx, table, cfg.get("data"))
    rid = stringify(need(cfg, "record_id", "شناسه رکورد")).strip()
    record = await ctx.io.record_update(table, rid, data)
    if not record:
        raise ConfigError(f"رکورد «{rid}» در جدول «{table}» پیدا نشد.")
    return {"record": record, "ok": True}


async def ex_delete_record(ctx, cfg, node):
    table = stringify(need(cfg, "table", "جدول داده"))
    table_def(ctx, table)
    rid = stringify(need(cfg, "record_id", "شناسه رکورد")).strip()
    ok = await ctx.io.record_delete(table, rid)
    return {"ok": bool(ok)}


async def ex_query_records(ctx, cfg, node):
    table = stringify(need(cfg, "table", "جدول داده"))
    table_def(ctx, table)
    filters = parse_kv(cfg.get("filters"))
    limit = int(min(max(to_number(cfg.get("limit", 20), 20), 1), 500))
    offset = int(max(to_number(cfg.get("offset", 0), 0), 0))
    records, total = await ctx.io.record_list(
        table, filters=filters, search=stringify(cfg.get("search", "")),
        sort=stringify(cfg.get("sort_field", "created_at")) or "created_at",
        order="asc" if cfg.get("sort_order") == "asc" else "desc", limit=limit, offset=offset)
    return {"records": records, "count": len(records), "total": total}


async def ex_count_records(ctx, cfg, node):
    table = stringify(need(cfg, "table", "جدول داده"))
    table_def(ctx, table)
    _, total = await ctx.io.record_list(table, filters=parse_kv(cfg.get("filters")), limit=1, offset=0)
    return {"count": total}


async def ex_register_user(ctx, cfg, node):
    uid = ctx.target_user_id({})
    src = ctx.event.get("from") or {}
    existing = await ctx.io.get_user(uid)
    patch = {}
    if src.get("first_name"):
        patch["first_name"] = stringify(src.get("first_name"))
    if src.get("last_name"):
        patch["last_name"] = stringify(src.get("last_name"))
    if src.get("username"):
        patch["username"] = stringify(src.get("username"))
    profile = parse_kv(cfg.get("profile"))
    if profile:
        patch["profile"] = profile
    tags = [t.strip() for t in re.split(r"[,،]", stringify(cfg.get("tags", ""))) if t.strip()]
    if tags:
        current = list((existing or {}).get("tags") or [])
        for tag in tags:
            if tag not in current:
                current.append(tag)
        patch["tags"] = current
    user = await ctx.io.save_user(uid, patch)
    await _merge_context_user(ctx, user)
    return {"user": user, "is_new": existing is None, "is_admin": bool(user.get("is_admin"))}


async def ex_get_user(ctx, cfg, node):
    uid = ctx.target_user_id(cfg)
    user = await ctx.io.get_user(uid)
    return {"user": user, "found": bool(user)}


async def ex_update_profile(ctx, cfg, node):
    uid = ctx.target_user_id({})
    fields = parse_kv(need(cfg, "fields", "فیلدها"))
    if not fields:
        raise ConfigError("حداقل یک فیلد برای ویرایش پروفایل وارد کنید.")
    patch, profile = {}, {}
    for key, value in fields.items():
        if key in ("first_name", "last_name", "username"):
            patch[key] = stringify(value)[:256]
        else:
            profile[key] = value
    if profile:
        patch["profile"] = profile
    user = await ctx.io.save_user(uid, patch)
    await _merge_context_user(ctx, user)
    return {"user": user}


async def ex_user_tags(ctx, cfg, node):
    uid = ctx.target_user_id({})
    action = stringify(need(cfg, "action", "عملیات"))
    tags_in = [t.strip() for t in re.split(r"[,،]", stringify(cfg.get("tags", ""))) if t.strip()]
    user = await ctx.io.get_user(uid)
    current = list((user or {}).get("tags") or [])
    if action == "add":
        for tag in tags_in:
            if tag not in current:
                current.append(tag)
    elif action == "remove":
        current = [t for t in current if t not in tags_in]
    elif action == "set":
        current = list(dict.fromkeys(tags_in))
    elif action == "clear":
        current = []
    else:
        raise ConfigError("عملیات برچسب نامعتبر است.")
    updated = await ctx.io.save_user(uid, {"tags": current})
    await _merge_context_user(ctx, updated)
    return {"tags": current}


async def ex_user_status(ctx, cfg, node):
    uid = ctx.target_user_id({})
    action = cfg.get("action", "set")
    if action == "get":
        user = await ctx.io.get_user(uid)
        return {"status": (user or {}).get("status", "")}
    status = stringify(need(cfg, "status", "وضعیت"))
    updated = await ctx.io.save_user(uid, {"status": status})
    await _merge_context_user(ctx, updated)
    return {"status": status}


async def ex_user_state(ctx, cfg, node):
    uid = ctx.target_user_id(cfg)
    key = stringify(need(cfg, "key", "نام حالت"))
    action = cfg.get("action", "get")
    if action == "get":
        user = await ctx.io.get_user(uid)
        return {"value": ((user or {}).get("state") or {}).get(key)}
    value = cfg.get("value")
    updated = await ctx.io.save_user(uid, {"state": {key: value}})
    await _merge_context_user(ctx, updated)
    return {"value": value}


async def ex_admin_check(ctx, cfg, node):
    uid = ctx.target_user_id(cfg)
    extra = {x.strip() for x in re.split(r"[,،\s]+", stringify(cfg.get("extra_admin_ids", ""))) if x.strip().isdigit()}
    if uid in extra or (uid.isdigit() and int(uid) in config.ADMIN_IDS):
        return {"is_admin": True}
    user = await ctx.io.get_user(uid)
    return {"is_admin": bool((user or {}).get("is_admin"))}


async def ex_block_user(ctx, cfg, node):
    uid = ctx.target_user_id(cfg)
    await ctx.io.save_user(uid, {"blocked": True})
    return {"ok": True}


async def ex_unblock_user(ctx, cfg, node):
    uid = ctx.target_user_id(cfg)
    await ctx.io.save_user(uid, {"blocked": False})
    return {"ok": True}


async def ex_get_variable(ctx, cfg, node):
    name = stringify(need(cfg, "name", "نام متغیر"))
    value = ctx.get_var(stringify(cfg.get("scope", "user")), name)
    return {"value": value}


async def ex_set_variable(ctx, cfg, node):
    name = stringify(need(cfg, "name", "نام متغیر")).strip()
    scope = stringify(cfg.get("scope", "user"))
    value = cfg.get("value")
    ctx.set_var(scope, name, value)
    await ctx.io.persist_var(scope, name, value)
    return {"value": value}


def _clean_number(num):
    return int(num) if isinstance(num, float) and num.is_integer() else num


async def ex_update_variable(ctx, cfg, node):
    name = stringify(need(cfg, "name", "نام متغیر")).strip()
    scope = stringify(cfg.get("scope", "user"))
    op = stringify(cfg.get("operation", "add"))
    current = ctx.get_var(scope, name)
    value = cfg.get("value")
    if op == "add":
        new = _clean_number(to_number(current, 0) + to_number(value, 0))
    elif op == "subtract":
        new = _clean_number(to_number(current, 0) - to_number(value, 0))
    elif op == "multiply":
        new = _clean_number(to_number(current, 0) * to_number(value, 0))
    elif op == "append":
        if isinstance(current, list):
            new = current + [value]
        else:
            new = stringify(current) + stringify(value)
    elif op == "prepend":
        if isinstance(current, list):
            new = [value] + current
        else:
            new = stringify(value) + stringify(current)
    elif op == "toggle":
        new = not is_truthy(current)
    else:
        raise ConfigError("عملیات متغیر نامعتبر است.")
    ctx.set_var(scope, name, new)
    await ctx.io.persist_var(scope, name, new)
    return {"value": new}


async def ex_list_ops(ctx, cfg, node):
    action = stringify(need(cfg, "action", "عملیات"))
    raw = cfg.get("list")
    if action == "split":
        sep = stringify(cfg.get("separator", ",")) or ","
        items = [p.strip() for p in stringify(raw).split(sep) if p.strip()]
        return {"result": items, "length": len(items)}
    items = parse_list_value(raw)
    idx = int(to_number(cfg.get("index", 0), 0))
    if action == "length":
        return {"result": len(items), "length": len(items)}
    if action == "get":
        return {"result": items[idx] if -len(items) <= idx < len(items) else None, "length": len(items)}
    if action == "first":
        return {"result": items[0] if items else None, "length": len(items)}
    if action == "last":
        return {"result": items[-1] if items else None, "length": len(items)}
    if action == "contains":
        needle = stringify(cfg.get("value", "")).strip().lower()
        found = any(stringify(x).strip().lower() == needle or needle in stringify(x).lower() for x in items)
        return {"result": found, "length": len(items)}
    if action == "join":
        sep = stringify(cfg.get("separator", ","))
        joined = sep.join(stringify(x) for x in items)
        return {"result": joined, "length": len(items)}
    if action == "unique":
        seen, unique = set(), []
        for x in items:
            key = stringify(x)
            if key not in seen:
                seen.add(key)
                unique.append(x)
        return {"result": unique, "length": len(unique)}
    if action == "sort":
        try:
            ordered = sorted(items)
        except TypeError:
            ordered = sorted(items, key=stringify)
        return {"result": ordered, "length": len(ordered)}
    if action == "slice":
        count = max(1, idx) if idx > 0 else 0
        sliced = items[idx: idx + count] if count else items[idx:]
        return {"result": sliced, "length": len(sliced)}
    raise ConfigError("عملیات فهرست نامعتبر است.")


async def ex_object_ops(ctx, cfg, node):
    action = stringify(need(cfg, "action", "عملیات"))
    raw = cfg.get("object")
    if isinstance(raw, str):
        try:
            obj = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raise ConfigError("متن شیء باید JSON معتبر باشد.")
    else:
        obj = raw
    if not isinstance(obj, dict):
        raise ConfigError("مقدار ورودی باید یک شیء JSON باشد.")
    key = stringify(cfg.get("key", "")).strip()
    value = cfg.get("value")
    if action == "get":
        return {"result": obj.get(key), "exists": key in obj}
    if action == "keys":
        return {"result": list(obj.keys()), "exists": True}
    if action == "values":
        return {"result": list(obj.values()), "exists": True}
    if action == "has":
        return {"result": key in obj, "exists": key in obj}
    if action == "merge":
        extra_raw = cfg.get("extra")
        try:
            extra = json.loads(extra_raw) if isinstance(extra_raw, str) and extra_raw.strip() else (extra_raw or {})
        except ValueError:
            raise ConfigError("شیء دوم باید JSON معتبر باشد.")
        if not isinstance(extra, dict):
            raise ConfigError("شیء دوم باید از نوع آبجکت باشد.")
        merged = {**obj, **extra}
        return {"result": merged, "exists": True}
    if action == "set":
        if not key:
            raise ConfigError("کلید برای تنظیم لازم است.")
        new = {**obj, key: value}
        return {"result": new, "exists": True}
    if action == "delete":
        new = {k: v for k, v in obj.items() if k != key}
        return {"result": new, "exists": key in obj}
    raise ConfigError("عملیات شیء نامعتبر است.")
# ======================= E. Interactions =======================
async def _rewait(ctx, chat_id, text, wait_spec, buttons=None, parse_mode=None):
    res = await ctx.io.send_message(chat_id, text, buttons=buttons, parse_mode=parse_mode)
    wait_spec = dict(wait_spec or {})
    wait_spec["message_id"] = res.get("message_id")
    wait_spec["prompt"] = text
    ctx.wait_spec = wait_spec
    return None


async def ex_reply_keyboard(ctx, cfg, node):
    rows = reply_keyboard_rows(cfg)
    if not rows:
        raise ConfigError("حداقل یک دکمه برای کیبورد وارد کنید.")
    res = await ctx.io.send_message(
        ctx.chat_id(cfg), stringify(need(cfg, "text", "متن پیام")), parse_mode=parse_parse_mode(cfg.get("parse_mode")),
        reply_keyboard=rows, resize=is_truthy(cfg.get("resize")), one_time=is_truthy(cfg.get("one_time")))
    return {"message_id": res.get("message_id")}


async def ex_inline_keyboard(ctx, cfg, node):
    buttons = get_buttons(cfg)
    if not buttons:
        raise ConfigError("حداقل یک دکمه برای کیبورد شیشه‌ای وارد کنید.")
    res = await ctx.io.send_message(
        ctx.chat_id(cfg), stringify(need(cfg, "text", "متن پیام")), buttons=buttons,
        parse_mode=parse_parse_mode(cfg.get("parse_mode")))
    return {"message_id": res.get("message_id")}


async def ex_input_text(ctx, cfg, node):
    chat_id = ctx.chat_id(cfg)
    error_message = stringify(cfg.get("error_message") or "ورودی نامعتبر است. دوباره تلاش کنید.")
    prompt = stringify(need(cfg, "prompt", "پیام درخواست"))
    if ctx.resume_input is None:
        return await _rewait(ctx, chat_id, prompt, {"kind": "text", "accept": "message", "node_id": node["id"]})
    inp = ctx.resume_input
    text = "" if inp.get("kind") == "callback" else stringify(inp.get("text", "")).strip()
    error = None
    if not text:
        error = error_message
    regex = stringify(cfg.get("regex", "")).strip()
    if not error and regex:
        try:
            if not re.search(regex, text):
                error = error_message
        except re.error:
            raise ConfigError("الگوی اعتبارسنجی (Regex) نامعتبر است.")
    max_len = int(to_number(cfg.get("max_length", 0), 0))
    if not error and max_len > 0 and len(text) > max_len:
        error = error_message
    if error:
        return await _rewait(ctx, chat_id, error, {"kind": "text", "accept": "message", "node_id": node["id"]})
    save_var = stringify(cfg.get("save_var", "")).strip()
    if save_var:
        ctx.set_var("user", save_var, text)
        await ctx.io.persist_var("user", save_var, text)
    return {"text": text, "value": text}


async def ex_input_number(ctx, cfg, node):
    chat_id = ctx.chat_id(cfg)
    error_message = stringify(cfg.get("error_message") or "لطفاً یک عدد معتبر وارد کنید.")
    prompt = stringify(need(cfg, "prompt", "پیام درخواست"))
    if ctx.resume_input is None:
        return await _rewait(ctx, chat_id, prompt, {"kind": "number", "accept": "message", "node_id": node["id"]})
    inp = ctx.resume_input
    raw = "" if inp.get("kind") == "callback" else stringify(inp.get("text", "")).strip()
    cleaned = raw.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).replace("٫", ".")
    value = None
    if cleaned:
        try:
            value = float(cleaned)
            if is_truthy(cfg.get("integer", True)) and not value.is_integer():
                value = None
            elif is_truthy(cfg.get("integer", True)):
                value = int(value)
        except ValueError:
            value = None
    error = None
    if value is None:
        error = error_message
    else:
        if cfg.get("min") not in (None, "") and value < to_number(cfg.get("min"), 0):
            error = error_message
        if cfg.get("max") not in (None, "") and value > to_number(cfg.get("max"), 0):
            error = error_message
    if error:
        return await _rewait(ctx, chat_id, error, {"kind": "number", "accept": "message", "node_id": node["id"]})
    save_var = stringify(cfg.get("save_var", "")).strip()
    if save_var:
        ctx.set_var("user", save_var, value)
        await ctx.io.persist_var("user", save_var, value)
    return {"value": value, "text": raw}


def _detect_file(inp):
    """تشخیص فایل از ورودی Resume."""
    kinds = ["photo", "document", "video", "audio"]
    if inp.get("file_id"):
        return inp.get("file_type") or "file", inp.get("file_id"), inp.get("file_name") or ""
    data = inp.get("file") or {}
    for kind in kinds:
        if isinstance(data, dict) and data.get(kind):
            return kind, data.get("file_id", ""), data.get("file_name", "")
    return None, "", ""


async def ex_input_file(ctx, cfg, node):
    chat_id = ctx.chat_id(cfg)
    error_message = stringify(cfg.get("error_message") or "فایل ارسالی قابل قبول نیست.")
    prompt = stringify(need(cfg, "prompt", "پیام درخواست"))
    accept = stringify(cfg.get("accept", "any"))
    if ctx.resume_input is None:
        return await _rewait(ctx, chat_id, prompt, {"kind": "file", "accept": "message", "node_id": node["id"]})
    inp = ctx.resume_input
    file_type, file_id, file_name = _detect_file(inp)
    if not file_type or (accept != "any" and file_type != accept):
        return await _rewait(ctx, chat_id, error_message, {"kind": "file", "accept": "message", "node_id": node["id"]})
    return {"file_id": file_id, "file_type": file_type, "file_name": file_name,
            "caption": stringify(inp.get("caption", "") or inp.get("text", ""))}


FORM_TYPES = ("text", "number", "email", "phone", "file")


async def _form_ask(ctx, chat_id, field):
    label = stringify(field.get("label") or field.get("key") or "مقدار")
    prompt = f"لطفاً «{label}» را وارد کنید:"
    return await _rewait(ctx, chat_id, prompt, {"kind": stringify(field.get("type", "text")),
                                                 "accept": "message", "node_id": ctx.node_id})


async def ex_form(ctx, cfg, node):
    chat_id = ctx.chat_id(cfg)
    fields = cfg.get("fields") or []
    if not fields:
        raise ConfigError("فرم باید حداقل یک فیلد داشته باشد.")
    state = ctx.local.setdefault("form", {"index": 0, "data": {}})
    index = int(state.get("index", 0))
    if index >= len(fields):
        data = state.get("data") or {}
        ctx.local.pop("form", None)
        return {"data": data}
    field = fields[index]
    if ctx.resume_input is None:
        intro = stringify(cfg.get("prompt", "")).strip()
        if intro:
            await ctx.io.send_message(chat_id, intro)
        return await _form_ask(ctx, chat_id, field)
    inp = ctx.resume_input
    ftype = stringify(field.get("type", "text"))
    required = bool(field.get("required", True))
    raw = "" if inp.get("kind") == "callback" else stringify(inp.get("text", "")).strip()
    value, error = None, None
    if ftype == "file":
        file_type, file_id, file_name = _detect_file(inp)
        if file_id:
            value = file_id
        elif not required:
            value = ""
        else:
            error = "لطفاً فایل مورد نظر را ارسال کنید."
    elif ftype == "number":
        cleaned = raw.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).replace("٫", ".")
        if cleaned:
            try:
                value = int(float(cleaned)) if float(cleaned).is_integer() else float(cleaned)
            except ValueError:
                value = None
        if value is None and not (not required and not raw):
            error = "لطفاً یک عدد معتبر وارد کنید."
        else:
            value = value if value is not None else ""
    else:
        if not raw and required:
            error = "این فیلد نمی‌تواند خالی باشد."
        elif raw and ftype == "email" and not valid_email(raw):
            error = "لطفاً یک ایمیل معتبر وارد کنید."
        elif raw and ftype == "phone" and not valid_phone(raw):
            error = "لطفاً یک شماره تلفن معتبر وارد کنید."
        else:
            value = raw
    if error:
        return await _form_ask(ctx, chat_id, field)
    key = stringify(field.get("key") or f"field_{index + 1}").strip()
    state.setdefault("data", {})[key] = value
    state["index"] = index + 1
    if state["index"] < len(fields):
        return await _form_ask(ctx, chat_id, fields[state["index"]])
    data = state.get("data") or {}
    ctx.local.pop("form", None)
    return {"data": data}


async def ex_confirmation(ctx, cfg, node):
    chat_id = ctx.chat_id(cfg)
    yes_text = stringify(cfg.get("yes_text") or "بله")
    no_text = stringify(cfg.get("no_text") or "خیر")
    buttons = [[{"text": yes_text, "action": "callback", "value": f"cfm:{node['id']}:yes"},
                {"text": no_text, "action": "callback", "value": f"cfm:{node['id']}:no"}]]
    if ctx.resume_input is None:
        prompt = stringify(need(cfg, "prompt", "سوال"))
        return await _rewait(ctx, chat_id, prompt, {"kind": "confirm", "accept": "callback", "node_id": node["id"], "buttons": buttons}, buttons=buttons)
    inp = ctx.resume_input
    data = stringify(inp.get("data", ""))
    answer = data if inp.get("kind") == "callback" else stringify(inp.get("text", "")).strip()
    if data.startswith(f"cfm:{node['id']}:"):
        answer = data.rsplit(":", 1)[-1]
    elif inp.get("kind") != "callback":
        answer = "yes" if answer.lower() in (yes_text.lower(), "بله", "yes", "y", "1") else (
            "no" if answer.lower() in (no_text.lower(), "خیر", "نه", "no", "n", "0") else "")
    else:
        answer = ""
    if answer not in ("yes", "no"):
        prompt = stringify(cfg.get("prompt", ""))
        return await _rewait(ctx, chat_id, "لطفاً یکی از دکمه‌ها را انتخاب کنید.",
                             {"kind": "confirm", "accept": "callback", "node_id": node["id"], "buttons": buttons}, buttons=buttons)
    return {"confirmed": answer == "yes", "answer": answer}


def _selection_options(cfg):
    raw = cfg.get("options") or []
    options = []
    if isinstance(raw, list):
        for i, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            label = stringify(item.get("label", "")).strip()
            value = stringify(item.get("value", "")).strip()
            if not label:
                continue
            options.append({"label": label, "value": value or label})
    if not options:
        raise ConfigError("حداقل یک گزینه برای انتخاب وارد کنید.")
    return options


async def ex_selection(ctx, cfg, node):
    chat_id = ctx.chat_id(cfg)
    options = _selection_options(cfg)
    mode = stringify(cfg.get("mode", "inline"))
    prompt = stringify(need(cfg, "prompt", "سوال"))
    if mode == "reply":
        rows = [[o["label"][:64]] for o in options]
        wait = {"kind": "selection", "accept": "message", "node_id": node["id"], "options": options}
        if ctx.resume_input is None:
            res = await ctx.io.send_message(chat_id, prompt, reply_keyboard=rows, resize=True, one_time=True)
            wait["message_id"] = res.get("message_id")
            wait["prompt"] = prompt
            ctx.wait_spec = wait
            return None
        inp = ctx.resume_input
        text = "" if inp.get("kind") == "callback" else stringify(inp.get("text", "")).strip().lower()
        chosen = next((o for o in options if text and text in (o["label"].lower(), o["value"].lower())), None)
        if not chosen:
            res = await ctx.io.send_message(chat_id, "لطفاً یکی از گزینه‌های فهرست را انتخاب کنید.", reply_keyboard=rows, resize=True, one_time=True)
            wait["message_id"] = res.get("message_id")
            ctx.wait_spec = wait
            return None
        return _selection_result(ctx, cfg, options, chosen)
    buttons = [[{"text": o["label"][:64], "action": "callback", "value": f"sel:{node['id']}:{i + 1}"} for i, o in enumerate(options)]][:1]
    # حداکثر ۳ دکمه در هر ردیف
    buttons = []
    for i in range(0, len(options), 3):
        buttons.append([{"text": o["label"][:64], "action": "callback", "value": f"sel:{node['id']}:{i + j + 1}"}
                        for j, o in enumerate(options[i:i + 3])])
    wait = {"kind": "selection", "accept": "callback", "node_id": node["id"], "options": options, "buttons": buttons}
    if ctx.resume_input is None:
        res = await ctx.io.send_message(chat_id, prompt, buttons=buttons)
        wait["message_id"] = res.get("message_id")
        wait["prompt"] = prompt
        ctx.wait_spec = wait
        return None
    inp = ctx.resume_input
    data = stringify(inp.get("data", ""))
    prefix = f"sel:{node['id']}:"
    chosen = None
    if inp.get("kind") == "callback" and data.startswith(prefix):
        try:
            idx = int(data[len(prefix):]) - 1
            if 0 <= idx < len(options):
                chosen = options[idx]
        except ValueError:
            chosen = None
    if not chosen:
        res = await ctx.io.send_message(chat_id, "لطفاً یکی از دکمه‌های زیر را انتخاب کنید.", buttons=buttons)
        wait["message_id"] = res.get("message_id")
        ctx.wait_spec = wait
        return None
    return _selection_result(ctx, cfg, options, chosen)


def _selection_result(ctx, cfg, options, chosen):
    """نتیجه انتخاب + مسیر جدای هر گزینه + ذخیره در متغیر کاربر."""
    index = next((i for i, o in enumerate(options) if o is chosen), 0)
    save_var = stringify(cfg.get("save_var", "")).strip()
    if save_var:
        ctx.set_var("user", save_var, chosen["value"])
    result = {"value": chosen["value"], "label": chosen["label"], "index": index + 1}
    if is_truthy(cfg.get("branch", True)):
        result["_branch"] = f"opt:{index + 1}"
    return result
# ======================= F. Integrations & Advanced =======
import ipaddress
import socket
from urllib.parse import urlparse


async def _safe_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("آدرس URL باید با http:// یا https:// شروع شود.")
    if config.ALLOW_PRIVATE_HTTP:
        return url
    host = parsed.hostname
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror:
        raise ConfigError(f"آدرس «{host}» پیدا نشد.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ConfigError("دسترسی به آدرس‌های شبکه داخلی یا خصوصی مجاز نیست.")
    return url


async def ex_http_request(ctx, cfg, node):
    import httpx
    method = stringify(need(cfg, "method", "متد")).upper()
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise ConfigError("متد HTTP نامعتبر است.")
    url = await _safe_url(stringify(need(cfg, "url", "آدرس URL")).strip())
    params = parse_kv(cfg.get("query"))
    headers = {str(k): stringify(v) for k, v in parse_kv(cfg.get("headers")).items()}
    body_type = stringify(cfg.get("body_type", "none"))
    body = cfg.get("body")
    kwargs = {"params": params, "headers": headers}
    if body_type == "json":
        if isinstance(body, (dict, list)):
            kwargs["json"] = body
        else:
            try:
                kwargs["json"] = json.loads(stringify(body) or "{}")
            except ValueError:
                raise ConfigError("بدنه JSON نامعتبر است.")
    elif body_type == "form":
        data = {}
        for line in stringify(body or "").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if k.strip():
                    data[k.strip()] = v.strip()
        kwargs["data"] = data
    elif body_type == "text":
        kwargs["content"] = stringify(body or "")
    timeout = min(max(to_number(cfg.get("timeout", 15), 15), 1), 60)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        try:
            resp = await client.request(method, url, **kwargs)
        except httpx.TimeoutException:
            raise ConfigError("مهلت پاسخ سرویس بیرونی تمام شد.")
        except httpx.HTTPError as exc:
            raise ConfigError(f"ارتباط با سرویس بیرونی برقرار نشد: {exc.__class__.__name__}")
    text = resp.text[:200000]
    try:
        parsed = resp.json()
    except ValueError:
        parsed = None
    result = {"status": resp.status_code, "ok": 200 <= resp.status_code < 300, "json": parsed, "text": text}
    save_var = stringify(cfg.get("save_var", "")).strip()
    if save_var:
        value = parsed if parsed is not None else text
        ctx.set_var("user", save_var, value)
        await ctx.io.persist_var("user", save_var, value)
    return result


async def ex_json_select(ctx, cfg, node):
    source = need(cfg, "source", "متن JSON یا متغیر")
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except ValueError:
            raise ConfigError("متن ورودی JSON معتبر نیست.")
    path = stringify(need(cfg, "path", "مسیر")).strip()
    from expr import navigate
    keys = [k for k in re.split(r"[.\[\]]+", path.lstrip(".")) if k != ""]
    value = navigate(source, keys)
    if value is None:
        return {"value": cfg.get("default") if cfg.get("default") not in (None, "") else None, "found": False}
    return {"value": value, "found": True}


async def ex_ai_request(ctx, cfg, node):
    prompt = stringify(need(cfg, "prompt", "درخواست (Prompt)"))
    system = stringify(cfg.get("system") or "تو یک دستیار مفید هستی. پاسخ کوتاه و دقیق بده.")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    text = await ctx.io.ai_complete(
        messages, temperature=min(max(to_number(cfg.get("temperature", 0.7), 0.7), 0), 2),
        max_tokens=int(min(max(to_number(cfg.get("max_tokens", 800), 800), 16), 4000)),
        json_mode=is_truthy(cfg.get("json_mode")))
    text = stringify(text)
    parsed = None
    try:
        parsed = json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}|\[.*\]", text, re.S)
        if match:
            try:
                parsed = json.loads(match.group(0))
            except ValueError:
                parsed = None
    return {"text": text, "json": parsed}


async def ex_date_time(ctx, cfg, node):
    op = stringify(cfg.get("operation", "now"))
    fmt = stringify(cfg.get("format") or "YYYY-MM-DD HH:mm")
    if op == "now":
        moment = dt.datetime.now(dt.timezone.utc)
    elif op == "format":
        moment = parse_datetime(need(cfg, "value", "مقدار تاریخ"))
    elif op == "add":
        moment = parse_datetime(need(cfg, "value", "مقدار تاریخ"))
        amount = to_number(cfg.get("amount", 0), 0)
        unit = stringify(cfg.get("unit", "days"))
        delta = { "minutes": dt.timedelta(minutes=amount), "hours": dt.timedelta(hours=amount),
                 "days": dt.timedelta(days=amount) }.get(unit)
        if delta is None:
            raise ConfigError("واحد زمان نامعتبر است.")
        moment = moment + delta
    else:
        raise ConfigError("عملیات تاریخ نامعتبر است.")
    return {"text": format_datetime(moment, fmt), "iso": moment.isoformat(), "timestamp": int(moment.timestamp())}


async def ex_format_date(ctx, cfg, node):
    moment = parse_datetime(need(cfg, "value", "مقدار تاریخ"))
    return {"text": format_datetime(moment, cfg.get("format") or "YYYY-MM-DD"),
            "iso": moment.isoformat(), "timestamp": int(moment.timestamp())}


async def ex_schedule_task(ctx, cfg, node):
    name = stringify(need(cfg, "task_name", "نام یکتای کار")).strip()
    mode = stringify(cfg.get("mode", "delay"))
    now = dt.datetime.now(dt.timezone.utc)
    if mode == "delay":
        minutes = to_number(need(cfg, "delay_minutes", "بعد از چند دقیقه"), -1)
        if minutes <= 0:
            raise ConfigError("مدت زمان‌بندی باید بیشتر از صفر دقیقه باشد.")
        target = now + dt.timedelta(minutes=minutes)
    else:
        target = parse_datetime(need(cfg, "run_at", "زمان اجرا"))
        if target <= now:
            raise ConfigError("زمان اجرا باید در آینده باشد.")
    wait_seconds = max(0.0, (target - now).total_seconds())
    ctx.vars["resume_at"] = target.isoformat()
    await ctx.io.delay(wait_seconds, name)
    return {"resume_at": target.isoformat()}


async def ex_cancel_task(ctx, cfg, node):
    name = stringify(need(cfg, "task_name", "نام کار")).strip()
    cancelled = await ctx.io.cancel_task(name)
    return {"cancelled": bool(cancelled)}


# ======================= G. Notifications & Admin =======================
async def ex_notify_admin(ctx, cfg, node):
    text = stringify(need(cfg, "text", "متن اعلان"))
    extra = [x.strip() for x in re.split(r"[,،\s]+", stringify(cfg.get("admin_ids", ""))) if x.strip()]
    count = await ctx.io.notify_admin(text, chat_ids=extra, buttons=get_buttons(cfg))
    return {"ok": True, "count": count}


async def ex_broadcast(ctx, cfg, node):
    text = stringify(need(cfg, "text", "متن پیام"))
    target = stringify(cfg.get("target", "all"))
    users = await ctx.io.list_users()
    recipients = []
    for user in users:
        if user.get("blocked"):
            continue
        if target == "active" and user.get("status") not in ("active", "vip"):
            continue
        if target == "tagged":
            tag = stringify(cfg.get("tag", "")).strip()
            if not tag or tag not in (user.get("tags") or []):
                continue
        if user.get("id"):
            recipients.append(user["id"])
    cap = int(min(max(to_number(cfg.get("max_recipients", 500), 500), 1), config.MAX_BROADCAST))
    recipients = recipients[:cap]
    rate = min(max(to_number(cfg.get("rate", 15), 15), 1), 25)
    result = await ctx.io.broadcast(text, recipients, buttons=get_buttons(cfg),
                                   parse_mode=parse_parse_mode(cfg.get("parse_mode")), rate=rate)
    return {"sent": int(result.get("sent", 0)), "failed": int(result.get("failed", 0))}


async def ex_activity_log(ctx, cfg, node):
    level = stringify(cfg.get("level", "info"))
    await ctx.io.log(level if level in ("info", "warn", "error") else "info",
                     stringify(need(cfg, "message", "متن گزارش")))
    return {"ok": True}


async def ex_error_notify(ctx, cfg, node):
    err = ctx.vars.get("error") or {}
    text = stringify(cfg.get("text", "")).strip()
    if not text:
        text = (f"⚠️ خطا در اجرای ربات\nبلوک: {err.get('node_title', 'نامشخص')}\n"
                f"پیام: {err.get('message', 'خطای نامشخص')}")
    count = await ctx.io.notify_admin(text)
    return {"ok": True, "count": count}


async def ex_execution_summary(ctx, cfg, node):
    titles = []
    for nid in ctx.visited:
        n = ctx.nodes.get(nid) or {}
        title = n.get("title") or n.get("type") or nid
        if not titles or titles[-1] != title:
            titles.append(title)
    lines = ["📊 خلاصه اجرا", f"کاربر: {ctx.user.get('first_name', '')} ({ctx.user.get('id', '')})",
             f"گام‌ها: {ctx.steps}", f"پیام‌ها: {ctx.stats.get('messages', 0)}",
             f"خطاها: {ctx.stats.get('errors', 0)}", "مسیر: " + " ← ".join(titles[-15:])]
    if is_truthy(cfg.get("include_vars")):
        try:
            lines.append("متغیرها: " + json.dumps(ctx.vars, ensure_ascii=False, default=str)[:600])
        except (TypeError, ValueError):
            pass
    text = "\n".join(lines)
    chat = stringify(cfg.get("chat_id", "")).strip()
    if chat:
        await ctx.io.send_message(chat, text)
    else:
        await ctx.io.notify_admin(text)
    return {"ok": True}


async def ex_admin_action(ctx, cfg, node):
    action = stringify(need(cfg, "action", "عملیات"))
    uid = stringify(need(cfg, "user_id", "شناسه کاربر")).strip()
    if action == "add_admin":
        await ctx.io.save_user(uid, {"is_admin": True})
    elif action == "remove_admin":
        await ctx.io.save_user(uid, {"is_admin": False})
    else:
        raise ConfigError("عملیات مدیریت نامعتبر است.")
    return {"ok": True}


# ======================= نگاشت نوع → Executor =======================
NODE_EXECUTORS = {
    # Triggers
    "start": ex_trigger, "command": ex_trigger, "message_received": ex_trigger,
    "callback_query": ex_trigger, "member_joined": ex_trigger, "member_left": ex_trigger,
    "scheduled": ex_trigger, "webhook": ex_trigger,
    # Messaging
    "send_message": ex_send_message, "edit_message": ex_edit_message, "delete_message": ex_delete_message,
    "forward_message": ex_forward_message, "copy_message": ex_copy_message,
    "send_photo": ex_send_photo, "send_video": ex_send_video, "send_document": ex_send_document,
    "send_audio": ex_send_audio, "send_location": ex_send_location, "send_contact": ex_send_contact,
    "send_media": ex_send_media, "answer_callback": ex_answer_callback, "pin_message": ex_pin_message,
    "unpin_message": ex_unpin_message, "send_invoice": ex_send_invoice,
    # Logic
    "if_else": ex_if_else, "switch": ex_switch, "compare": ex_compare, "logic_gate": ex_logic_gate,
    "delay": ex_delay, "loop": ex_loop, "stop_flow": ex_stop_flow, "call_subflow": ex_call_subflow,
    "return": ex_return, "wait_input": ex_wait_input, "error_handler": ex_error_handler,
    # Data
    "create_record": ex_create_record, "get_record": ex_get_record, "update_record": ex_update_record,
    "delete_record": ex_delete_record, "query_records": ex_query_records, "count_records": ex_count_records,
    "register_user": ex_register_user, "get_user": ex_get_user, "update_profile": ex_update_profile,
    "user_tags": ex_user_tags, "user_status": ex_user_status, "user_state": ex_user_state,
    "admin_check": ex_admin_check, "block_user": ex_block_user, "unblock_user": ex_unblock_user,
    "get_variable": ex_get_variable, "set_variable": ex_set_variable, "update_variable": ex_update_variable,
    "list_ops": ex_list_ops, "object_ops": ex_object_ops,
    # Interaction
    "reply_keyboard": ex_reply_keyboard, "inline_keyboard": ex_inline_keyboard,
    "input_text": ex_input_text, "input_number": ex_input_number, "input_file": ex_input_file,
    "form": ex_form, "confirmation": ex_confirmation, "selection": ex_selection,
    # Integration
    "http_request": ex_http_request, "json_select": ex_json_select, "ai_request": ex_ai_request,
    "date_time": ex_date_time, "format_date": ex_format_date, "schedule_task": ex_schedule_task,
    "cancel_task": ex_cancel_task, "custom_module": ex_custom_module,
    # Admin
    "notify_admin": ex_notify_admin, "broadcast": ex_broadcast, "activity_log": ex_activity_log,
    "error_notify": ex_error_notify, "execution_summary": ex_execution_summary,
    "admin_action": ex_admin_action,
}


async def execute_node(node, ctx, cfg):
    typ = node.get("type")
    executor = NODE_EXECUTORS.get(typ)
    if executor is None:
        raise ConfigError(f"نوع بلوک «{typ}» پشتیبانی نمی‌شود.")
    return await executor(ctx, cfg, node)

