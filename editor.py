"""عملیات ساختاری روی Workflow: افزودن/ویرایش/حذف بلوک و اتصال، نرمال‌سازی و Diff."""
import copy
import uuid

import config
from node_registry import NODES, get_spec

LIMITS = {"title": 120}


def uid(prefix="e", n=8):
    return prefix + uuid.uuid4().hex[:n]


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clean_config(spec, cfg):
    cfg = cfg if isinstance(cfg, dict) else {}
    defaults = spec.defaults()
    result = {}
    for field in spec.fields:
        if field.key in cfg:
            value = cfg[field.key]
        else:
            value = copy.deepcopy(defaults.get(field.key))
        if field.type in ("keyvalue", "conditions", "buttons", "options", "form_fields", "keyboard") and value is None:
            value = []
        result[field.key] = value
    return result


def _clean_table(table):
    if not isinstance(table, dict):
        return None
    name = str(table.get("name", "")).strip().lower()
    name = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in name)[:48]
    if not name:
        return None
    if name[0].isdigit():
        name = "t_" + name
    fields = []
    seen = set()
    for f in table.get("fields") or []:
        if not isinstance(f, dict):
            continue
        key = str(f.get("key", "")).strip()
        key = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in key)[:48]
        if not key or key in seen or key[0].isdigit():
            continue
        ftype = f.get("type") if f.get("type") in ("text", "number", "boolean", "date") else "text"
        seen.add(key)
        fields.append({"key": key, "label": str(f.get("label") or key)[:80], "type": ftype})
    return {"name": name, "label": str(table.get("label") or name)[:80], "fields": fields}


def normalize_workflow(wf, fill_defaults=True):
    wf = copy.deepcopy(wf) if isinstance(wf, dict) else {}
    nodes_out = []
    seen = set()
    for node in wf.get("nodes") or []:
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or uid("n", 8))
        if nid in seen:
            nid = uid("n", 8)
        seen.add(nid)
        typ = str(node.get("type") or "")
        spec = get_spec(typ)
        pos = node.get("pos") if isinstance(node.get("pos"), dict) else {}
        clean = {
            "id": nid, "type": typ,
            "title": str(node.get("title") or (spec.title if spec else typ))[:LIMITS["title"]],
            "pos": {"x": _num(pos.get("x"), 80.0), "y": _num(pos.get("y"), 80.0)},
            "config": _clean_config(spec, node.get("config")) if (spec and fill_defaults) else dict(node.get("config") or {}),
        }
        if isinstance(node.get("policy"), dict):
            clean["policy"] = {"retries": int(min(max(_num(node["policy"].get("retries"), 0), 0), 3)),
                               "timeout_ms": int(min(max(_num(node["policy"].get("timeout_ms"), 0), 0), 120000))}
        if node.get("group"):
            clean["group"] = str(node.get("group"))[:60]
        if node.get("note"):
            clean["note"] = str(node.get("note"))[:300]
        nodes_out.append(clean)

    edges_out = []
    seen_e = set()
    for edge in wf.get("edges") or []:
        if not isinstance(edge, dict):
            continue
        eid = str(edge.get("id") or uid("e", 8))
        if eid in seen_e:
            eid = uid("e", 8)
        seen_e.add(eid)
        handle = str(edge.get("sourceHandle") or "exec")
        kind = edge.get("kind") if edge.get("kind") in ("exec", "conditional", "data") else None
        if kind is None:
            kind = "data" if edge.get("targetHandle") and str(edge.get("targetHandle")) not in ("exec", "") else (
                "conditional" if handle not in ("exec", "error") else "exec")
        if kind == "data":
            handle_kind = "data"
        else:
            handle_kind = "conditional" if handle not in ("exec", "error") else "exec"
            kind = handle_kind
        edges_out.append({
            "id": eid, "source": str(edge.get("source") or ""), "target": str(edge.get("target") or ""),
            "sourceHandle": handle,
            "targetHandle": str(edge.get("targetHandle") or "") if kind == "data" else str(edge.get("targetHandle") or "exec"),
            "kind": kind,
        })

    subflows, seen_sub = [], set()
    for sub in wf.get("subflows") or []:
        if not isinstance(sub, dict):
            continue
        sid = str(sub.get("id") or uid("s", 6))
        if sid in seen_sub:
            continue
        seen_sub.add(sid)
        subflows.append({"id": sid, "name": str(sub.get("name") or "زیرگردش‌کار")[:80],
                         "entry_node_id": str(sub.get("entry_node_id") or "")})

    tables = []
    names = set()
    for table in wf.get("tables") or []:
        clean_t = _clean_table(table)
        if clean_t and clean_t["name"] not in names:
            names.add(clean_t["name"])
            tables.append(clean_t)

    var_defs = []
    var_names = set()
    for var in wf.get("var_defs") or []:
        if not isinstance(var, dict):
            continue
        name = str(var.get("name") or "").strip()
        if not name or name in var_names:
            continue
        var_names.add(name)
        var_defs.append({
            "name": name[:64],
            "type": var.get("type") if var.get("type") in ("text", "number", "boolean", "date", "list", "object") else "text",
            "scope": var.get("scope") if var.get("scope") in ("execution", "user", "workflow", "global") else "user",
            "default": var.get("default", ""),
        })

    return {"version": wf.get("version", 1), "nodes": nodes_out, "edges": edges_out,
            "subflows": subflows, "tables": tables, "var_defs": var_defs}


def new_workflow():
    wf = {"nodes": [{"id": "n_start", "type": "start", "title": "شروع ربات", "pos": {"x": 80, "y": 160}, "config": {}}],
          "edges": [], "subflows": [], "tables": [], "var_defs": []}
    return normalize_workflow(wf)


def node_by_id(wf, node_id):
    return next((n for n in wf.get("nodes", []) if n.get("id") == node_id), None)


def auto_pos(wf):
    nodes = wf.get("nodes") or []
    if not nodes:
        return {"x": 80.0, "y": 120.0}
    max_y = max(n["pos"]["y"] for n in nodes)
    count = len(nodes)
    col = count % 4
    row = count // 4
    return {"x": 80.0 + col * 300.0, "y": 80.0 + row * 20.0 + max_y * 0.0 + (0 if count < 4 else row * 180.0)}


def add_node(wf, typ, pos=None, title=None, cfg=None, node_id=None):
    spec = get_spec(typ)
    if not spec:
        raise ValueError(f"نوع بلوک «{typ}» وجود ندارد.")
    if len(wf.get("nodes") or []) >= config.MAX_NODES:
        raise ValueError(f"سقف تعداد بلوک‌ها ({config.MAX_NODES}) پر شده است.")
    nid = node_id if node_id and not node_by_id(wf, node_id) else uid("n", 8)
    node = {"id": nid, "type": typ, "title": str(title or spec.title)[:LIMITS["title"]],
            "pos": {"x": _num((pos or auto_pos(wf)).get("x"), 80.0), "y": _num((pos or auto_pos(wf)).get("y"), 120.0)},
            "config": _clean_config(spec, cfg or {})}
    wf.setdefault("nodes", []).append(node)
    return node


def update_node(wf, node_id, patch):
    node = node_by_id(wf, node_id)
    if not node:
        raise ValueError("بلوک پیدا نشد.")
    spec = get_spec(node.get("type"))
    if patch.get("title") is not None:
        node["title"] = str(patch["title"])[:LIMITS["title"]]
    if isinstance(patch.get("pos"), dict):
        node["pos"] = {"x": _num(patch["pos"].get("x"), node["pos"]["x"]),
                       "y": _num(patch["pos"].get("y"), node["pos"]["y"])}
    if isinstance(patch.get("config"), dict):
        base = dict(node.get("config") or {})
        base.update(patch["config"])
        node["config"] = _clean_config(spec, base) if spec else base
    if "group" in patch:
        if patch["group"]:
            node["group"] = str(patch["group"])[:60]
        else:
            node.pop("group", None)
    if isinstance(patch.get("policy"), dict):
        node["policy"] = {"retries": int(min(max(_num(patch["policy"].get("retries"), 0), 0), 3)),
                          "timeout_ms": int(min(max(_num(patch["policy"].get("timeout_ms"), 0), 0), 120000))}
    return node


def remove_nodes(wf, node_ids):
    ids = set(node_ids)
    removed = [n["id"] for n in wf.get("nodes", []) if n["id"] in ids]
    wf["nodes"] = [n for n in wf.get("nodes", []) if n["id"] not in ids]
    wf["edges"] = [e for e in wf.get("edges", []) if e.get("source") not in ids and e.get("target") not in ids]
    for sub in wf.get("subflows", []):
        if sub.get("entry_node_id") in ids:
            sub["entry_node_id"] = ""
    return removed


def edge_handle_kind(wf, source, source_handle):
    node = node_by_id(wf, source)
    spec = get_spec(node.get("type")) if node else None
    if not spec:
        return None
    if source_handle in {p.key for p in spec.data_outputs()}:
        return "data"
    if source_handle == "exec":
        return "exec"
    if source_handle == "error":
        return "conditional"
    if source_handle in {b.key for b in spec.branches()}:
        return "conditional"
    return None


def add_edge(wf, source, source_handle, target, target_handle=None, kind=None, edge_id=None):
    source_handle = str(source_handle or "exec")
    target_handle = str(target_handle or ("exec" if kind != "data" else ""))
    src_node, tgt_node = node_by_id(wf, source), node_by_id(wf, target)
    if not src_node or not tgt_node:
        raise ValueError("بلوک مبدأ یا مقصد پیدا نشد.")
    if source == target:
        raise ValueError("یک بلوک نمی‌تواند به خودش وصل شود.")
    if len(wf.get("edges") or []) >= config.MAX_EDGES:
        raise ValueError(f"سقف تعداد اتصال‌ها ({config.MAX_EDGES}) پر شده است.")
    hkind = edge_handle_kind(wf, source, source_handle)
    if kind == "data" or hkind == "data":
        kind = "data"
        src_spec, tgt_spec = get_spec(src_node["type"]), get_spec(tgt_node["type"])
        if not src_spec or source_handle not in {p.key for p in src_spec.data_outputs()}:
            raise ValueError("این خروجی داده در بلوک مبدأ وجود ندارد.")
        if not tgt_spec or target_handle not in {p.key for p in tgt_spec.inputs}:
            raise ValueError("این ورودی داده در بلوک مقصد وجود ندارد.")
        target_handle = target_handle
    else:
        if hkind is None:
            raise ValueError("خروجی انتخاب‌شده در بلوک مبدأ وجود ندارد.")
        kind = hkind
        target_handle = target_handle or "exec"
        for e in wf.get("edges", []):
            if e.get("kind") != "data" and e.get("source") == source and (e.get("sourceHandle") or "exec") == source_handle:
                raise ValueError("از این خروجی قبلاً یک اتصال اجرا وصل شده است.")
    eid = edge_id if edge_id and not any(e.get("id") == edge_id for e in wf.get("edges", [])) else uid("e", 8)
    edge = {"id": eid, "source": source, "target": target, "sourceHandle": source_handle,
            "targetHandle": target_handle, "kind": kind}
    wf.setdefault("edges", []).append(edge)
    return edge


def remove_edge(wf, edge_id):
    before = len(wf.get("edges", []))
    wf["edges"] = [e for e in wf.get("edges", []) if e.get("id") != edge_id]
    return len(wf["edges"]) != before


def apply_operations(wf, ops):
    """اعمال عملیات ساختاری (از Copilot) روی یک کپی از Workflow."""
    result = copy.deepcopy(normalize_workflow(wf))
    report = {"added_nodes": [], "modified_nodes": [], "removed_nodes": [],
              "added_edges": [], "removed_edges": [], "warnings": []}
    id_map = {}

    def resolve(nid):
        return id_map.get(nid, nid)

    for op in ops or []:
        if not isinstance(op, dict):
            report["warnings"].append("عملیات نامعتبر نادیده گرفته شد.")
            continue
        name = str(op.get("op", "")).strip()
        try:
            if name == "add_node":
                typ = str(op.get("type", ""))
                if typ not in NODES:
                    report["warnings"].append(f"بلوک ناشناخته «{typ}» نادیده گرفته شد.")
                    continue
                pos = op.get("pos")
                node = add_node(result, typ, pos=pos, title=op.get("title"),
                                cfg=op.get("config") if isinstance(op.get("config"), dict) else {})
                if op.get("id"):
                    id_map[str(op["id"])] = node["id"]
                if op.get("group"):
                    node["group"] = str(op["group"])[:60]
                report["added_nodes"].append({"id": node["id"], "type": typ, "title": node["title"]})
            elif name == "update_node":
                node = node_by_id(result, resolve(str(op.get("id", ""))))
                if not node:
                    report["warnings"].append(f"بلوک برای ویرایش پیدا نشد: {op.get('id')}")
                    continue
                cfg_patch = op.get("config") if isinstance(op.get("config"), dict) else None
                update_node(result, node["id"], {"title": op.get("title"), "config": cfg_patch, "pos": op.get("pos")})
                report["modified_nodes"].append({"id": node["id"], "type": node["type"], "title": node["title"]})
            elif name == "remove_node":
                nid = resolve(str(op.get("id", "")))
                node = node_by_id(result, nid)
                if not node:
                    report["warnings"].append(f"بلوک برای حذف پیدا نشد: {op.get('id')}")
                    continue
                remove_nodes(result, [nid])
                report["removed_nodes"].append({"id": nid, "type": node["type"], "title": node["title"]})
            elif name == "add_edge":
                kind = op.get("kind")
                edge = add_edge(result, resolve(str(op.get("source", ""))), op.get("sourceHandle"),
                                resolve(str(op.get("target", ""))), op.get("targetHandle"), kind)
                report["added_edges"].append(edge)
            elif name == "remove_edge":
                eid = str(op.get("id", ""))
                edge = next((e for e in result.get("edges", []) if e.get("id") == eid), None)
                if edge and remove_edge(result, eid):
                    report["removed_edges"].append(edge)
                else:
                    report["warnings"].append(f"اتصال برای حذف پیدا نشد: {eid}")
            elif name == "add_var":
                vname = str(op.get("name", "")).strip()
                if not vname:
                    continue
                if not any(v.get("name") == vname for v in result.get("var_defs", [])):
                    result.setdefault("var_defs", []).append({
                        "name": vname[:64], "type": op.get("type") if op.get("type") in ("text", "number", "boolean", "date", "list", "object") else "text",
                        "scope": op.get("scope") if op.get("scope") in ("execution", "user", "workflow", "global") else "user",
                        "default": op.get("default", "")})
            elif name == "add_table":
                table = _clean_table({"name": op.get("name"), "label": op.get("label") or op.get("name"),
                                      "fields": op.get("fields") or []})
                if table and not any(t.get("name") == table["name"] for t in result.get("tables", [])):
                    result.setdefault("tables", []).append(table)
                elif table:
                    # افزودن فیلدهای جدید به جدول موجود
                    existing = next(t for t in result["tables"] if t["name"] == table["name"])
                    keys = {f["key"] for f in existing["fields"]}
                    for f in table["fields"]:
                        if f["key"] not in keys:
                            existing["fields"].append(f)
            elif name == "remove_var":
                vname = str(op.get("name", ""))
                result["var_defs"] = [v for v in result.get("var_defs", []) if v.get("name") != vname]
            else:
                report["warnings"].append(f"عملیات «{name}» پشتیبانی نمی‌شود.")
        except ValueError as exc:
            report["warnings"].append(str(exc))
    final = normalize_workflow(result)
    return final, report


def diff_workflows(before, after):
    before, after = normalize_workflow(before), normalize_workflow(after)
    b_nodes = {n["id"]: n for n in before["nodes"]}
    a_nodes = {n["id"]: n for n in after["nodes"]}
    added = [{"id": n["id"], "type": n["type"], "title": n["title"]} for n in after["nodes"] if n["id"] not in b_nodes]
    removed = [{"id": n["id"], "type": n["type"], "title": n["title"]} for n in before["nodes"] if n["id"] not in a_nodes]
    modified = []
    for nid, node in a_nodes.items():
        old = b_nodes.get(nid)
        if not old:
            continue
        changed = []
        if old.get("title") != node.get("title"):
            changed.append("title")
        if old.get("config") != node.get("config"):
            changed.append("config")
        if old.get("pos") != node.get("pos"):
            changed.append("pos")
        if changed:
            modified.append({"id": nid, "type": node["type"], "title": node["title"], "changed": changed})
    b_edges = {e["id"]: e for e in before["edges"]}
    a_edges = {e["id"]: e for e in after["edges"]}
    edges_added = [e for eid, e in a_edges.items() if eid not in b_edges]
    edges_removed = [e for eid, e in b_edges.items() if eid not in a_edges]
    b_tables = {t["name"] for t in before["tables"]}
    tables_added = [{"name": t["name"], "label": t["label"]} for t in after["tables"] if t["name"] not in b_tables]
    b_vars = {v["name"] for v in before["var_defs"]}
    vars_added = [v for v in after["var_defs"] if v["name"] not in b_vars]
    return {"added_nodes": added, "removed_nodes": removed, "modified_nodes": modified,
            "added_edges": edges_added, "removed_edges": edges_removed,
            "added_tables": tables_added, "added_vars": vars_added,
            "has_changes": bool(added or removed or modified or edges_added or edges_removed or tables_added or vars_added)}
