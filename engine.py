"""موتور اجرای Workflow: مشترک بین شبیه‌ساز و Runtime ربات‌های منتشرشده."""
import asyncio
import copy
import logging
import time
from dataclasses import dataclass, field

import config
from expr import evaluate_conditions, is_truthy, resolve_templates, stringify, to_number

log = logging.getLogger("studio.engine")

MAX_WAIT_PROMPT = 200


class PauseFlow(Exception):
    """توقف اجرا تا زمان مشخص (مکث یا زمان‌بندی)."""

    def __init__(self, resume_at, task_name=None):
        super().__init__("pause")
        self.resume_at = float(resume_at)
        self.task_name = task_name or ""


class StopFlow(Exception):
    """پایان دستی گردش‌کار."""

    def __init__(self, status="completed", message=""):
        super().__init__("stop")
        self.status = status
        self.message = message


class JumpTo(Exception):
    """پرش به زیرگردش‌کار."""

    def __init__(self, target, args=None):
        super().__init__("jump")
        self.target = target
        self.jump_args = args or {}


class ReturnFrom(Exception):
    """بازگشت از زیرگردش‌کار."""

    def __init__(self, value=None):
        super().__init__("return")
        self.value = value


@dataclass
class RunResult:
    status: str = "completed"  # completed | failed | waiting | paused
    outputs: dict = field(default_factory=dict)
    vars: dict = field(default_factory=dict)
    transcript: list = field(default_factory=list)
    error: str | None = None
    steps: int = 0
    visited: list = field(default_factory=list)
    wait: dict | None = None
    resume_at: float | None = None
    checkpoint: dict | None = None
    message: str | None = None
    diag: list = field(default_factory=list)

    def to_dict(self):
        return {
            "status": self.status, "outputs": self.outputs, "vars": self.vars,
            "transcript": self.transcript, "error": self.error, "steps": self.steps,
            "visited": self.visited, "wait": self.wait, "resume_at": self.resume_at,
            "checkpoint": self.checkpoint, "message": self.message, "diag": self.diag,
        }


class FlowContext:
    """وضعیت یک اجرا + دسترسی به IO و متغیرها."""

    def __init__(self, workflow, io, event=None, user=None, project_id=None, run_id=None,
                 state=None, version_no=0):
        self.workflow = workflow or {"nodes": [], "edges": [], "subflows": []}
        self.nodes = {n["id"]: n for n in self.workflow.get("nodes", [])}
        self.edges = self.workflow.get("edges", [])
        self.io = io
        self.event = event or {}
        self.user = user or {"id": "0", "first_name": "کاربر", "username": "", "tags": [], "status": "active"}
        self.project_id = project_id
        self.run_id = run_id or ""
        self.version_no = version_no
        state = state or {}
        self.vars = dict(state.get("vars") or {})
        self.outputs = copy.deepcopy(state.get("outputs") or {})
        self.local = copy.deepcopy(state.get("local") or {})
        self.call_stack = list(state.get("call_stack") or [])
        self.loops = copy.deepcopy(state.get("loops") or {})
        self.steps = int(state.get("steps") or 0)
        self.visited = list(state.get("visited") or [])
        self.stats = dict(state.get("stats") or {"messages": 0, "errors": 0})
        self.user_vars = {}
        self.workflow_vars = {}
        self.global_vars = {}
        self.resume_input = None
        self.resumed = False
        self.wait_spec = None
        self.node_id = None
        self.node = None
        self.start_time = time.time()

    # --- helperهای تنظیمات ---
    def chat_id(self, cfg, key="chat_id"):
        value = cfg.get(key)
        if value not in (None, ""):
            return stringify(value)
        return stringify(self.event.get("chat_id", ""))

    def target_user_id(self, cfg, key="user_id"):
        value = cfg.get(key)
        if value not in (None, ""):
            return stringify(value).strip()
        return stringify((self.event.get("from") or {}).get("id", self.user.get("id", "")))

    def message_id(self, cfg, key="message_id"):
        value = cfg.get(key)
        if value in (None, "") and self.resume_input:
            value = self.resume_input.get("message_id")
            if value in (None, ""):
                value = self.event.get("message_id")
        return value

    def output_of(self, node_id, key, default=None):
        return (self.outputs.get(node_id) or {}).get(key, default)

    def set_var(self, scope, name, value):
        name = str(name).strip()
        if scope == "execution":
            self.vars[name] = value
        elif scope == "user":
            self.user_vars[name] = value
        elif scope == "workflow":
            self.workflow_vars[name] = value
        elif scope == "global":
            self.global_vars[name] = value
        else:
            raise ValueError(f"حوزه متغیر نامعتبر است: {scope}")
        return value

    def get_var(self, scope, name, default=None):
        name = str(name).strip()
        table = {"execution": self.vars, "user": self.user_vars,
                 "workflow": self.workflow_vars, "global": self.global_vars}.get(scope)
        if table is None:
            raise ValueError(f"حوزه متغیر نامعتبر است: {scope}")
        return table.get(name, default)

    def checkpoint(self, current=None, wait=None, resume_at=None):
        return {
            "current": current,
            "vars": self.vars, "outputs": self.outputs, "local": self.local,
            "call_stack": self.call_stack, "loops": self.loops,
            "steps": self.steps, "visited": self.visited, "stats": self.stats,
            "user": self.user, "event": self.event,
            "wait": wait, "resume_at": resume_at,
            "project_id": self.project_id, "run_id": self.run_id, "version_no": self.version_no,
        }


class Engine:
    """اجرای گراف Workflow با پشتیبانی از شرط، حلقه، زیرگردش‌کار، خطا و انتظار."""

    def __init__(self):
        self.edges = []

    async def execute(self, workflow, ctx, trigger_node_id=None, resume_checkpoint=None, input_data=None):
        ctx.workflow = workflow or {"nodes": [], "edges": [], "subflows": []}
        ctx.nodes = {n["id"]: n for n in ctx.workflow.get("nodes", [])}
        ctx.edges = ctx.workflow.get("edges", [])
        self.edges = ctx.edges
        if ctx.io is not None and hasattr(ctx.io, "load_vars"):
            scopes = await ctx.io.load_vars()
            ctx.user_vars = dict(scopes.get("user_vars") or {})
            ctx.workflow_vars = dict(scopes.get("workflow_vars") or {})
            ctx.global_vars = dict(scopes.get("global_vars") or {})

        if resume_checkpoint:
            ctx.resume_input = input_data
            ctx.resumed = input_data is not None
            current = resume_checkpoint.get("current")
            if current and current not in ctx.nodes:
                return RunResult(status="failed", error="بلوک ادامه اجرا در این نسخه پیدا نشد.",
                                 checkpoint=ctx.checkpoint(None), outputs=ctx.outputs, vars=ctx.vars)
        else:
            current = trigger_node_id or self.select_entry(ctx.workflow, ctx.event)
            if not current:
                return RunResult(status="failed", error="هیچ بلوک شروع‌کننده‌ای با این رویداد تطبیق نداشت.",
                                 outputs=ctx.outputs, vars=ctx.vars, checkpoint=ctx.checkpoint(None))
            # مقدارهای خروجی Trigger
            trigger_outputs = self.trigger_outputs(ctx.nodes[current], ctx.event)
            if trigger_outputs:
                ctx.outputs[current] = {**ctx.outputs.get(current, {}), **trigger_outputs}

        return await self._loop(ctx, current)

    # ---------- انتخاب Trigger ----------
    def select_entry(self, workflow, event, trigger_node_id=None):
        nodes = workflow.get("nodes", [])
        if trigger_node_id:
            return trigger_node_id if any(n["id"] == trigger_node_id for n in nodes) else None
        etype = event.get("type", "message")
        by_type = {}
        for n in nodes:
            by_type.setdefault(n.get("type"), []).append(n)
        text = stringify(event.get("text", ""))
        command = stringify(event.get("command", "")).lower().lstrip("/")
        if " command" in f" {command}" and not command and etype == "command":
            command = ""
        if etype == "start":
            return self._first(by_type, "start")
        if etype == "command":
            command = stringify(event.get("command", text.split()[0] if text.split() else "")).lower().lstrip("/")
            for n in by_type.get("command", []):
                cfg_cmd = stringify((n.get("config") or {}).get("command", "")).lower().lstrip("/")
                if cfg_cmd == command:
                    return n["id"]
            return self._first(by_type, "start") or self._first(by_type, "message_received")
        if etype == "message":
            for n in by_type.get("message_received", []):
                needle = stringify((n.get("config") or {}).get("contains", "")).strip().lower()
                if not needle or needle in text.lower():
                    return n["id"]
            return self._first(by_type, "start") or self._first(by_type, "message_received")
        if etype == "callback":
            data = stringify(event.get("callback_data", ""))
            for n in by_type.get("callback_query", []):
                needle = stringify((n.get("config") or {}).get("data", "")).strip()
                if not needle or data.startswith(needle) or data == needle:
                    return n["id"]
            return None
        if etype == "member_joined":
            return self._first(by_type, "member_joined")
        if etype == "member_left":
            return self._first(by_type, "member_left")
        if etype == "scheduled":
            return trigger_node_id or self._first(by_type, "scheduled")
        if etype == "webhook":
            return trigger_node_id or self._first(by_type, "webhook")
        return None

    @staticmethod
    def _first(by_type, typ):
        items = by_type.get(typ) or []
        return items[0]["id"] if items else None

    def trigger_outputs(self, node, event):
        typ = node.get("type")
        cfg = node.get("config") or {}
        src = event.get("from") or {}
        if typ == "command":
            text = stringify(event.get("text", ""))
            parts = text.split(maxsplit=1)
            return {"args": parts[1].strip() if len(parts) > 1 else "", "text": text}
        if typ == "message_received":
            return {
                "text": stringify(event.get("text", "")),
                "message_id": event.get("message_id"),
                "file_id": event.get("file_id", ""),
            }
        if typ == "callback_query":
            return {"data": stringify(event.get("callback_data", "")),
                    "message_id": event.get("message_id")}
        if typ == "member_joined":
            return {"user_id": stringify(event.get("new_user_id", "")),
                    "first_name": event.get("new_first_name", ""),
                    "username": event.get("new_username", ""),
                    "chat_id": stringify(event.get("chat_id", ""))}
        if typ == "member_left":
            return {"user_id": stringify(event.get("left_user_id", "")),
                    "first_name": event.get("left_first_name", ""),
                    "chat_id": stringify(event.get("chat_id", ""))}
        if typ == "scheduled":
            run_time = event.get("run_time") or time.time()
            return {"run_time": run_time}
        if typ == "webhook":
            return {"payload": event.get("payload", {}), "body": event.get("body", "")}
        if typ == "start":
            return {"first_name": src.get("first_name", "")}
        return {}

    # ---------- کمکی‌های گراف ----------
    def next_exec(self, node_id, handle="exec"):
        for e in self.edges:
            if e.get("kind") == "data":
                continue
            if e.get("source") == node_id and (e.get("sourceHandle") or "exec") == handle:
                return e.get("target")
        return None

    def incoming_data(self, node_id):
        return [e for e in self.edges if e.get("kind") == "data" and e.get("target") == node_id]

    def prepare_config(self, node, ctx):
        cfg = copy.deepcopy(node.get("config") or {})
        for edge in self.incoming_data(node["id"]):
            src_out = ctx.outputs.get(edge.get("source")) or {}
            key = edge.get("targetHandle") or "input"
            if edge.get("sourceHandle") in src_out:
                cfg[key] = src_out[edge.get("sourceHandle")]
            else:
                cfg[key] = None
        return resolve_templates(cfg, ctx)

    async def _call_node(self, node, ctx, cfg):
        from node_executors import execute_node  # import تنبل برای جلوگیری از چرخه
        policy = node.get("policy") or {}
        retries = max(0, min(int(to_number(policy.get("retries", 0))), 3))
        timeout_ms = to_number(policy.get("timeout_ms", 0))
        attempt = 0
        while True:
            try:
                coro = execute_node(node, ctx, cfg)
                if timeout_ms and timeout_ms > 0:
                    return await asyncio.wait_for(coro, timeout=timeout_ms / 1000.0)
                return await coro
            except (PauseFlow, StopFlow, JumpTo, ReturnFrom):
                raise
            except Exception:
                attempt += 1
                if attempt > retries:
                    raise
                await asyncio.sleep(min(0.2 * attempt, 1.0))

    # ---------- حلقه اصلی ----------
    async def _loop(self, ctx, current):
        while current:
            node = ctx.nodes.get(current)
            if not node:
                return RunResult(status="failed", error="بلوک هدف پیدا نشد.", outputs=ctx.outputs,
                                 vars=ctx.vars, steps=ctx.steps, visited=ctx.visited,
                                 transcript=getattr(ctx.io, "transcript", []),
                                 checkpoint=ctx.checkpoint(None))
            ctx.node_id = current
            ctx.node = node
            ctx.wait_spec = None
            ctx.steps += 1
            if ctx.steps > config.MAX_STEPS:
                return RunResult(status="failed", outputs=ctx.outputs, vars=ctx.vars, steps=ctx.steps,
                                 visited=ctx.visited, transcript=getattr(ctx.io, "transcript", []),
                                 error="سقف گام‌های اجرا رد شد؛ احتمال حلقه بی‌پایان وجود دارد.",
                                 checkpoint=ctx.checkpoint(None))
            if not ctx.visited or ctx.visited[-1] != current:
                ctx.visited.append(current)
            cfg = self.prepare_config(node, ctx)
            try:
                outputs = await self._call_node(node, ctx, cfg)
            except PauseFlow as p:
                nxt = self.next_exec(current, "exec")
                cp = ctx.checkpoint(nxt, None, p.resume_at)
                cp["task_name"] = p.task_name
                return RunResult(status="paused", outputs=ctx.outputs, vars=ctx.vars, steps=ctx.steps,
                                 visited=ctx.visited, transcript=getattr(ctx.io, "transcript", []),
                                 resume_at=p.resume_at, checkpoint=cp)
            except StopFlow as s:
                return RunResult(status="completed", outputs=ctx.outputs, vars=ctx.vars,
                                 steps=ctx.steps, visited=ctx.visited, message=s.message,
                                 transcript=getattr(ctx.io, "transcript", []),
                                 checkpoint=ctx.checkpoint(None))
            except JumpTo as j:
                nxt = self.next_exec(current, "exec")
                ctx.call_stack.append({"return_to": nxt, "node": current,
                                       "prev_args": ctx.vars.get("args")})
                ctx.vars["args"] = j.jump_args
                outputs = {"_branch": "jump"}
                current = j.target
                continue
            except ReturnFrom as r:
                if not ctx.call_stack:
                    return RunResult(status="completed", outputs=ctx.outputs, vars=ctx.vars,
                                     steps=ctx.steps, visited=ctx.visited,
                                     transcript=getattr(ctx.io, "transcript", []),
                                     checkpoint=ctx.checkpoint(None))
                frame = ctx.call_stack.pop()
                caller = frame.get("node")
                merged = dict(ctx.outputs.get(caller) or {})
                merged["result"] = r.value
                ctx.outputs[caller] = merged
                ctx.vars["args"] = frame.get("prev_args")
                current = frame.get("return_to")
                continue
            except asyncio.TimeoutError:
                err = self._make_error(node, "مهلت اجرای این بلوک تمام شد (Timeout).")
                nxt = await self._handle_error(ctx, node, err)
                if nxt:
                    current = nxt
                    continue
                return self._failed(ctx, err)
            except Exception as exc:  # خطای اجرایی بلوک
                ctx.resumed = False
                ctx.resume_input = None
                msg = str(exc) or exc.__class__.__name__
                log.warning("node %s (%s) error: %s", current, node.get("type"), msg)
                err = self._make_error(node, msg)
                nxt = await self._handle_error(ctx, node, err)
                if nxt:
                    current = nxt
                    continue
                return self._failed(ctx, err)

            # ورودی Resume فقط در همان بلوکی که صدا زده شد در دسترس است
            ctx.resumed = False
            ctx.resume_input = None
            if isinstance(outputs, dict) and outputs:
                merged = dict(ctx.outputs.get(current) or {})
                merged.update(outputs)
                ctx.outputs[current] = merged
                if node.get("type") == "send_message" or node.get("type") in (
                        "send_photo", "send_video", "send_document", "send_audio", "send_location",
                        "send_contact", "send_media", "send_invoice", "inline_keyboard", "reply_keyboard"):
                    ctx.stats["messages"] = int(ctx.stats.get("messages", 0)) + 1
            elif outputs is None:
                outputs = {}

            # انتظار ورودی/کالبک: همان بلوک بعد از پاسخ کاربر ادامه می‌یابد
            if ctx.wait_spec:
                cp = ctx.checkpoint(current, ctx.wait_spec, None)
                return RunResult(status="waiting", outputs=ctx.outputs, vars=ctx.vars,
                                 steps=ctx.steps, visited=ctx.visited, wait=ctx.wait_spec,
                                 transcript=getattr(ctx.io, "transcript", []), checkpoint=cp)

            branch = outputs.get("_branch", "exec") if isinstance(outputs, dict) else "exec"
            if branch in ("exec", None, ""):
                nxt = self.next_exec(current, "exec")
            else:
                nxt = self.next_exec(current, branch)
                if nxt is None and branch not in ("jump",):
                    # مسیر شرطی بدون اتصال: پایان نرم
                    nxt = None
            if nxt is None and branch in ("body",):
                nxt = None
            current = nxt

        return RunResult(status="completed", outputs=ctx.outputs, vars=ctx.vars, steps=ctx.steps,
                         visited=ctx.visited, transcript=getattr(ctx.io, "transcript", []),
                         checkpoint=ctx.checkpoint(None))

    def _make_error(self, node, message):
        return {"message": message, "node_id": node.get("id"), "node_type": node.get("type"),
                "node_title": node.get("title") or node.get("type")}

    async def _handle_error(self, ctx, node, err):
        ctx.stats["errors"] = int(ctx.stats.get("errors", 0)) + 1
        ctx.outputs.setdefault(node["id"], {})["error"] = err
        local = self.next_exec(node["id"], "error")
        if local:
            ctx.vars["error"] = err
            return local
        handler = None
        for n in ctx.workflow.get("nodes", []):
            if n.get("type") == "error_handler" and n["id"] != node["id"]:
                handler = n["id"]
                break
        if handler:
            ctx.vars["error"] = err
            ctx.outputs.setdefault(handler, {})["error"] = err
            return handler
        return None

    def _failed(self, ctx, err):
        return RunResult(status="failed", outputs=ctx.outputs, vars=ctx.vars, steps=ctx.steps,
                         visited=ctx.visited, error=err.get("message"),
                         transcript=getattr(ctx.io, "transcript", []),
                         checkpoint=ctx.checkpoint(None), diag=[err])


async def run_workflow(workflow, io, event, user, project_id=None, run_id=None, state=None,
                       trigger_node_id=None, resume_checkpoint=None, input_data=None, version_no=0):
    ctx = FlowContext(workflow, io, event=event, user=user, project_id=project_id, run_id=run_id,
                      state=state, version_no=version_no)
    engine = Engine()
    if resume_checkpoint:
        # بازیابی متغیرها و خروجی‌ها از Checkpoint
        ctx.vars = dict(resume_checkpoint.get("vars") or {})
        ctx.outputs = copy.deepcopy(resume_checkpoint.get("outputs") or {})
        ctx.local = copy.deepcopy(resume_checkpoint.get("local") or {})
        ctx.call_stack = list(resume_checkpoint.get("call_stack") or [])
        ctx.loops = copy.deepcopy(resume_checkpoint.get("loops") or {})
        ctx.steps = int(resume_checkpoint.get("steps") or 0)
        ctx.visited = list(resume_checkpoint.get("visited") or [])
        ctx.stats = dict(resume_checkpoint.get("stats") or {"messages": 0, "errors": 0})
        if resume_checkpoint.get("user"):
            ctx.user = resume_checkpoint["user"]
        if resume_checkpoint.get("event"):
            ctx.event = resume_checkpoint["event"]
        if ctx.event and user:
            ctx.event.setdefault("_checkpoint", True)
    result = await engine.execute(
        workflow, ctx, trigger_node_id=trigger_node_id,
        resume_checkpoint=resume_checkpoint if resume_checkpoint else None,
        input_data=input_data)
    if result.checkpoint and ctx.wait_spec is None:
        result.checkpoint["wait"] = None
    return result
