"""اعتبارسنجی Workflow بر اساس Node Registry. پیام‌ها قابل فهم برای کاربر هستند."""
import re
from collections import deque

import config
from node_registry import NODES, get_spec

VALID_KINDS = ("exec", "conditional", "data")
HTTP_URL_RE = re.compile(r"^https?://", re.I)
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


def _issue(level, message, node_id=None, field=None, code="", edge_id=None):
    item = {"level": level, "message": message, "node_id": node_id, "field": field, "code": code}
    if edge_id:
        item["edge_id"] = edge_id
    return item


def _empty(value):
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def _visible(field, cfg):
    cond = field.show_if
    if not cond:
        return True
    for key, expected in cond.items():
        actual = cfg.get(key)
        if isinstance(expected, list):
            if actual not in expected:
                return False
        elif str(actual) != str(expected):
            return False
    return True


def _validate_node(node, tables, subflows, errors, warnings):
    nid = node.get("id")
    typ = node.get("type")
    spec = get_spec(typ)
    title = node.get("title") or (spec.title if spec else typ)
    if spec is None:
        errors.append(_issue("error", f"نوع بلوک «{typ}» در کتابخانه وجود ندارد.", nid, code="unknown_type"))
        return
    cfg = node.get("config") or {}
    for field in spec.fields:
        if not _visible(field, cfg):
            continue
        value = cfg.get(field.key, field.default)
        if field.required and _empty(value):
            errors.append(_issue("error", f"«{title}»: فیلد «{field.label}» الزامی است.", nid, field.key, "required"))
            continue
        if _empty(value):
            continue
        if field.type == "number":
            try:
                number = float(value)
            except (TypeError, ValueError):
                errors.append(_issue("error", f"«{title}»: «{field.label}» باید عدد باشد.", nid, field.key, "number"))
                continue
            if field.min is not None and number < field.min:
                errors.append(_issue("error", f"«{title}»: «{field.label}» نباید کمتر از {field.min} باشد.", nid, field.key, "min"))
            if field.max is not None and number > field.max:
                errors.append(_issue("error", f"«{title}»: «{field.label}» نباید بیشتر از {field.max} باشد.", nid, field.key, "max"))
        if field.type == "table":
            names = {t.get("name") for t in tables}
            if str(value) not in names:
                errors.append(_issue("error", f"«{title}»: جدول «{value}» تعریف نشده است. در تب داده‌ها آن را بسازید.",
                                     nid, field.key, "table"))
        if field.type == "subflow":
            ids = {s.get("id") for s in subflows}
            if str(value) not in ids:
                errors.append(_issue("error", f"«{title}»: زیرگردش‌کار انتخاب نشده یا حذف شده است.",
                                     nid, field.key, "subflow"))
        if field.type == "buttons":
            _validate_buttons(value, title, nid, field.key, errors)
        if field.type == "keyboard":
            if not isinstance(value, list) or not any(isinstance(r, list) and r for r in value):
                errors.append(_issue("error", f"«{title}»: حداقل یک دکمه وارد کنید.", nid, field.key, "keyboard"))
        if field.type == "conditions":
            if not isinstance(value, list):
                errors.append(_issue("error", f"«{title}»: فهرست شرط‌ها نامعتبر است.", nid, field.key, "conditions"))
            else:
                for i, cond in enumerate(value):
                    if not isinstance(cond, dict):
                        continue
                    if _empty(cond.get("left")) and str(cond.get("op")) not in ("empty",):
                        errors.append(_issue("error", f"«{title}»: شرط {i + 1} مقدار اول ندارد.", nid, field.key, "condition_left"))
                    op = str(cond.get("op", "eq"))
                    if op not in ("eq", "neq", "gt", "gte", "lt", "lte", "contains", "not_contains",
                                  "starts", "ends", "empty", "not_empty"):
                        errors.append(_issue("error", f"«{title}»: عملگر شرط {i + 1} نامعتبر است.", nid, field.key, "condition_op"))
        if field.type == "options":
            if not isinstance(value, list) or not any(isinstance(o, dict) and str(o.get("label", "")).strip() for o in value):
                errors.append(_issue("error", f"«{title}»: حداقل یک گزینه وارد کنید.", nid, field.key, "options"))
        if field.type == "form_fields":
            if not isinstance(value, list) or not value:
                errors.append(_issue("error", f"«{title}»: فرم باید حداقل یک فیلد داشته باشد.", nid, field.key, "form"))
            else:
                keys = []
                for i, f in enumerate(value):
                    if not isinstance(f, dict) or _empty(f.get("label")) or _empty(f.get("key")):
                        errors.append(_issue("error", f"«{title}»: فیلد {i + 1} فرم باید کلید و عنوان داشته باشد.", nid, field.key, "form_field"))
                        continue
                    if f.get("key") in keys:
                        errors.append(_issue("error", f"«{title}»: کلید «{f.get('key')}» در فرم تکراری است.", nid, field.key, "form_dup"))
                    keys.append(f.get("key"))
        if field.key in ("regex",) and value:
            try:
                re.compile(str(value))
            except re.error:
                errors.append(_issue("error", f"«{title}»: الگوی Regex نامعتبر است.", nid, field.key, "regex"))
        if field.key == "url" and value and not ("{{" in str(value) or HTTP_URL_RE.match(str(value))):
            errors.append(_issue("error", f"«{title}»: آدرس URL باید با http:// یا https:// شروع شود.", nid, field.key, "url"))

    if typ == "command":
        cmd = str(cfg.get("command", "")).strip().lstrip("/")
        if cmd and not re.fullmatch(r"[A-Za-z0-9_]{1,32}", cmd):
            errors.append(_issue("error", "«دستور» فقط می‌تواند حروف انگلیسی، عدد و _ باشد (حداکثر ۳۲ نویسه).",
                                 nid, "command", "command"))
    if typ == "scheduled" and cfg.get("kind") == "daily":
        if not TIME_RE.match(str(cfg.get("time", "")).strip()):
            errors.append(_issue("error", "ساعت زمان‌بندی باید به قالب HH:MM باشد.", nid, "time", "time"))
    if typ == "error_notify" and not cfg.get("text"):
        warnings.append(_issue("warn", "«اعلان خطا» را در مسیر خطا یا Error Route قرار دهید تا پیام واقعی بفرستد.",
                               nid, code="error_route_usage"))


def _validate_buttons(value, title, nid, field_key, errors):
    if not isinstance(value, list):
        errors.append(_issue("error", f"«{title}»: ساختار دکمه‌ها نامعتبر است.", nid, field_key, "buttons"))
        return
    found = False
    for row in value:
        buttons = row if isinstance(row, list) else [row]
        for btn in buttons:
            if not isinstance(btn, dict):
                continue
            if _empty(btn.get("text")):
                errors.append(_issue("error", f"«{title}»: متن یکی از دکمه‌ها خالی است.", nid, field_key, "button_text"))
                continue
            found = True
            action = str(btn.get("action", "callback") or "callback")
            val = str(btn.get("value", "") or "")
            if action == "url":
                if not HTTP_URL_RE.match(val):
                    errors.append(_issue("error", f"«{title}»: لینک دکمه «{btn.get('text')}» باید با http:// یا https:// شروع شود.",
                                         nid, field_key, "button_url"))
            elif not val.strip():
                errors.append(_issue("error", f"«{title}»: مقدار کال‌بک دکمه «{btn.get('text')}» خالی است.", nid, field_key, "button_value"))
    if not found:
        errors.append(_issue("error", f"«{title}»: حداقل یک دکمه وارد کنید.", nid, field_key, "buttons_empty"))


def _find_cycle(nodes, edges):
    graph = {}
    for e in edges:
        if e.get("kind") == "data":
            continue
        src, tgt = e.get("source"), e.get("target")
        if not src or not tgt:
            continue
        s_node = nodes.get(src)
        if s_node and s_node.get("type") == "loop" and (e.get("sourceHandle") == "body"):
            continue
        graph.setdefault(src, []).append(tgt)
    state = {}

    def dfs(u):
        state[u] = 1
        for v in graph.get(u, []):
            if state.get(v) == 1:
                return True
            if state.get(v) is None and dfs(v):
                return True
        state[u] = 2
        return False

    return any(state.get(n) is None and dfs(n) for n in list(graph.keys()))


def validate(workflow, project_tables=None):
    workflow = workflow or {}
    errors, warnings = [], []
    raw_nodes = workflow.get("nodes") or []
    raw_edges = workflow.get("edges") or []
    tables = workflow.get("tables") or project_tables or []
    subflows = workflow.get("subflows") or []

    if len(raw_nodes) > config.MAX_NODES:
        errors.append(_issue("error", f"تعداد بلوک‌ها از سقف {config.MAX_NODES} بیشتر است.", code="max_nodes"))
    nodes, seen_ids = {}, set()
    for node in raw_nodes:
        if not isinstance(node, dict):
            errors.append(_issue("error", "ساختار یکی از بلوک‌ها نامعتبر است.", code="bad_node"))
            continue
        nid = node.get("id")
        if not nid:
            errors.append(_issue("error", "بلوکی بدون شناسه پیدا شد.", code="no_id"))
            continue
        if nid in seen_ids:
            errors.append(_issue("error", f"شناسه بلوک «{nid}» تکراری است.", nid, code="dup_id"))
            continue
        seen_ids.add(nid)
        nodes[nid] = node
        _validate_node(node, tables, subflows, errors, warnings)

    entries = [n for n in nodes.values() if (get_spec(n.get("type")) or None) and get_spec(n.get("type")).entry]
    if not entries:
        errors.append(_issue("error", "حداقل یک بلوک شروع‌کننده (مثل «شروع ربات» یا «دستور») لازم است.", code="no_trigger"))

    # --- اتصال‌ها ---
    seen_edge_ids, exec_map, data_pairs = set(), {}, set()
    valid_exec_targets = set(nodes.keys())
    for edge in raw_edges:
        if not isinstance(edge, dict):
            errors.append(_issue("error", "ساختار یکی از اتصال‌ها نامعتبر است.", code="bad_edge"))
            continue
        eid = edge.get("id") or ""
        if eid and eid in seen_edge_ids:
            errors.append(_issue("error", f"شناسه اتصال «{eid}» تکراری است.", edge_id=eid, code="edge_dup_id"))
            continue
        seen_edge_ids.add(eid)
        src, tgt = edge.get("source"), edge.get("target")
        kind = edge.get("kind") or "exec"
        handle = edge.get("sourceHandle") or "exec"
        if src not in nodes:
            errors.append(_issue("error", "اتصال به بلوک مبدأ ناموجود اشاره می‌کند.", edge_id=eid, code="edge_source"))
            continue
        if tgt not in valid_exec_targets:
            errors.append(_issue("error", "اتصال به بلوک مقصد ناموجود اشاره می‌کند.", edge_id=eid, code="edge_target"))
            continue
        if src == tgt:
            errors.append(_issue("error", "یک بلوک نمی‌تواند به خودش وصل شود (به‌جز الگوی حلقه از طریق بلوک‌های دیگر).",
                                 src, edge_id=eid, code="self_edge"))
            continue
        if kind not in VALID_KINDS:
            errors.append(_issue("error", f"نوع اتصال «{kind}» نامعتبر است.", src, edge_id=eid, code="edge_kind"))
            continue
        src_spec = get_spec(nodes[src].get("type"))
        tgt_spec = get_spec(nodes[tgt].get("type"))
        if not src_spec or not tgt_spec:
            continue
        if kind == "data":
            out_keys = {p.key for p in src_spec.data_outputs()}
            in_keys = {p.key for p in tgt_spec.inputs}
            if handle not in out_keys:
                errors.append(_issue("error", f"خروجی داده «{handle}» در بلوک «{src_spec.title}» وجود ندارد.",
                                     src, edge_id=eid, code="data_source"))
                continue
            th = edge.get("targetHandle") or ""
            if th not in in_keys:
                errors.append(_issue("error", f"بلوک «{tgt_spec.title}» ورودی داده «{th}» ندارد.",
                                     tgt, edge_id=eid, code="data_target"))
                continue
            pair = (src, handle, tgt, th)
            if pair in data_pairs:
                warnings.append(_issue("warn", "این اتصال داده تکراری است.", src, edge_id=eid, code="data_dup"))
            data_pairs.add(pair)
        else:
            branches = {"exec", "error"} | {b.key for b in src_spec.branches()}
            # انتخاب از گزینه‌ها: هر گزینه می‌تواند خروجی اجرای جدا داشته باشد (opt:1، opt:2، ...)
            if nodes[src].get("type") == "selection" and re.fullmatch(r"opt:\d{1,3}", handle):
                branches.add(handle)
            if handle not in branches:
                errors.append(_issue("error", f"خروجی «{handle}» در بلوک «{src_spec.title}» وجود ندارد.",
                                     src, edge_id=eid, code="exec_handle"))
                continue
            key = (src, handle)
            if key in exec_map:
                warnings.append(_issue("warn", f"از خروجی «{handle}» بلوک «{src_spec.title}» بیش از یک اتصال اجرا وصل شده؛ فقط اتصال اول اجرا می‌شود.",
                                       src, edge_id=eid, code="multi_exec"))
            else:
                exec_map[key] = tgt

    # --- دسترسی‌پذیری ---
    reachable = set()
    queue = deque(n["id"] for n in entries)
    queue.extend(s.get("entry_node_id") for s in subflows if s.get("entry_node_id") in nodes)
    for n in nodes.values():
        if n.get("type") == "error_handler":
            queue.append(n["id"])
    while queue:
        cur = queue.popleft()
        if cur in reachable or cur not in nodes:
            continue
        reachable.add(cur)
        for e in raw_edges:
            if isinstance(e, dict) and e.get("kind") != "data" and e.get("source") == cur and e.get("target") in nodes:
                queue.append(e["target"])
    for nid, node in nodes.items():
        if nid not in reachable:
            warnings.append(_issue("warn", f"بلوک «{node.get('title') or node.get('type')}» به هیچ رویداد یا مسیری وصل نیست.",
                                   nid, code="unreachable"))

    # --- هشدارهای منطقی ---
    branch_nodes = {}
    for node in nodes.values():
        spec = get_spec(node.get("type"))
        if not spec:
            continue
        branches = [b.key for b in spec.branches()]
        if branches:
            connected = {h for (s, h) in exec_map if s == node["id"]}
            title = node.get("title") or spec.title
            if not connected:
                warnings.append(_issue("warn", f"«{title}» هیچ مسیر خروجی متصل ندارد.", node["id"], code="no_branch"))
            if node.get("type") == "if_else" and not ({"true", "false"} & connected):
                warnings.append(_issue("warn", "برای «اگر/وگرنه» حداقل یکی از مسیرهای درست یا نادرست را وصل کنید.",
                                       node["id"], code="if_else_branch"))
            if node.get("type") == "loop" and "body" not in connected:
                warnings.append(_issue("warn", "مسیر «بدنه» حلقه وصل نیست؛ حلقه فقط یک بار بررسی می‌شود.",
                                       node["id"], code="loop_body"))
            if node.get("type") == "switch" and not ({"default"} & connected):
                warnings.append(_issue("warn", "مسیر «پیش‌فرض» در Switch وصل نیست.", node["id"], code="switch_default"))
        if node.get("type") == "call_subflow" or node.get("type") == "custom_module":
            subflows_ids = {s.get("id"): s for s in subflows}
            sub = subflows_ids.get((node.get("config") or {}).get("subflow"))
            if sub and (not sub.get("entry_node_id") or sub.get("entry_node_id") not in nodes):
                errors.append(_issue("error", f"گره شروع زیرگردش‌کار «{sub.get('name')}» تعیین نشده است.",
                                     node["id"], "subflow", "subflow_entry"))
    for sub in subflows:
        entry = sub.get("entry_node_id")
        if entry and entry not in nodes:
            errors.append(_issue("error", f"گره شروع زیرگردش‌کار «{sub.get('name')}» حذف شده است.", code="subflow_entry_missing"))

    handlers = [n for n in nodes.values() if n.get("type") == "error_handler"]
    if len(handlers) > 1:
        warnings.append(_issue("warn", "بیش از یک بلوک Error Route وجود دارد؛ فقط اولی استفاده می‌شود.",
                               handlers[1]["id"], code="multi_error_handler"))
    if _find_cycle(nodes, raw_edges):
        warnings.append(_issue("warn", "در مسیرهای اجرا چرخه وجود دارد؛ موتور با سقف گام از حلقه بی‌پایان جلوگیری می‌کند.",
                               code="cycle"))

    # --- جدول‌ها و متغیرها ---
    table_names = []
    for t in tables:
        name = str(t.get("name", "")).strip()
        if not name:
            warnings.append(_issue("warn", "یک جدول بدون نام در تنظیمات داده وجود دارد.", code="table_name"))
            continue
        if name in table_names:
            warnings.append(_issue("warn", f"نام جدول «{name}» تکراری است.", code="table_dup"))
        table_names.append(name)
        if not t.get("fields"):
            warnings.append(_issue("warn", f"جدول «{name}» هیچ فیلدی ندارد.", code="table_fields"))

    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings,
            "summary": {"errors": len(errors), "warnings": len(warnings), "nodes": len(nodes), "edges": len(raw_edges)}}
