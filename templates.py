"""قالب‌های آماده شروع. همه قالب‌ها با Validator و Simulator تست می‌شوند."""
import copy

import editor


def _wf(nodes, edges, tables=None, var_defs=None, subflows=None):
    return editor.normalize_workflow({
        "nodes": [dict(n, config=n.get("config", {})) for n in nodes],
        "edges": [dict(e) for e in edges],
        "tables": tables or [], "var_defs": var_defs or [], "subflows": subflows or [],
    })


def _node(nid, typ, x, y, title=None, **cfg):
    item = {"id": nid, "type": typ, "pos": {"x": x, "y": y}, "config": cfg}
    if title:
        item["title"] = title
    return item


def _edge(source, target, handle="exec", target_handle="exec"):
    return {"id": f"e_{source}_{handle}_{target}", "source": source, "target": target,
            "sourceHandle": handle, "targetHandle": target_handle, "kind": "data" if handle == "data" else ("conditional" if handle not in ("exec", "error") else "exec")}


def _d(source, handle, target, target_handle):
    return {"id": f"e_{source}_{handle}_{target}_{target_handle}", "source": source, "target": target,
            "sourceHandle": handle, "targetHandle": target_handle, "kind": "data"}


def welcome_workflow():
    nodes = [
        _node("n1", "start", 60, 160),
        _node("n2", "send_message", 340, 120, "پیام خوش‌آمد",
              text="سلام {{user.first_name}} 👋\nبه ربات ما خوش آمدید. چه کاری برایتان انجام دهم؟",
              buttons=[[{"text": "ℹ️ درباره ما", "action": "callback", "value": "about"},
                        {"text": "📞 پشتیبانی", "action": "callback", "value": "support"}]]),
        _node("n3", "callback_query", 60, 420, "کلیک روی دکمه منو"),
        _node("n4", "answer_callback", 340, 400, "بستن حالت انتظار دکمه", text="انتخاب شد ✅"),
        _node("n5", "if_else", 600, 380, "کدام گزینه؟",
              mode="all",
              conditions=[{"left": "{{out.n3.data}}", "op": "eq", "right": "about", "value_type": "text"}]),
        _node("n6", "send_message", 900, 280, "درباره ما",
              text="🏢 ما یک تیم کوچک هستیم که با ربات‌های تلگرام کارها را ساده می‌کنیم."),
        _node("n7", "send_message", 900, 500, "پشتیبانی",
              text="📞 برای پشتیبانی دستور /support را بفرستید یا همین‌جا پیام بگذارید."),
    ]
    edges = [_edge("n1", "n2"), _edge("n3", "n4"), _edge("n4", "n5"),
             _edge("n5", "n6", "true"), _edge("n5", "n7", "false")]
    return _wf(nodes, edges)


def support_workflow():
    nodes = [
        _node("n1", "command", 60, 160, "دستور /support", command="support", description="ثبت درخواست پشتیبانی"),
        _node("n2", "send_message", 340, 140, "معرفی",
              text="سلام {{user.first_name}} 👋\nدرخواست خود را بنویسید تا تیم پشتیبانی بررسی کند."),
        _node("n3", "input_text", 640, 140, "گرفتن متن درخواست", prompt="مشکل یا درخواست خود را شرح دهید:"),
        _node("n4", "create_record", 940, 140, "ثبت تیکت",
              table="tickets",
              data=[{"key": "subject", "value": "درخواست پشتیبانی"},
                    {"key": "message", "value": "{{out.n3.text}}"},
                    {"key": "status", "value": "new"}]),
        _node("n5", "notify_admin", 1240, 140, "اعلان به ادمین",
              text="🎫 تیکت جدید از {{user.first_name}} ({{user.id}}):\n{{out.n3.text}}\nشناسه: {{out.n4.id}}"),
        _node("n6", "send_message", 1540, 140, "پیام تایید",
              text="✅ تیکت شما ثبت شد.\nشناسه پیگیری: {{out.n4.id}}"),
        _node("n7", "activity_log", 1840, 140, "ثبت در گزارش", message="تیکت {{out.n4.id}} ثبت شد.", level="info"),
    ]
    edges = [_edge("n1", "n2"), _edge("n2", "n3"), _edge("n3", "n4"), _edge("n4", "n5"),
             _edge("n5", "n6"), _edge("n6", "n7")]
    tables = [{"name": "tickets", "label": "تیکت‌های پشتیبانی",
               "fields": [{"key": "subject", "label": "موضوع", "type": "text"},
                          {"key": "message", "label": "متن درخواست", "type": "text"},
                          {"key": "status", "label": "وضعیت", "type": "text"}]}]
    return _wf(nodes, edges, tables=tables)


def shop_workflow():
    nodes = [
        _node("n1", "start", 60, 200),
        _node("n2", "selection", 340, 200, "انتخاب محصول",
              prompt="کدام محصول را می‌خواهید؟",
              options=[{"label": "اشتراک ماهانه", "value": "monthly"},
                       {"label": "اشتراک سالانه", "value": "yearly"}], mode="inline"),
        _node("n3", "set_variable", 640, 200, "ذخیره محصول",
              name="product", scope="user", value="{{out.n2.value}}"),
        _node("n4", "input_number", 920, 200, "تعداد",
              prompt="چند عدد می‌خواهید؟ (عدد بین ۱ تا ۱۰۰)", integer=True, min=1, max=100),
        _node("n5", "form", 1220, 200, "اطلاعات خریدار",
              prompt="برای ثبت سفارش اطلاعات زیر را کامل کنید:",
              fields=[{"key": "full_name", "label": "نام و نام خانوادگی", "type": "text", "required": True},
                      {"key": "phone", "label": "شماره تماس", "type": "phone", "required": True}]),
        _node("n6", "create_record", 1520, 200, "ثبت سفارش",
              table="orders",
              data=[{"key": "product", "value": "{{user_vars.product}}"},
                    {"key": "quantity", "value": "{{out.n4.value}}"},
                    {"key": "phone", "value": "{{out.n5.data.phone}}"},
                    {"key": "status", "value": "pending"}]),
        _node("n7", "notify_admin", 1820, 200, "اعلان سفارش",
              text="🛒 سفارش جدید:\nمحصول: {{user_vars.product}}\nتعداد: {{out.n4.value}}\nنام: {{out.n5.data.full_name}}\nتلفن: {{out.n5.data.phone}}"),
        _node("n8", "send_message", 2120, 200, "پیام ثبت سفارش",
              text="✅ سفارش شما با شناسه {{out.n6.id}} ثبت شد. به‌زودی با شما تماس می‌گیریم."),
    ]
    edges = [_edge("n1", "n2"), _edge("n2", "n3"), _edge("n3", "n4"), _edge("n4", "n5"),
             _edge("n5", "n6"), _edge("n6", "n7"), _edge("n7", "n8")]
    tables = [{"name": "orders", "label": "سفارش‌ها",
               "fields": [{"key": "product", "label": "محصول", "type": "text"},
                          {"key": "quantity", "label": "تعداد", "type": "number"},
                          {"key": "phone", "label": "تلفن", "type": "text"},
                          {"key": "status", "label": "وضعیت", "type": "text"}]}]
    return _wf(nodes, edges, tables=tables)


def feedback_workflow():
    nodes = [
        _node("n1", "command", 60, 180, "دستور /feedback", command="feedback", description="ثبت نظر سنجی"),
        _node("n2", "selection", 340, 180, "امتیاز رضایت",
              prompt="چقدر از خدمات ما راضی هستید؟",
              options=[{"label": "😍 عالی", "value": "5"}, {"label": "🙂 خوب", "value": "4"},
                       {"label": "😐 معمولی", "value": "3"}, {"label": "😞 ضعیف", "value": "2"}], mode="inline"),
        _node("n3", "if_else", 660, 180, "امتیاز بالا؟",
              mode="all",
              conditions=[{"left": "{{out.n2.value}}", "op": "gte", "right": "4", "value_type": "number"}]),
        _node("n4", "send_message", 980, 60, "تشکر",
              text="از بازخورد شما سپاسگزاریم! 🌟"),
        _node("n5", "input_text", 980, 320, "نظر تکمیلی",
              prompt="متأسفیم که راضی نبودید. چه چیزی را بهتر کنیم؟"),
        _node("n6", "create_record", 1280, 320, "ثبت بازخورد",
              table="feedback",
              data=[{"key": "rating", "value": "{{out.n2.value}}"},
                    {"key": "comment", "value": "{{out.n5.text}}"}]),
        _node("n7", "notify_admin", 1580, 320, "اعلان بازخورد",
              text="📝 بازخورد جدید (امتیاز {{out.n2.value}}):\n{{out.n5.text}}"),
        _node("n8", "send_message", 1880, 320, "پاسخ پایانی",
              text="ممنون از نظر شما. حتماً بررسی می‌کنیم. 🙏"),
    ]
    edges = [_edge("n1", "n2"), _edge("n2", "n3"), _edge("n3", "n4", "true"), _edge("n3", "n5", "false"),
             _edge("n5", "n6"), _edge("n6", "n7"), _edge("n7", "n8")]
    tables = [{"name": "feedback", "label": "بازخوردها",
               "fields": [{"key": "rating", "label": "امتیاز", "type": "number"},
                          {"key": "comment", "label": "توضیح", "type": "text"}]}]
    return _wf(nodes, edges, tables=tables)


def reminder_workflow():
    nodes = [
        _node("n1", "scheduled", 60, 180, "یادآور روزانه", kind="daily", time="09:00", interval_minutes=60, chat_id="123456789"),
        _node("n2", "register_user", 380, 180, "ثبت کاربر", tags="یادآور"),
        _node("n3", "send_message", 700, 180, "پیام یادآور",
              text="🌅 صبح بخیر {{user.first_name}}!\nاین یک یادآور روزانه آزمایشی است."),
        _node("n4", "activity_log", 1020, 180, "ثبت گزارش", message="یادآور روزانه اجرا شد.", level="info"),
    ]
    edges = [_edge("n1", "n2"), _edge("n2", "n3"), _edge("n3", "n4")]
    return _wf(nodes, edges)


TEMPLATES = [
    {"id": "welcome", "name": "خوش‌آمد و منوی اصلی", "icon": "play",
     "description": "پیام خوش‌آمد با دکمه‌های شیشه‌ای و پاسخ به هر گزینه.", "builder": welcome_workflow},
    {"id": "support", "name": "پشتیبانی و ثبت تیکت", "icon": "headphones",
     "description": "دستور /support، گرفتن متن درخواست، ثبت در جدول و اعلان به ادمین.", "builder": support_workflow},
    {"id": "shop", "name": "فروشگاه ساده (ثبت سفارش)", "icon": "shopping-cart",
     "description": "انتخاب محصول، گرفتن تعداد، فرم اطلاعات خریدار و ثبت سفارش.", "builder": shop_workflow},
    {"id": "feedback", "name": "نظرسنجی رضایت", "icon": "star",
     "description": "امتیازدهی کاربر، تشکر از امتیاز بالا و ثبت نظر تکمیلی در جدول.", "builder": feedback_workflow},
    {"id": "reminder", "name": "یادآور زمان‌بندی‌شده", "icon": "clock",
     "description": "اجرای روزانه در ساعت مشخص و ارسال پیام یادآور به چت مقصد.", "builder": reminder_workflow},
]


def public_templates():
    return [{"id": t["id"], "name": t["name"], "icon": t["icon"], "description": t["description"]} for t in TEMPLATES]


def get_template(template_id):
    for t in TEMPLATES:
        if t["id"] == template_id:
            return {"workflow": copy.deepcopy(t["builder"]()), "name": t["name"], "id": t["id"]}
    return None


def build_workflow(template_id):
    t = get_template(template_id)
    return t["workflow"] if t else None
