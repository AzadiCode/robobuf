"""AI Planner: تبدیل درخواست طبیعی به عملیات ساختاری معتبر روی Node Registry."""
import json
import logging
import re

import config
import editor
from node_registry import CATEGORIES, NODES
from node_schemas import ConfigError

log = logging.getLogger("studio.ai")

ALLOWED_OPS = ("add_node", "update_node", "remove_node", "add_edge", "remove_edge", "add_var", "add_table", "remove_var")


def ai_configured():
    return bool(config.AI_API_KEY and config.AI_MODEL)


def require_ai():
    if not ai_configured():
        raise ConfigError("سرویس هوش مصنوعی تنظیم نشده است. متغیرهای AI_API_KEY و AI_MODEL (و در صورت نیاز AI_BASE_URL) را در تنظیمات سرور بگذارید.")


async def chat_completion(messages, temperature=0.7, max_tokens=800, json_mode=False, timeout=90):
    """فراخوانی سرویس سازگار با OpenAI (/chat/completions). واقعی، بدون شبیه‌سازی."""
    require_ai()
    import httpx
    base = config.AI_BASE_URL or "https://api.openai.com/v1"
    url = f"{base}/chat/completions"
    payload = {"model": config.AI_MODEL, "messages": messages,
               "temperature": max(0.0, min(float(temperature), 2.0)),
               "max_tokens": int(min(max(max_tokens, 16), config.AI_MAX_TOKENS))}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {config.AI_API_KEY}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException:
        raise ConfigError("سرویس هوش مصنوعی به‌موقع پاسخ نداد. دوباره تلاش کنید.")
    except httpx.HTTPError as exc:
        raise ConfigError(f"ارتباط با سرویس هوش مصنوعی برقرار نشد: {exc.__class__.__name__}")
    if resp.status_code != 200:
        try:
            err_msg = resp.json().get("error", {}).get("message", "")
        except ValueError:
            err_msg = ""
        hints = {
            401: "کلید هوش مصنوعی نامعتبر است (401).",
            403: "دسترسی به مدل هوش مصنوعی مجاز نیست (403).",
            404: "آدرس سرویس یا نام مدل هوش مصنوعی پیدا نشد (404).",
            429: "محدودیت مصرف یا اعتبار سرویس هوش مصنوعی (429).",
            400: "درخواست هوش مصنوعی نامعتبر بود (400). نام مدل یا max_tokens را بررسی کنید.",
        }
        hint = hints.get(resp.status_code, f"خطای سرویس هوش مصنوعی (HTTP {resp.status_code}).")
        raise ConfigError(hint + (f" {err_msg[:160]}" if err_msg else ""))
    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ConfigError("پاسخ سرویس هوش مصنوعی قابل خواندن نبود.")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return str(content or "")


def catalog_text():
    lines = []
    for cat in CATEGORIES:
        lines.append(f"\n## دسته {cat['id']} ({cat['title']})")
        for spec in NODES.values():
            if spec.category != cat["id"]:
                continue
            fields = []
            for f in spec.fields:
                flags = []
                if f.required:
                    flags.append("اجباری")
                if f.type not in ("text", "textarea", "number", "boolean"):
                    flags.append(f"نوع:{f.type}")
                if f.options:
                    flags.append("گزینه‌ها:" + "/".join(str(o.get("value")) for o in f.options))
                if f.show_if:
                    flags.append("نمایش اگر:" + json.dumps(f.show_if, ensure_ascii=False))
                fields.append(f"{f.key}({f.type}{',' + ','.join(flags) if flags else ''})")
            outputs = []
            for p in spec.outputs:
                if p.kind == "branch":
                    outputs.append(f"شاخه:{p.key}")
                else:
                    outputs.append(f"خروجی:{p.key}({p.data_type})")
            inputs = [f"ورودی:{p.key}" for p in spec.inputs]
            entry = " [Trigger]" if spec.entry else ""
            lines.append(f"- {spec.type} «{spec.title}»{entry}: {spec.description}")
            if fields:
                lines.append("  فیلدها: " + "، ".join(fields))
            if inputs:
                lines.append("  " + "، ".join(inputs))
            if outputs:
                lines.append("  " + "، ".join(outputs))
    return "\n".join(lines)


def workflow_brief(workflow):
    wf = editor.normalize_workflow(workflow or {})
    return {
        "nodes": [{"id": n["id"], "type": n["type"], "title": n["title"], "config": n["config"]} for n in wf["nodes"]],
        "edges": [{"id": e["id"], "source": e["source"], "sourceHandle": e["sourceHandle"],
                   "target": e["target"], "targetHandle": e["targetHandle"], "kind": e["kind"]} for e in wf["edges"]],
        "tables": wf["tables"], "var_defs": wf["var_defs"], "subflows": wf["subflows"],
    }


MODE_HINTS = {
    "build": "کاربر می‌خواهد یک گردش‌کار جدید از صفر بسازد. اگر گردش‌کار فعلی عمدتاً خالی است، بلوک‌ها را از ابتدا اضافه کن. اگر بلوک‌هایی وجود دارند که با درخواست هم‌خوانی ندارند، لازم نیست حذف کنی مگر کاربر خواسته باشد.",
    "modify": "کاربر می‌خواهد بخشی از گردش‌کار موجود را تغییر دهد یا قابلیت جدیدی اضافه کند. تا حد امکان ساختار موجود را حفظ کن و فقط تغییرات لازم را انجام بده.",
    "explain": "کاربر می‌خواهد گردش‌کار فعلی توضیح داده شود. operations باید یک فهرست خالی باشد و پاسخ کامل در message بیاید.",
    "fix": "کاربر می‌خواهد مشکلات اعتبارسنجی گردش‌کار برطرف شود. از فهرست خطاها/هشدارهای داده‌شده استفاده کن و کمترین تغییر لازم را انجام بده.",
}


def build_plan_messages(request, workflow, mode="build", diagnostics=None, previous_reply=None):
    system = f"""تو «AI Copilot» استودیوی ساخت ربات تلگرام هستی. فقط با Nodeهای واقعی فهرست زیر گردش‌کار می‌سازی.
هیچ Node جدیدی اختراع نکن، هیچ کدی تولید نکن و هیچ قابلیتی خارج از این فهرست پیشنهاد نده.

# قواعد پاسخ
- پاسخ را فقط به صورت یک شیء JSON معتبر بده. هیچ متن دیگری بیرون JSON نباشد.
- ساختار: {{"message": "توضیح کوتاه فارسی", "questions": ["..."], "operations": [ ... ]}}
- اگر درخواست مبهم است یا اطلاعات لازم نیست، سؤال‌های روشن‌کننده را در questions بگذار و operations را خالی بگذار.
- operationها فقط از این انواع هستند:
  1) {{"op":"add_node","id":"n_new1","type":"<type>","title":"<عنوان>","config":{{...}},"pos":{{"x":عدد,"y":عدد}}}}
  2) {{"op":"update_node","id":"<id موجود>","title":"<عنوان جدید>","config":{{...}}}}
  3) {{"op":"remove_node","id":"<id موجود>"}}
  4) {{"op":"add_edge","source":"<id>","sourceHandle":"exec","target":"<id>","targetHandle":"exec","kind":"exec"}}
  5) {{"op":"remove_edge","id":"<id اتصال>"}}
  6) {{"op":"add_table","name":"<نام انگلیسی کوچک>","label":"<عنوان>","fields":[{{"key":"<کلید انگلیسی>","label":"<عنوان>","type":"text|number|boolean|date"}}]}}
  7) {{"op":"add_var","name":"<نام>","type":"text|number|boolean|date|list|object","scope":"user|workflow|execution|global","default":""}}

# قواعد اتصال
- اتصال execution: kind="exec" (یا "conditional" اگر sourceHandle یکی از شاخه‌هاست). sourceHandle برای ادامه عادی "exec" است.
- شاخه‌های شرطی: if_else → "true" و "false"؛ switch → "case_1".."case_4" و "default"؛ loop → "body" و "done"؛ همه Nodeها شاخه خطای "error" دارند.
- اتصال داده: kind="data"، sourceHandle نام یکی از خروجی‌های داده مبدأ، targetHandle نام یکی از ورودی‌های مقصد.
- از هر خروجی (exec یا شاخه) فقط یک اتصال execution می‌توان گرفت. هر Node (به‌جز Trigger) فقط یک ورودی execution دارد.
- حتماً یک Trigger (start/command/message_received/callback_query/member_joined/member_left/scheduled/webhook) در گراف باشد و همه بلوک‌ها از آن قابل دسترسی باشند.
- برای حلقه (loop) انتهای مسیر body باید دوباره به همان Node حلقه وصل شود.

# قواعد داده و متن
- در متن‌ها از متغیرها استفاده کن: {{{{user.first_name}}}}، {{{{user.id}}}}، {{{{user.username}}}}، {{{{vars.نام}}}} (متغیر اجرا)، {{{{user_vars.نام}}}}، {{{{workflow.نام}}}}، {{{{out.<node_id>.<output>}}}} (خروجی بلوک)، {{{{input}}}}.
- مقدارهای keyvalue به شکل [{{"key":"...","value":"..."}}]، گزینه‌های selection به شکل [{{"label":"...","value":"..."}}]، دکمه‌های buttons به شکل [[{{"text":"...","action":"callback","value":"..."}}]] یا action="url" با value لینک، فیلدهای form به شکل [{{"key":"...","label":"...","type":"text|number|email|phone|file","required":true}}]، شرط‌های conditions به شکل [{{"left":"...","op":"eq|neq|gt|gte|lt|lte|contains|starts|ends|empty|not_empty","right":"...","value_type":"text|number|boolean|auto"}}].
- برای Nodeهایی که با جدول کار می‌کنند (create_record، query_records و ...) اول با add_table جدول را بساز و نام فنی فیلدها را دقیقاً مطابق فیلدهای جدول بگذار.
- اگر Node به زیرگردش‌کار نیاز دارد و زیرگردش‌کاری وجود ندارد، به‌جای آن از بلوک‌های مستقیم استفاده کن.

# کتابخانه Nodeها
{catalog_text()}
"""
    mode = mode if mode in MODE_HINTS else "build"
    diag_text = ""
    if diagnostics:
        errs = [f"- {e['message']}" for e in diagnostics.get("errors", [])[:12]]
        warns = [f"- {e['message']}" for e in diagnostics.get("warnings", [])[:8]]
        diag_text = "\n\n# خطاها و هشدارهای اعتبارسنجی فعلی\n" + ("\n".join(errs) if errs else "بدون خطا") + (
            "\nهشدارها:\n" + "\n".join(warns) if warns else "")
    user_msg = (f"# حالت: {mode}\n{MODE_HINTS[mode]}\n\n# درخواست کاربر\n{request}\n\n"
                f"# گردش‌کار فعلی (JSON)\n{json.dumps(workflow_brief(workflow), ensure_ascii=False)}"
                f"{diag_text}\n\nحالا JSON پاسخ را بده.")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user_msg}]
    if previous_reply:
        messages.append({"role": "assistant", "content": previous_reply[:4000]})
        messages.append({"role": "user", "content": "پاسخ قبلی JSON معتبر نبود. فقط یک شیء JSON معتبر مطابق ساختار خواسته‌شده بده."})
    return messages


def parse_plan_json(text):
    raw = str(text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    candidates = [raw]
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        candidates.append(raw[start:end + 1])
    for cand in candidates:
        try:
            data = json.loads(cand)
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    return None


def normalize_plan(data):
    message = str(data.get("message") or "").strip() if isinstance(data, dict) else ""
    questions = data.get("questions") if isinstance(data, dict) else []
    if not isinstance(questions, list):
        questions = [str(questions)] if questions else []
    questions = [str(q).strip() for q in questions if str(q).strip()][:5]
    ops = data.get("operations") if isinstance(data, dict) else []
    if not isinstance(ops, list):
        ops = []
    clean_ops = []
    for op in ops[:120]:
        if isinstance(op, dict) and str(op.get("op")) in ALLOWED_OPS:
            clean_ops.append(op)
    return {"message": message, "questions": questions, "operations": clean_ops}


async def plan(request, workflow, mode="build", diagnostics=None):
    require_ai()
    messages = build_plan_messages(request, workflow, mode, diagnostics)
    text = await chat_completion(messages, temperature=0.2, max_tokens=config.AI_MAX_TOKENS, json_mode=True)
    data = parse_plan_json(text)
    if data is None:
        retry_messages = build_plan_messages(request, workflow, mode, diagnostics, previous_reply=text)
        text = await chat_completion(retry_messages, temperature=0.1, max_tokens=config.AI_MAX_TOKENS, json_mode=True)
        data = parse_plan_json(text)
    if data is None:
        raise ConfigError("پاسخ هوش مصنوعی JSON معتبر نبود. لطفاً دوباره درخواست را بفرستید.")
    return normalize_plan(data)
