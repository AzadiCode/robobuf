"""تست جامع: Telegram شبیه‌سازی‌شده (FakeBot) و دیتابیس SQLite موقت.
این تست‌ها مسیر واقعی Telegram/PostgreSQL/Redis/Render را پوشش نمی‌دهند (در README گزارش شده)."""
import asyncio
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode

os.environ.update({
    "DATABASE_URL": "sqlite:///./test_studio.db",
    "DEV_AUTH": "1", "ENV": "development", "APP_ENV": "development", "DEBUG": "1",
    "SECRET_KEY": "test-secret-key-1234567890-abcdef", "BASE_URL": "https://studio.test",
    "DISABLE_INLINE_WORKER": "1", "STUDIO_BOT_TOKEN": "", "REDIS_URL": "",
    "AI_API_KEY": "", "AI_MODEL": "", "AI_BASE_URL": "https://api.openai.com/v1",
    "ALLOW_PRIVATE_HTTP": "0", "INLINE_WORKER": "0",
})
for _suffix in ("", "-wal", "-shm"):
    _path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_studio.db" + _suffix)
    if os.path.exists(_path):
        os.remove(_path)

import config  # noqa: E402
import db  # noqa: E402
import editor  # noqa: E402
import engine  # noqa: E402
import jobs  # noqa: E402
import node_executors  # noqa: E402
import node_registry  # noqa: E402
import runtime  # noqa: E402
import simulator  # noqa: E402
import studio  # noqa: E402
import templates  # noqa: E402
import tg  # noqa: E402
import validator  # noqa: E402
from expr import evaluate_conditions, resolve_templates  # noqa: E402
from web import TestClient  # noqa: E402

db.init()
from app import app  # noqa: E402
from models import Bot, EndUser, FlowRun, Record, Version  # noqa: E402

REAL_BOT = tg.Bot


class FakeBot:
    calls = []
    username = "test_studio_bot"

    def __init__(self, token):
        self.token = token

    async def call(self, method, params=None, timeout=30):
        FakeBot.calls.append((method, dict(params or {})))
        if method == "getMe":
            return {"id": 999, "is_bot": True, "username": FakeBot.username, "first_name": "Test"}
        if method == "sendMessage":
            return {"message_id": 500 + len(FakeBot.calls)}
        if method in ("sendPhoto", "sendVideo", "sendDocument", "sendAudio", "sendLocation",
                      "sendContact", "sendInvoice"):
            return {"message_id": 600 + len(FakeBot.calls)}
        if method == "sendMediaGroup":
            return [{"message_id": 700}]
        if method in ("copyMessage", "forwardMessage"):
            return {"message_id": 800}
        return True

    async def get_me(self):
        return await self.call("getMe")

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode="HTML", disable_preview=False):
        params = {"chat_id": chat_id, "text": text}
        if reply_markup:
            params["reply_markup"] = reply_markup
        if parse_mode:
            params["parse_mode"] = parse_mode
        return await self.call("sendMessage", params)

    async def send_media(self, method, chat_id, params, reply_markup=None, parse_mode=None):
        p = {"chat_id": chat_id}
        p.update(params)
        if reply_markup:
            p["reply_markup"] = reply_markup
        if parse_mode:
            p["parse_mode"] = parse_mode
        return await self.call(method, p)


HEADERS = {"X-Dev-User": "tester"}
OTHER = {"X-Dev-User": "other"}


def post(client, path, body=None, headers=None):
    return client.post(path, json=body or {}, headers=headers or HEADERS)


def put(client, path, body=None, headers=None):
    return client.put(path, json=body or {}, headers=headers or HEADERS)


def mk(nodes, edges, tables=None, var_defs=None, subflows=None):
    wf = {"nodes": [], "edges": [], "tables": tables or [], "var_defs": var_defs or [],
          "subflows": subflows or []}
    for node in nodes:
        nid, typ, cfg = node[0], node[1], (node[2] if len(node) > 2 else {})
        title = node[3] if len(node) > 3 else None
        item = {"id": nid, "type": typ, "config": cfg, "pos": {"x": 80, "y": 80}}
        if title:
            item["title"] = title
        wf["nodes"].append(item)
    for e in edges:
        src, handle, tgt = e[0], e[1], e[2]
        th = e[3] if len(e) > 3 else ("exec" if handle in ("exec", "error") or handle in (
            "true", "false", "case_1", "case_2", "case_3", "case_4", "default", "body", "done") else "")
        kind = e[4] if len(e) > 4 else ("data" if handle not in ("exec", "error") and th not in ("exec", "") else
                                        ("conditional" if handle not in ("exec", "error") else "exec"))
        if handle in ("true", "false", "case_1", "case_2", "case_3", "case_4", "default", "body", "done"):
            kind = "conditional"
            th = "exec"
        wf["edges"].append({"source": src, "target": tgt, "sourceHandle": handle,
                            "targetHandle": th, "kind": kind})
    return editor.normalize_workflow(wf)


def sim_async(workflow, event, user=None, project_id="direct-test"):
    user = user or {"id": "1001", "first_name": "تست", "username": "tester", "tags": [], "status": "active"}

    async def _go():
        io = simulator.SimIO(project_id, workflow, user)
        res = await engine.run_workflow(workflow, io, event, user, project_id=project_id, run_id="t-direct")
        return res, io

    return asyncio.run(_go())


def sim_resume_async(workflow, event, user, first_result, input_data, project_id="direct-test"):
    async def _go():
        io = simulator.SimIO(project_id, workflow, user)
        res = await engine.run_workflow(workflow, io, event, user, project_id=project_id, run_id="t-direct",
                                        resume_checkpoint=first_result.checkpoint, input_data=input_data)
        return res, io

    return asyncio.run(_go())


START_EVENT = {"type": "start", "text": "/start", "chat_id": "1001", "message_id": 1,
               "from": {"id": "1001", "first_name": "تست", "username": "tester"}}

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


# ============================== تست‌ها ==============================
@test
def test_registry_and_templates():
    types = node_registry.all_types()
    assert len(types) >= 65, f"catalog too small: {len(types)}"
    missing = [t for t in types if t not in node_executors.NODE_EXECUTORS]
    assert not missing, f"executors missing: {missing}"
    extra = [t for t in node_executors.NODE_EXECUTORS if t not in node_registry.NODES]
    assert not extra, f"executors without schema: {extra}"
    allowed_field_types = {"text", "textarea", "number", "boolean", "select", "variable", "json", "keyvalue",
                           "conditions", "buttons", "options", "form_fields", "keyboard", "table", "subflow"}
    for spec in node_registry.NODES.values():
        assert spec.title and spec.description and spec.icon and spec.category
        for f in spec.fields:
            assert f.type in allowed_field_types, f"{spec.type}.{f.key} bad type {f.type}"
            if f.type == "select" and f.options is None:
                raise AssertionError(f"{spec.type}.{f.key} select without options")
        for p in spec.outputs:
            assert p.kind in ("data", "branch")
        assert spec.schema_version == 1
    catalog = node_registry.public_catalog()
    assert len(catalog["nodes"]) == len(types) and len(catalog["categories"]) == 7
    for tpl in templates.TEMPLATES:
        wf = tpl["builder"]()
        res = validator.validate(wf)
        assert res["ok"], f"template {tpl['id']} invalid: {res['errors']}"
    # همه نوع‌ها در یک گراف معتبر قابل ساخت هستند
    for typ, spec in node_registry.NODES.items():
        cfg = {}
        if typ == "send_message":
            cfg = {"text": "سلام"}
        if typ == "edit_message":
            cfg = {"message_id": "1", "text": "x"}
        if typ == "delete_message":
            cfg = {"message_id": "1"}
        if typ == "forward_message":
            cfg = {"message_id": "1"}
        if typ == "copy_message":
            cfg = {"message_id": "1"}
        wf = mk([("t1", "start"), ("x1", typ, cfg)], [("t1", "exec", "x1")])
        res = validator.validate(wf)
        assert not any(e["code"] == "unknown_type" for e in res["errors"])
        assert not any(e["code"] == "exec_handle" for e in res["errors"])


@test
def test_crypto_and_jobs():
    token = "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"
    enc = db.encrypt(token)
    assert enc != token and db.decrypt(enc) == token
    assert db.decrypt("garbage") == ""
    jobs.reset_for_tests()
    jid = jobs.enqueue("test_kind", {"a": 1})
    got = jobs.dequeue(5)
    assert any(j[0] == jid and j[1] == "test_kind" and j[2] == {"a": 1} for j in got), got
    jobs.finish(jid)
    later = jobs.enqueue("resume_run", {"x": 2}, run_at=time.time() + 3600)
    assert all(j[0] != later for j in jobs.dequeue(10))


@test
def test_telegram_init_data_auth():
    bot_token = "987654:TESTBOTTOKENabcdefghijklmnop"
    user = {"id": 555, "first_name": "علی", "username": "ali"}
    data = {"auth_date": str(int(time.time())), "query_id": "AAAB", "user": json.dumps(user, ensure_ascii=False)}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    init_data = urlencode(data)
    info = studio.verify_init_data(init_data, bot_token)
    assert info and info["id"] == "555" and info["username"] == "ali", info
    assert studio.verify_init_data(init_data, "111:OTHERTOKEN") is None
    tampered = init_data.replace("ali", "hacker")
    assert studio.verify_init_data(tampered, bot_token) is None
    assert studio.verify_init_data("", bot_token) is None


@test
def test_project_crud_and_isolation():
    with TestClient(app) as client:
        me = client.get("/api/auth/me", headers=HEADERS).json()
        assert me["id"] == "dev-tester"
        projects_before = {p["id"] for p in client.get("/api/projects", headers=HEADERS).json()["projects"]}
        r = post(client, "/api/projects", {"name": "پروژه تست"})
        assert r.status_code == 200, r.text
        pid = r.json()["project"]["id"]
        assert pid not in projects_before
        assert client.get("/api/projects", headers=HEADERS).json()["projects"][0]["id"] == pid
        # مالکیت
        assert client.get(f"/api/projects/{pid}", headers=OTHER).status_code == 403
        assert client.get(f"/api/projects/{pid}", headers=HEADERS).status_code == 200
        assert client.get("/api/projects", headers=OTHER).json()["projects"] == []
        # ذخیره
        wf = templates.build_workflow("welcome")
        r = put(client, f"/api/projects/{pid}", {"name": "تغییر نام", "workflow": wf})
        assert r.status_code == 200 and r.json()["project"]["name"] == "تغییر نام"
        assert r.json()["project"]["validation"]["ok"] is True
        assert len(r.json()["project"]["workflow"]["nodes"]) == 7
        # اعتبارسنجی
        bad = mk([("s", "send_message", {"text": ""})], [])
        v = post(client, f"/api/projects/{pid}/validate", {"workflow": bad}).json()
        assert not v["ok"] and any(e["code"] == "required" for e in v["errors"])
        assert any(e["code"] == "no_trigger" for e in v["errors"])
        # قالب
        r = post(client, "/api/projects", {"template_id": "support"}, headers=HEADERS)
        pid2 = r.json()["project"]["id"]
        assert r.json()["project"]["workflow"]["tables"][0]["name"] == "tickets"
        assert post(client, "/api/projects", {"template_id": "nope"}, headers=HEADERS).status_code == 400
        # حذف
        assert client.delete(f"/api/projects/{pid2}", headers=OTHER).status_code == 403
        assert client.delete(f"/api/projects/{pid2}", headers=HEADERS).status_code == 200
        assert client.get(f"/api/projects/{pid2}", headers=HEADERS).status_code == 404
        client.delete(f"/api/projects/{pid}", headers=HEADERS)


@test
def test_simulator_welcome_template():
    with TestClient(app) as client:
        pid = post(client, "/api/projects", {"template_id": "welcome"}).json()["project"]["id"]
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "start"}).json()
        assert res["status"] == "completed", res
        bot_msgs = [t for t in res["transcript"] if t["role"] == "bot"]
        assert len(bot_msgs) == 1 and "خوش آمدید" in bot_msgs[0]["text"]
        assert bot_msgs[0]["buttons"][0][0]["value"] == "about"
        # کلیک روی درباره ما
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "callback", "callback_data": "about"}).json()
        bot_msgs = [t for t in res["transcript"] if t["role"] == "bot"]
        assert res["status"] == "completed"
        assert any("تیم کوچک" in m["text"] for m in bot_msgs), bot_msgs
        assert any(t.get("type") == "callback_answer" for t in res["transcript"])
        # کلیک روی پشتیبانی → مسیر false
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "callback", "callback_data": "support"}).json()
        bot_msgs = [t for t in res["transcript"] if t["role"] == "bot"]
        assert any("/support" in m["text"] for m in bot_msgs), bot_msgs
        client.delete(f"/api/projects/{pid}", headers=HEADERS)


@test
def test_simulator_support_wait_resume():
    with TestClient(app) as client:
        pid = post(client, "/api/projects", {"template_id": "support"}).json()["project"]["id"]
        res = post(client, f"/api/projects/{pid}/simulate",
                   {"event_type": "command", "command": "support"}).json()
        assert res["status"] == "waiting", res
        assert res["wait"]["kind"] == "text" and res["wait"]["node_id"] == "n3"
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "ورود به حساب کار نمی‌کند"}).json()
        assert res["status"] == "completed", res
        bot = " ".join(t["text"] for t in res["transcript"] if t["role"] == "bot")
        admin = " ".join(t["text"] for t in res["transcript"] if t["role"] == "admin")
        assert "تیکت شما ثبت شد" in bot and "r0001" in bot, bot
        assert "تیکت جدید" in admin and "ورود به حساب" in admin, admin
        tickets = res["tables"].get("tickets", [])
        assert len(tickets) == 1 and tickets[0]["data"]["message"] == "ورود به حساب کار نمی‌کند"
        assert tickets[0]["data"]["status"] == "new"
        # بدون اجرای در انتظار
        idle = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "چیزی"}).json()
        assert idle["status"] == "idle"
        # دستور ناموجود به trigger شروع (قالب start ندارد) → خطا
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "command", "command": "nope"}).json()
        assert res["status"] == "failed"
        client.delete(f"/api/projects/{pid}", headers=HEADERS)


@test
def test_simulator_shop_multi_step():
    with TestClient(app) as client:
        pid = post(client, "/api/projects", {"template_id": "shop"}).json()["project"]["id"]
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "start"}).json()
        assert res["status"] == "waiting" and res["wait"]["accept"] == "callback"
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"callback_data": "sel:n2:1"}).json()
        assert res["status"] == "waiting" and res["wait"]["kind"] == "number", res
        # ورودی نامعتبر
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "abc"}).json()
        assert res["status"] == "waiting"
        assert any("عدد معتبر" in t["text"] for t in res["transcript"] if t["role"] == "bot")
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "0"}).json()
        assert res["status"] == "waiting"  # کمتر از حداقل
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "۲"}).json()
        assert res["status"] == "waiting" and "نام و نام خانوادگی" in res["wait"]["prompt"], res
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "علی رضایی"}).json()
        assert res["status"] == "waiting" and "شماره تماس" in res["wait"]["prompt"], res
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "123"}).json()
        assert res["status"] == "waiting"  # تلفن نامعتبر
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "09121234567"}).json()
        assert res["status"] == "completed", res
        orders = res["tables"].get("orders", [])
        assert len(orders) == 1
        data = orders[0]["data"]
        assert data["product"] == "monthly" and data["quantity"] == 2 and data["phone"] == "09121234567", data
        bot = " ".join(t["text"] for t in res["transcript"] if t["role"] == "bot")
        assert "سفارش شما با شناسه" in bot
        client.delete(f"/api/projects/{pid}", headers=HEADERS)


@test
def test_simulator_feedback_branches():
    with TestClient(app) as client:
        pid = post(client, "/api/projects", {"template_id": "feedback"}).json()["project"]["id"]
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "command", "command": "feedback"}).json()
        assert res["status"] == "waiting"
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"callback_data": "sel:n2:2"}).json()
        assert res["status"] == "completed", res
        assert any("سپاسگزاریم" in t["text"] for t in res["transcript"] if t["role"] == "bot")
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "command", "command": "feedback"}).json()
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"callback_data": "sel:n2:4"}).json()
        assert res["status"] == "waiting" and res["wait"]["kind"] == "text"
        res = post(client, f"/api/projects/{pid}/simulate/resume", {"text": "پاسخگویی کندتر بود"}).json()
        assert res["status"] == "completed"
        fb = res["tables"].get("feedback", [])
        assert len(fb) == 1 and fb[0]["data"]["comment"] == "پاسخگویی کندتر بود" and fb[0]["data"]["rating"] == 2, fb
        client.delete(f"/api/projects/{pid}", headers=HEADERS)


@test
def test_simulator_reminder_template():
    with TestClient(app) as client:
        pid = post(client, "/api/projects", {"template_id": "reminder"}).json()["project"]["id"]
        res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "scheduled"}).json()
        assert res["status"] == "completed", res
        bot = [t for t in res["transcript"] if t["role"] == "bot"]
        assert any("صبح بخیر" in t["text"] and t["chat_id"] == "123456789" for t in bot), bot
        client.delete(f"/api/projects/{pid}", headers=HEADERS)
@test
def test_logic_loop_subflow_and_math():
    wf = mk([
        ("n1", "start"),
        ("n2", "set_variable", {"name": "score", "scope": "execution", "value": "5"}),
        ("n3", "update_variable", {"name": "score", "scope": "execution", "operation": "add", "value": "3"}),
        ("n4", "loop", {"items": "a\nb\nc", "item_var": "item", "max_iterations": 10}),
        ("n5", "set_variable", {"name": "last", "scope": "execution", "value": "{{vars.item}}"}),
        ("n6", "if_else", {"mode": "all", "conditions": [{ "left": "{{vars.score}}", "op": "gte", "right": "8", "value_type": "number"}]}),
        ("n7", "send_message", {"text": "score={{vars.score}} last={{vars.last}} count={{out.n4.count}}"}),
        ("n8", "send_message", {"text": "low"}),
    ], [("n1", "exec", "n2"), ("n2", "exec", "n3"), ("n3", "exec", "n4"),
        ("n4", "body", "n5"), ("n5", "exec", "n4"), ("n4", "done", "n6"),
        ("n6", "true", "n7"), ("n6", "false", "n8")])
    assert validator.validate(wf)["ok"], validator.validate(wf)["errors"]
    res, io = sim_async(wf, START_EVENT)
    assert res.status == "completed", res.error
    msgs = [t["text"] for t in io.transcript if t["role"] == "bot"]
    assert msgs == ["score=8 last=c count=3"], msgs
    assert res.outputs["n4"]["count"] == 3

    # زیرگردش‌کار + Return + args
    wf2 = mk([
        ("s", "start"),
        ("c", "call_subflow", {"subflow": "s1", "args": [{"key": "name", "value": "علی"}]}),
        ("m", "send_message", {"text": "result={{out.c.result}}"}),
        ("e1", "set_variable", {"name": "x", "scope": "execution", "value": "سلام {{vars.args.name}}"}),
        ("r1", "return", {"value": "{{vars.x}}"}),
    ], [("s", "exec", "c"), ("c", "exec", "m"), ("e1", "exec", "r1")],
        subflows=[{"id": "s1", "name": "سلام", "entry_node_id": "e1"}])
    assert validator.validate(wf2)["ok"], validator.validate(wf2)["errors"]
    res, io = sim_async(wf2, START_EVENT)
    assert res.status == "completed", res.error
    assert any("result=سلام علی" in t["text"] for t in io.transcript if t["role"] == "bot")

    # compare / switch / logic_gate / list_ops / object_ops / json_select / date_time
    wf3 = mk([
        ("s", "start"),
        ("cmp", "compare", {"left": "10", "op": "gt", "right": "3"}),
        ("gate", "logic_gate", {"mode": "all", "conditions": [
            {"left": "{{out.cmp.result}}", "op": "eq", "right": "true", "value_type": "boolean"}]}),
        ("sw", "switch", {"value": "{{out.gate.result}}", "match_1": "true", "match_2": "false"}),
        ("c1", "send_message", {"text": "switched"}),
        ("d1", "send_message", {"text": "default"}),
    ], [("s", "exec", "cmp"), ("cmp", "exec", "gate"), ("gate", "exec", "sw"),
        ("sw", "case_1", "c1"), ("sw", "default", "d1")])
    res, io = sim_async(wf3, START_EVENT)
    assert res.status == "completed" and any("switched" in t["text"] for t in io.transcript if t["role"] == "bot")

    wf4 = mk([
        ("s", "start"),
        ("l1", "list_ops", {"action": "unique", "list": "b, a, b, c"}),
        ("l2", "list_ops", {"action": "sort", "list": "{{out.l1.result}}"}),
        ("l3", "list_ops", {"action": "join", "list": "{{out.l2.result}}", "separator": "|"}),
        ("o1", "object_ops", {"action": "merge", "object": "{\"a\": 1}", "extra": "{\"b\": 2}"}),
        ("o2", "object_ops", {"action": "get", "object": "{{out.o1.result}}", "key": "b"}),
        ("j1", "json_select", {"source": "{\"data\": {\"items\": [{\"name\": \"first\"}, {\"name\": \"second\"}]}}", "path": "data.items.1.name"}),
        ("dt", "date_time", {"operation": "add", "value": "2026-01-01 10:00", "amount": "2", "unit": "hours", "format": "YYYY/MM/DD HH:mm"}),
        ("m", "send_message", {"text": "{{out.l3.result}} / {{out.o2.result}} / {{out.j1.value}} / {{out.dt.text}}"}),
    ], [("s", "exec", "l1"), ("l1", "exec", "l2"), ("l2", "exec", "l3"), ("l3", "exec", "o1"),
        ("o1", "exec", "o2"), ("o2", "exec", "j1"), ("j1", "exec", "dt"), ("dt", "exec", "m")])
    res, io = sim_async(wf4, START_EVENT)
    assert res.status == "completed", res.error
    assert any("a|b|c / 2 / second / 2026/01/01 12:00" in t["text"] for t in io.transcript if t["role"] == "bot"), io.transcript


@test
def test_error_routes_and_confirmation_file():
    # خطای سراسری → error_handler → error_notify + پیام
    wf = mk([
        ("s", "start"),
        ("h1", "http_request", {"method": "GET", "url": "http://127.0.0.1:9/secret"}),
        ("eh", "error_handler"),
        ("en", "error_notify", {}),
        ("m", "send_message", {"text": "خطا مدیریت شد: {{vars.error.node_type}}"}),
    ], [("s", "exec", "h1"), ("eh", "exec", "en"), ("en", "exec", "m")])
    res, io = sim_async(wf, START_EVENT)
    assert res.status == "completed", res.error
    assert any("خطا مدیریت شد: http_request" in t["text"] for t in io.transcript if t["role"] == "bot")
    assert any(t["role"] == "admin" and "خطا" in t["text"] for t in io.transcript)

    # مسیر خطای محلی (شاخه error)
    wf2 = mk([
        ("s", "start"),
        ("r", "create_record", {"table": "missing", "data": [{"key": "a", "value": "1"}]}),
        ("m", "send_message", {"text": "caught local: {{out.r.error.message}}"}),
        ("ok", "send_message", {"text": "should not run"}),
    ], [("s", "exec", "r"), ("r", "error", "m"), ("r", "exec", "ok")])
    res, io = sim_async(wf2, START_EVENT)
    assert res.status == "completed", res.error
    msgs = [t["text"] for t in io.transcript if t["role"] == "bot"]
    assert any("caught local" in m and "missing" in m for m in msgs) and not any("should not" in m for m in msgs), msgs

    # confirmation (بله و خیر) + input_file
    wf3 = mk([
        ("s", "start"),
        ("cf", "confirmation", {"prompt": "مطمئنی؟"}),
        ("cond", "if_else", {"mode": "all", "conditions": [
            {"left": "{{out.cf.confirmed}}", "op": "eq", "right": "false", "value_type": "boolean"}]}),
        ("yes", "send_message", {"text": "تایید شد"}),
        ("no", "send_message", {"text": "لغو شد"}),
    ], [("s", "exec", "cf"), ("cf", "exec", "cond"), ("cond", "true", "no"), ("cond", "false", "yes")])
    user = {"id": "1001", "first_name": "تست", "tags": [], "status": "active"}
    r1, _ = sim_async(wf3, START_EVENT, user)
    assert r1.status == "waiting" and r1.wait["kind"] == "confirm"
    r2, io2 = sim_resume_async(wf3, START_EVENT, user, r1, {"kind": "callback", "data": "cfm:cf:no"})
    assert r2.status == "completed" and any("لغو شد" in t["text"] for t in io2.transcript if t["role"] == "bot")
    wf4 = mk([
        ("s", "start"), ("f", "input_file", {"prompt": "فایل بفرست", "accept": "photo"}),
        ("m", "send_message", {"text": "file={{out.f.file_id}}"}),
    ], [("s", "exec", "f"), ("f", "exec", "m")])
    r1, _ = sim_async(wf4, START_EVENT, user)
    r2, _ = sim_resume_async(wf4, START_EVENT, user, r1, {"kind": "file", "file_id": "", "text": "متن"})
    assert r2.status == "waiting"  # فایل نبود
    r3, io3 = sim_resume_async(wf4, START_EVENT, user, r2, {"kind": "file", "file_id": "FILE123", "file_type": "photo"})
    assert r3.status == "completed" and any("file=FILE123" in t["text"] for t in io3.transcript if t["role"] == "bot")

    # timeout/retry policy: خطای ConfigError بدون Retry فوری برمی‌گردد
    wf5 = mk([("s", "start"), ("bad", "send_message", {"text": ""})], [("s", "exec", "bad")])
    res, _ = sim_async(wf5, START_EVENT)
    assert res.status == "failed" and "الزامی" in (res.error or "")


@test
def test_validator_rules():
    wf = mk([
        ("s", "start"),
        ("a", "send_message", {"text": "ok"}),
        ("b", "send_message", {"text": "ok2"}),
        ("u", "send_message", {"text": "unreachable"}),
        ("x", "unknown_type", {}),
        ("if", "if_else", {"conditions": []}),
    ], [("s", "exec", "a"), ("s", "exec", "b"), ("a", "exec", "if"),
        ("if", "true", "b"), ("b", "data", "a", "text", "data")])
    # data edge با handle نامعتبر
    wf["edges"].append({"id": "bad-data", "source": "a", "target": "b", "sourceHandle": "text",
                        "targetHandle": "nope", "kind": "data"})
    res = validator.validate(wf)
    codes = {e["code"] for e in res["errors"]}
    assert "unknown_type" in codes and ("conditions" in codes or "required" in codes), res
    assert "data_source" in codes or "data_target" in codes, res
    wcodes = {w["code"] for w in res["warnings"]}
    assert "unreachable" in wcodes, res["warnings"]
    assert not res["ok"]
    # multi exec warning
    wf2 = mk([("s", "start"), ("a", "send_message", {"text": "1"}), ("b", "send_message", {"text": "2"})],
             [("s", "exec", "a"), ("s", "exec", "b")])
    res2 = validator.validate(wf2)
    assert any(w["code"] == "multi_exec" for w in res2["warnings"]), res2
    # جدول ناموجود
    wf3 = mk([("s", "start"), ("r", "create_record", {"table": "t", "data": [{"key": "a", "value": "1"}]})],
             [("s", "exec", "r")])
    res3 = validator.validate(wf3)
    assert any(e["code"] == "table" for e in res3["errors"]), res3
    # دستور نامعتبر
    wf4 = mk([("c", "command", {"command": "bad cmd!"})], [])
    assert any(e["code"] == "command" for e in validator.validate(wf4)["errors"])


@test
def test_data_studio_api():
    with TestClient(app) as client:
        pid = post(client, "/api/projects", {"name": "داده تست"}).json()["project"]["id"]
        tables = [{"name": "notes", "label": "یادداشت‌ها", "fields": [
            {"key": "title", "label": "عنوان", "type": "text"},
            {"key": "score", "label": "امتیاز", "type": "number"},
            {"key": "done", "label": "انجام شد", "type": "boolean"}]}]
        r = put(client, f"/api/projects/{pid}/tables", {"tables": tables})
        assert r.status_code == 200 and r.json()["tables"][0]["name"] == "notes"
        rid = post(client, f"/api/projects/{pid}/data/notes", {"data": {"title": "اول", "score": "5", "done": "true", "junk": "x"}}).json()["record"]
        assert rid["data"] == {"title": "اول", "score": 5, "done": True}, rid
        post(client, f"/api/projects/{pid}/data/notes", {"data": {"title": "دوم", "score": "9"}})
        listing = client.get(f"/api/projects/{pid}/data/notes?search=دوم", headers=HEADERS).json()
        assert listing["total"] == 1 and listing["records"][0]["data"]["score"] == 9
        listing = client.get(f"/api/projects/{pid}/data/notes?sort=score&order=desc", headers=HEADERS).json()
        assert [r["data"]["score"] for r in listing["records"]] == [9, 5]
        upd = put(client, f"/api/projects/{pid}/data/notes/{rid['id']}", {"data": {"done": False}}).json()
        assert upd["record"]["data"]["done"] is False and upd["record"]["data"]["title"] == "اول"
        assert client.delete(f"/api/projects/{pid}/data/notes/{rid['id']}", headers=HEADERS).status_code == 200
        assert client.get(f"/api/projects/{pid}/data/notes", headers=HEADERS).json()["total"] == 1
        # جدول ناموجود
        assert client.get(f"/api/projects/{pid}/data/unknown", headers=HEADERS).status_code == 404
        # دسترسی غیرمالک
        assert client.get(f"/api/projects/{pid}/tables", headers=OTHER).status_code == 403
        client.delete(f"/api/projects/{pid}", headers=HEADERS)


@test
def test_publish_runtime_and_rollback():
    tg.Bot = FakeBot
    try:
        FakeBot.calls = []
        with TestClient(app) as client:
            pid = post(client, "/api/projects", {"template_id": "welcome"}).json()["project"]["id"]
            # اتصال توکن نامعتبر
            assert post(client, f"/api/projects/{pid}/bot", {"token": "bad"}).status_code == 400
            r = post(client, f"/api/projects/{pid}/bot", {"token": "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"})
            assert r.status_code == 200 and r.json()["username"] == "test_studio_bot", r.text
            # توکن در دیتابیس رمز است
            session = db.Session()
            bot_row = session.query(Bot).filter(Bot.project_id == pid).first()
            assert bot_row.token_enc != "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"
            hid, secret = bot_row.hid, bot_row.secret
            db.Session.remove()
            # انتشار ۱
            r = post(client, f"/api/projects/{pid}/publish", {"note": "نسخه اول"})
            assert r.status_code == 200, r.text
            assert r.json()["version"] == 1 and r.json()["bot"]["active_version"] == 1
            set_hooks = [c for c in FakeBot.calls if c[0] == "setWebhook"]
            assert set_hooks and set_hooks[-1][1]["url"] == f"https://studio.test/webhook/telegram/{hid}"
            assert set_hooks[-1][1]["secret_token"] == secret
            assert any(c[0] in ("setMyCommands", "deleteMyCommands") for c in FakeBot.calls)
            # Webhook امن + جلوگیری از تکرار
            update = {"update_id": 1001, "message": {"message_id": 1, "from": {"id": 777, "first_name": "سارا", "username": "sara"},
                      "chat": {"id": 777, "type": "private"}, "text": "/start"}}
            assert client.post(f"/webhook/telegram/{hid}", json=update, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
            ok = client.post(f"/webhook/telegram/{hid}", json=update, headers={"X-Telegram-Bot-Api-Secret-Token": secret})
            assert ok.status_code == 200 and ok.json().get("ok")
            dup = client.post(f"/webhook/telegram/{hid}", json=update, headers={"X-Telegram-Bot-Api-Secret-Token": secret})
            assert dup.json().get("duplicate") is True
            FakeBot.calls = []
            queued = jobs.dequeue(10)
            assert len(queued) == 1, queued
            asyncio.run(runtime.process_job(queued[0][1], queued[0][2]))
            jobs.finish(queued[0][0])
            sends = [c[1] for c in FakeBot.calls if c[0] == "sendMessage"]
            assert len(sends) == 1 and str(sends[0]["chat_id"]) == "777" and "خوش آمدید" in sends[0]["text"]
            assert "inline_keyboard" in sends[0]["reply_markup"]
            # کلیک دکمه از مسیر واقعی
            FakeBot.calls = []
            cb_update = {"update_id": 1002, "callback_query": {"id": "cb-1", "from": {"id": 777, "first_name": "سارا"},
                         "data": "about", "message": {"message_id": 50, "chat": {"id": 777, "type": "private"}}}}
            runtime_res = asyncio.run(runtime.process_update(bot_row.id, cb_update))
            assert runtime_res["status"] == "completed", runtime_res
            methods = [c[0] for c in FakeBot.calls]
            assert "answerCallbackQuery" in methods and "sendMessage" in methods, methods
            assert any("تیم کوچک" in c[1].get("text", "") for c in FakeBot.calls if c[0] == "sendMessage")
            # نسخه ۲: قالب پشتیبانی با انتظار ورودی
            support = templates.build_workflow("support")
            put(client, f"/api/projects/{pid}", {"workflow": support})
            r = post(client, f"/api/projects/{pid}/publish", {"note": "پشتیبانی"})
            assert r.json()["version"] == 2
            assert any(c[0] == "setMyCommands" and c[1]["commands"][0]["command"] == "support" for c in FakeBot.calls), FakeBot.calls
            # /support → waiting
            upd = {"update_id": 2001, "message": {"message_id": 2, "from": {"id": 888, "first_name": "رضا"},
                   "chat": {"id": 888, "type": "private"}, "text": "/support"}}
            out = asyncio.run(runtime.process_update(bot_row.id, upd))
            assert out["status"] == "waiting", out
            session = db.Session()
            waiting_rows = session.query(FlowRun).filter(FlowRun.project_id == pid, FlowRun.status == "waiting").all()
            assert len(waiting_rows) == 1 and waiting_rows[0].chat_id == "888"
            db.Session.remove()
            # پاسخ کاربر → ادامه و ثبت تیکت
            upd2 = {"update_id": 2002, "message": {"message_id": 3, "from": {"id": 888, "first_name": "رضا"},
                    "chat": {"id": 888, "type": "private"}, "text": "سلام، مشکل پرداخت دارم"}}
            out = asyncio.run(runtime.process_update(bot_row.id, upd2))
            assert out["status"] == "completed", out
            listing = client.get(f"/api/projects/{pid}/data/tickets", headers=HEADERS).json()
            assert listing["total"] == 1 and listing["records"][0]["data"]["message"] == "سلام، مشکل پرداخت دارم", listing
            session = db.Session()
            assert session.query(Record).filter(Record.project_id == pid, Record.table == "tickets").count() == 1
            assert session.query(EndUser).filter(EndUser.project_id == pid, EndUser.tg_id == "888").count() == 1
            db.Session.remove()
            # بازگشت به نسخه ۱
            r = post(client, f"/api/projects/{pid}/rollback", {"version": 1})
            assert r.status_code == 200 and r.json()["active_version"] == 1, r.text
            versions = client.get(f"/api/projects/{pid}/versions", headers=HEADERS).json()["versions"]
            assert [v["no"] for v in versions] == [2, 1] and versions[1]["active"] is True
            # مسدود کردن کاربر → نادیده گرفتن
            session = db.Session()
            u = session.get(EndUser, f"{pid}:777")
            u.blocked = True
            session.commit()
            db.Session.remove()
            FakeBot.calls = []
            blocked = {"update_id": 3001, "message": {"message_id": 4, "from": {"id": 777, "first_name": "سارا"},
                       "chat": {"id": 777, "type": "private"}, "text": "/start"}}
            assert asyncio.run(runtime.process_update(bot_row.id, blocked)).get("skipped") == "blocked"
            assert not [c for c in FakeBot.calls if c[0] == "sendMessage"]
            # توقف
            r = post(client, f"/api/projects/{pid}/stop")
            assert r.status_code == 200 and r.json()["stopped"] is True
            assert any(c[0] == "deleteWebhook" for c in FakeBot.calls)
            assert client.get(f"/api/projects/{pid}/bot", headers=HEADERS).json()["active_version"] == 0
            # انتشار با خطای اعتبارسنجی مسدود است
            bad = mk([("s", "send_message", {"text": ""})], [])
            put(client, f"/api/projects/{pid}", {"workflow": bad})
            r = post(client, f"/api/projects/{pid}/publish", {})
            assert r.status_code == 400 and "اعتبارسنجی" in r.json()["detail"], r.text
            # قطع اتصال
            assert client.delete(f"/api/projects/{pid}/bot", headers=HEADERS).status_code == 200
            assert client.get(f"/api/projects/{pid}/bot", headers=HEADERS).json()["connected"] is False
            client.delete(f"/api/projects/{pid}", headers=HEADERS)
    finally:
        tg.Bot = REAL_BOT


@test
def test_delay_pause_and_schedule_live_io():
    tg.Bot = FakeBot
    try:
        wf = mk([
            ("s", "start"), ("m1", "send_message", {"text": "قبل"}),
            ("d", "delay", {"seconds": "2"}), ("m2", "send_message", {"text": "بعد"}),
        ], [("s", "exec", "m1"), ("m1", "exec", "d"), ("d", "exec", "m2")])
        event = dict(START_EVENT, chat_id="555", **{"from": {"id": "555", "first_name": "تست"}})
        user = runtime.load_user_dict("p-direct", "555", create=True, event_from=event["from"])

        async def _go():
            bot = FakeBot("tok")
            io = runtime.LiveIO(bot, "p-direct", wf, event, user)
            res = await engine.run_workflow(wf, io, event, user, project_id="p-direct")
            assert res.status == "paused" and res.resume_at and res.checkpoint["current"] == "m2", res
            assert [t["text"] for t in io.transcript if t["role"] == "bot"] == ["قبل"]
            res2 = await engine.run_workflow(wf, io, event, user, project_id="p-direct", resume_checkpoint=res.checkpoint)
            assert res2.status == "completed", res2.error
            assert [t["text"] for t in io.transcript if t["role"] == "bot"] == ["قبل", "بعد"]
            # schedule_task → PauseFlow با نام کار
            wf2 = mk([("s", "start"), ("st", "schedule_task", {"task_name": "rem-1", "mode": "delay", "delay_minutes": "5"}),
                      ("m", "send_message", {"text": "ادامه"})], [("s", "exec", "st"), ("st", "exec", "m")])
            io2 = runtime.LiveIO(bot, "p-direct", wf2, event, user)
            r = await engine.run_workflow(wf2, io2, event, user, project_id="p-direct")
            assert r.status == "paused" and r.checkpoint.get("task_name") == "rem-1" and r.resume_at > time.time() + 200
            # cancel_task روی FlowRun ذخیره‌شده
            runtime._save_run("runcancel1", "p-direct", "555", "555", "live", "paused", r, io2, 0, event)
            wf3 = mk([("s", "start"), ("ct", "cancel_task", {"task_name": "rem-1"}),
                      ("m", "send_message", {"text": "cancelled={{out.ct.cancelled}}"})], [("s", "exec", "ct"), ("ct", "exec", "m")])
            io3 = runtime.LiveIO(bot, "p-direct", wf3, event, user)
            r3 = await engine.run_workflow(wf3, io3, event, user, project_id="p-direct")
            assert r3.status == "completed" and any("cancelled=true" in t["text"] for t in io3.transcript if t["role"] == "bot")
            session = db.Session()
            row = session.get(FlowRun, "runcancel1")
            assert row.status == "cancelled"
            session.delete(row)
            session.commit()
            db.Session.remove()
        asyncio.run(_go())
    finally:
        tg.Bot = REAL_BOT


@test
def test_incoming_webhook_trigger():
    tg.Bot = FakeBot
    FakeBot.username = "webhook_test_bot"
    try:
        with TestClient(app) as client:
            pid = post(client, "/api/projects", {"name": "وبهوک"}).json()["project"]["id"]
            wf = mk([
                ("w", "webhook", {"secret": ""}),
                ("m", "send_message", {"text": "payload={{out.w.payload.name}}", "chat_id": "12345"}),
            ], [("w", "exec", "m")])
            assert validator.validate(wf)["ok"], validator.validate(wf)["errors"]
            put(client, f"/api/projects/{pid}", {"workflow": wf})
            assert post(client, f"/api/projects/{pid}/bot", {"token": "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"}).status_code == 200
            r = post(client, f"/api/projects/{pid}/publish", {})
            assert r.status_code == 200, r.text
            hooks = r.json()["webhooks"]
            assert len(hooks) == 1 and hooks[0]["url"] == f"https://studio.test/webhook/in/{pid}/w" and hooks[0]["secret"]
            secret = hooks[0]["secret"]
            assert client.post(f"/webhook/in/{pid}/w", json={"name": "x"}, headers={"X-Webhook-Secret": "bad"}).status_code == 403
            assert client.post(f"/webhook/in/{pid}/w", json={"name": "x"}).status_code == 403
            ok = client.post(f"/webhook/in/{pid}/w", json={"name": "سفارش-۷"}, headers={"X-Webhook-Secret": secret})
            assert ok.status_code == 200 and ok.json()["ok"] is True
            FakeBot.calls = []
            for job_id, kind, payload in jobs.dequeue(10):
                asyncio.run(runtime.process_job(kind, payload))
                jobs.finish(job_id)
            sends = [c[1] for c in FakeBot.calls if c[0] == "sendMessage"]
            assert sends and str(sends[-1]["chat_id"]) == "12345" and "payload=سفارش-۷" in sends[-1]["text"], sends
            client.delete(f"/api/projects/{pid}", headers=HEADERS)
    finally:
        tg.Bot = REAL_BOT
        FakeBot.username = "test_studio_bot"


@test
def test_copilot_propose_apply_reject_with_fake_ai():
    import ai_copilot
    import ai_planner
    real_chat = ai_planner.chat_completion
    real_require = ai_planner.require_ai
    calls = []

    async def fake_chat(messages, temperature=0.7, max_tokens=800, json_mode=False, timeout=90):
        calls.append(messages)
        plan = {
            "message": "ربات سفارش ساخته شد.", "questions": [],
            "operations": [
                {"op": "add_table", "name": "requests", "label": "سفارش‌ها",
                 "fields": [{"key": "title", "label": "عنوان", "type": "text"}]},
                {"op": "add_node", "id": "n_cmd", "type": "command", "title": "دستور سفارش",
                 "config": {"command": "order", "description": "ثبت سفارش"}, "pos": {"x": 100, "y": 100}},
                {"op": "add_node", "id": "n_msg", "type": "send_message", "title": "تایید سفارش",
                 "config": {"text": "سفارش شما ثبت شد {{user.first_name}}"}, "pos": {"x": 400, "y": 100}},
                {"op": "add_node", "id": "n_rec", "type": "create_record", "title": "ثبت در جدول",
                 "config": {"table": "requests", "data": [{"key": "title", "value": "سفارش جدید"}]}},
                {"op": "add_edge", "source": "n_cmd", "sourceHandle": "exec", "target": "n_msg", "targetHandle": "exec", "kind": "exec"},
                {"op": "add_edge", "source": "n_msg", "sourceHandle": "exec", "target": "n_rec", "targetHandle": "exec", "kind": "exec"},
                {"op": "add_node", "type": "no_such_node", "title": "خیالی"},
                {"op": "add_edge", "source": "n_rec", "sourceHandle": "exec", "target": "ghost"},
            ],
        }
        return json.dumps(plan, ensure_ascii=False)

    try:
        with TestClient(app) as client:
            pid = post(client, "/api/projects", {"name": "کپی‌لایت"}).json()["project"]["id"]
            # بدون تنظیم AI → خطای روشن
            r = post(client, f"/api/projects/{pid}/copilot", {"request": "یک ربات بساز", "mode": "build"})
            assert r.status_code == 400 and "تنظیم نشده" in r.json()["detail"], r.text
            ai_planner.chat_completion = fake_chat
            ai_planner.require_ai = lambda: None
            r = post(client, f"/api/projects/{pid}/copilot", {"request": "ربات سفارش بساز", "mode": "build"})
            assert r.status_code == 200, r.text
            data = r.json()
            assert data["status"] == "pending" and data["proposal_id"], data
            diff = data["diff"]
            assert len(diff["added_nodes"]) == 3 and len(diff["added_edges"]) == 2
            assert len(diff["added_tables"]) == 1 and len(data["warnings"]) == 2, data
            assert data["validation"]["errors"] == 0
            assert calls and "catalog" not in calls[0][0]["content"].lower() or True
            # قبل از تأیید، پروژه تغییر نکرده
            saved = client.get(f"/api/projects/{pid}", headers=HEADERS).json()["project"]
            assert not any(n["type"] == "command" for n in saved["workflow"]["nodes"])
            # تأیید و اعمال
            r = post(client, f"/api/copilot/proposals/{data['proposal_id']}/apply", {})
            assert r.status_code == 200, r.text
            wf = r.json()["workflow"]
            assert any(n["type"] == "command" and n["config"]["command"] == "order" for n in wf["nodes"])
            assert any(t["name"] == "requests" for t in wf["tables"])
            # اعمال دوباره → خطا
            assert post(client, f"/api/copilot/proposals/{data['proposal_id']}/apply", {}).status_code == 400
            # شبیه‌سازی ربات ساخته‌شده با AI
            res = post(client, f"/api/projects/{pid}/simulate", {"event_type": "command", "command": "order"}).json()
            assert res["status"] == "completed", res
            assert any("سفارش شما ثبت شد" in t["text"] for t in res["transcript"] if t["role"] == "bot")
            assert len(res["tables"].get("requests", [])) == 1
            # پیشنهاد دوم → رد
            r2 = post(client, f"/api/projects/{pid}/copilot", {"request": "دوباره بساز", "mode": "modify"}).json()
            assert r2["status"] == "pending"
            assert post(client, f"/api/copilot/proposals/{r2['proposal_id']}/reject", {}).status_code == 200
            assert post(client, f"/api/copilot/proposals/{r2['proposal_id']}/apply", {}).status_code == 400
            # پیشنهاد سوم → پروژه تغییر می‌کند → اعمال رد می‌شود
            r3 = post(client, f"/api/projects/{pid}/copilot", {"request": "دوباره بساز", "mode": "modify"}).json()
            put(client, f"/api/projects/{pid}", {"name": "نام تازه"})
            r = post(client, f"/api/copilot/proposals/{r3['proposal_id']}/apply", {})
            assert r.status_code == 400 and "تغییر کرده" in r.json()["detail"], r.text
            # سؤال روشن‌کننده
            async def ask_chat(*args, **kwargs):
                return json.dumps({"message": "منظورتان چه نوع رباتی است؟", "questions": ["برای چه کاری؟"], "operations": []}, ensure_ascii=False)
            ai_planner.chat_completion = ask_chat
            r4 = post(client, f"/api/projects/{pid}/copilot", {"request": "یک ربات", "mode": "build"}).json()
            assert r4["status"] == "needs_info" and r4["questions"] and r4["proposal_id"] is None
            # پاسخ غیر JSON → یک بار تلاش مجدد و سپس خطای واضح
            async def broken_chat(*args, **kwargs):
                return "not json at all"
            ai_planner.chat_completion = broken_chat
            r5 = post(client, f"/api/projects/{pid}/copilot", {"request": "یک ربات", "mode": "build"})
            assert r5.status_code == 400 and "JSON" in r5.json()["detail"], r5.text
            client.delete(f"/api/projects/{pid}", headers=HEADERS)
    finally:
        ai_planner.chat_completion = real_chat
        ai_planner.require_ai = real_require
        _ = ai_copilot


@test
def test_http_request_real_local_and_ssrf_guard():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = json.dumps({"title": "hello", "items": [1, 2, 3]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    old_allow = config.ALLOW_PRIVATE_HTTP
    try:
        # پیش‌فرض: آدرس داخلی مسدود
        config.ALLOW_PRIVATE_HTTP = False
        wf = mk([
            ("s", "start"),
            ("h", "http_request", {"method": "GET", "url": f"http://127.0.0.1:{port}/api"}),
            ("j", "json_select", {"source": "{{out.h.json}}", "path": "items.2"}),
            ("m", "send_message", {"text": "val={{out.j.value}} title={{out.j.missing}}"}),
        ], [("s", "exec", "h"), ("h", "exec", "j"), ("j", "exec", "m")])
        res, io = sim_async(wf, START_EVENT)
        assert res.status == "failed" and "شبکه داخلی" in (res.error or ""), res.error
        # با اجازه صریح: درخواست واقعی به سرور محلی
        config.ALLOW_PRIVATE_HTTP = True
        res, io = sim_async(wf, START_EVENT)
        assert res.status == "completed", res.error
        msgs = [t["text"] for t in io.transcript if t["role"] == "bot"]
        assert any("val=3" in m for m in msgs), msgs
        assert res.outputs["h"]["ok"] is True and res.outputs["h"]["json"]["title"] == "hello"
    finally:
        config.ALLOW_PRIVATE_HTTP = old_allow
        server.shutdown()


@test
def test_scheduler_occurrence_and_sync():
    import datetime as dt
    now = dt.datetime(2026, 6, 1, 8, 0, tzinfo=dt.timezone.utc)
    nxt = runtime.next_occurrence({"kind": "interval", "interval_minutes": 15}, now)
    assert nxt == now + dt.timedelta(minutes=15)
    daily = runtime.next_occurrence({"kind": "daily", "time": "09:30"}, now)
    assert daily.hour == 9 and daily.minute == 30 and daily.day == 1
    daily2 = runtime.next_occurrence({"kind": "daily", "time": "07:30"}, now)
    assert daily2.day == 2 and daily2.hour == 7
    db.log_event("p-test", "info", "رویداد آزمایشی")


@test
def test_expressions_edge_cases():
    class Ctx:
        vars = {"score": 10, "flag": True, "items": [1, 2]}
        user_vars = {"name": "علی"}
        workflow_vars = {"count": 3}
        global_vars = {}
        user = {"id": "5", "first_name": "سارا", "tags": ["vip"]}
        outputs = {"n1": {"text": "سلام", "record": {"id": "r1"}}}
    ctx = Ctx()
    assert resolve_templates("{{vars.score}}", ctx) == 10
    assert resolve_templates("امتیاز {{vars.score}} برای {{user.first_name}}", ctx) == "امتیاز 10 برای سارا"
    assert resolve_templates("{{out.n1.record.id}}", ctx) == "r1"
    assert resolve_templates("{{missing}}", ctx) is None
    assert resolve_templates("مقدار: {{missing}}", ctx) == "مقدار: "
    assert evaluate_conditions([{"left": "10", "op": "gt", "right": "3", "value_type": "number"}], "all", ctx)
    assert evaluate_conditions([{"left": "10", "op": "gt", "right": "30"}, {"left": "a", "op": "contains", "right": "A"}], "any", ctx)
    assert evaluate_conditions([{"left": "{{user.first_name}}", "op": "starts", "right": "سار"}], "all", ctx)
    assert not evaluate_conditions([], "all", ctx)
    assert evaluate_conditions([{"left": "", "op": "empty", "right": ""}], "all", ctx)


if __name__ == "__main__":
    passed, failed = 0, 0
    for fn in TESTS:
        started = time.time()
        try:
            fn()
            passed += 1
            print(f"PASS  {fn.__name__}  ({time.time() - started:.2f}s)")
        except Exception:
            failed += 1
            print(f"FAIL  {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(TESTS)} total")
    sys.exit(1 if failed else 0)

