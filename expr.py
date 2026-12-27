"""حل قالب‌های {{...}} و ارزیابی شرط‌ها (مشترک بین موتور و Executorها)."""
import json
import re

PLACEHOLDER = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def stringify(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        try:
            return json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def navigate(obj, keys):
    cur = obj
    for key in keys:
        if cur is None:
            return None
        if isinstance(cur, dict):
            if key in cur:
                cur = cur[key]
            else:
                return None
        elif isinstance(cur, (list, tuple)):
            try:
                cur = cur[int(key)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return cur


def resolve_path(path, ctx):
    path = path.strip()
    if path.startswith("out.") or path.startswith("nodes."):
        parts = path.split(".")[1:]
        if not parts:
            return None
        node_id = parts[0]
        return navigate(ctx.outputs.get(node_id, {}), parts[1:]) if len(parts) > 1 else ctx.outputs.get(node_id)
    if path.startswith("user."):
        return navigate(ctx.user, path.split(".")[1:])
    if path.startswith("vars."):
        return navigate(ctx.vars, path.split(".")[1:])
    if path.startswith("user_vars."):
        return navigate(ctx.user_vars, path.split(".")[1:])
    if path.startswith("workflow."):
        return navigate(ctx.workflow_vars, path.split(".")[1:])
    if path.startswith("global."):
        return navigate(ctx.global_vars, path.split(".")[1:])
    if path == "input":
        return ctx.vars.get("input")
    if path == "error":
        return ctx.vars.get("error")
    # جست‌وجوی خودکار بر اساس اولویت
    if path in ctx.vars:
        return ctx.vars[path]
    if path in ctx.user_vars:
        return ctx.user_vars[path]
    if path in ctx.workflow_vars:
        return ctx.workflow_vars[path]
    if path in ctx.global_vars:
        return ctx.global_vars[path]
    if isinstance(ctx.user, dict) and path in ctx.user:
        return ctx.user[path]
    return None


def resolve_templates(value, ctx):
    if isinstance(value, str):
        matches = list(PLACEHOLDER.finditer(value))
        if not matches:
            return value
        if len(matches) == 1 and matches[0].span() == (0, len(value)):
            return resolve_path(matches[0].group(1), ctx)

        def repl(match):
            return stringify(resolve_path(match.group(1), ctx))

        return PLACEHOLDER.sub(repl, value)
    if isinstance(value, list):
        return [resolve_templates(v, ctx) for v in value]
    if isinstance(value, dict):
        return {k: resolve_templates(v, ctx) for k, v in value.items()}
    return value


def is_truthy(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no", "off", "none", "null", "[]", "{}")
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return bool(value)


def to_number(value, default=0.0):
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "").translate(
            str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        try:
            return float(cleaned)
        except ValueError:
            return default
    return default


def _equal(left, right, value_type="auto"):
    if value_type == "number":
        return to_number(left) == to_number(right)
    if value_type == "boolean":
        return is_truthy(left) == is_truthy(right)
    if value_type == "text":
        return stringify(left).strip() == stringify(right).strip()
    # auto
    if isinstance(left, (int, float)) and not isinstance(left, bool) or isinstance(right, (int, float)) and not isinstance(right, bool):
        ln, rn = to_number(left, None), to_number(right, None)
        if ln is not None and rn is not None:
            return ln == rn
    if isinstance(left, bool) or isinstance(right, bool):
        sl, sr = stringify(left).lower(), stringify(right).lower()
        if sl in ("true", "false") and sr in ("true", "false"):
            return sl == sr
    return stringify(left).strip() == stringify(right).strip()


def compare_values(op, left, right, value_type="auto"):
    if op in ("empty", "is_empty"):
        return not is_truthy(left)
    if op in ("not_empty", "not_empty_value"):
        return is_truthy(left)
    if op == "eq":
        return _equal(left, right, value_type)
    if op == "neq":
        return not _equal(left, right, value_type)
    if op in ("contains", "not_contains", "starts", "ends"):
        text = stringify(left).lower()
        needle = stringify(right).lower()
        if op == "contains":
            return needle in text
        if op == "not_contains":
            return needle not in text
        return text.startswith(needle) if op == "starts" else text.endswith(needle)
    ln, rn = to_number(left, 0.0), to_number(right, 0.0)
    if op == "gt":
        return ln > rn
    if op == "gte":
        return ln >= rn
    if op == "lt":
        return ln < rn
    if op == "lte":
        return ln <= rn
    raise ValueError(f"عملگر مقایسه نامعتبر است: {op}")


def evaluate_conditions(conditions, mode, ctx):
    conditions = conditions or []
    if not conditions:
        return False
    results = []
    for cond in conditions:
        if not isinstance(cond, dict):
            continue
        left = resolve_templates(cond.get("left", ""), ctx)
        right = resolve_templates(cond.get("right", ""), ctx)
        op = str(cond.get("op", "eq")).strip()
        vtype = cond.get("value_type") or "auto"
        try:
            results.append(compare_values(op, left, right, vtype))
        except ValueError:
            results.append(False)
    if not results:
        return False
    return all(results) if mode == "all" else any(results)
