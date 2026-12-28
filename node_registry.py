"""مرجع رسمی همه Nodeها: دسته‌بندی، فیلدها، ورودی/خروجی و اعتبارسنجی."""
from node_schemas import FieldSpec, NodeSpec, PortSpec, SCHEMA_VERSION

CATEGORIES = [
    {"id": "triggers", "title": "رویدادها و شروع", "color": "#3b82f6", "icon": "bolt"},
    {"id": "messaging", "title": "پیام‌رسانی تلگرام", "color": "#0ea5e9", "icon": "send"},
    {"id": "logic", "title": "منطق و جریان", "color": "#8b5cf6", "icon": "branch"},
    {"id": "data", "title": "داده و کاربر", "color": "#10b981", "icon": "database"},
    {"id": "interaction", "title": "تعامل با کاربر", "color": "#f59e0b", "icon": "chat"},
    {"id": "integration", "title": "اتصالات و پیشرفته", "color": "#ec4899", "icon": "plug"},
    {"id": "admin", "title": "زمان، اعلان و مدیریت", "color": "#64748b", "icon": "shield"},
]

PARSE_MODE_OPTIONS = [
    {"value": "html", "label": "HTML (توصیه‌شده)"},
    {"value": "none", "label": "متن ساده"},
]
SCOPE_OPTIONS = [
    {"value": "execution", "label": "همین اجرا (موقت)"},
    {"value": "user", "label": "کاربر (ذخیره دائمی)"},
    {"value": "workflow", "label": "گردش‌کار (مشترک همه کاربران)"},
    {"value": "global", "label": "سراسری استودیو"},
]

# f(key, label, type, default/required, extra...) کوتاه‌نویس
def F(key, label, typ="text", required=False, default=None, options=None, placeholder="",
      help="", advanced=False, show_if=None, min=None, max=None):
    return FieldSpec(key=key, label=label, type=typ, default=default, options=options,
                     placeholder=placeholder, help=help, required=required,
                     advanced=advanced, show_if=show_if, min=min, max=max)


def O(key, label, typ="text", desc=""):
    return PortSpec(key=key, label=label, kind="data", data_type=typ, desc=desc)


def B(key, label, desc=""):
    return PortSpec(key=key, label=label, kind="branch", desc=desc)


def I(key, label, typ="text", desc=""):
    return PortSpec(key=key, label=label, kind="data", data_type=typ, desc=desc)


def _buttons():
    return F("buttons", "دکمه‌ها", "buttons", default=[], advanced=False,
             help="ردیف‌های دکمه؛ برای هر دکمه متن و نوع (کال‌بک یا لینک) را وارد کنید.")


def _parse_mode():
    return F("parse_mode", "قالب متن", "select", default="html", options=PARSE_MODE_OPTIONS, advanced=True)


def _chat_id(help="خالی = همین چت"):
    return F("chat_id", "شناسه چت مقصد", "text", default="", placeholder="مثلاً 123456789", help=help, advanced=True)


def _message_id():
    return F("message_id", "شناسه پیام", "text", required=True, placeholder="{{out.n1.message_id}}")


def _media(kind, label, help="آدرس اینترنتی فایل یا file_id تلگرام"):
    return F(kind, label, "text", required=True, placeholder="https://... یا file_id", help=help)


SPECS = []


def add(typ, category, title, icon, description, fields=None, outputs=None, inputs=None,
        entry=False, advanced=False, requires="", keywords=""):
    spec = NodeSpec(type=typ, category=category, title=title, description=description, icon=icon,
                    fields=fields or [], outputs=outputs or [], inputs=inputs or [],
                    entry=entry, advanced=advanced, requires=requires, keywords=keywords,
                    schema_version=SCHEMA_VERSION)
    SPECS.append(spec)
    return spec


# ======================= A. Triggers & Events =======================
add("start", "triggers", "شروع ربات", "play",
    "با استارت‌شدن ربات یا دکمه Start اجرا می‌شود. نقطه ورود اصلی ربات است.",
    fields=[F("note", "توضیح (اختیاری)", "text", advanced=True)],
    outputs=[], entry=True, keywords="start bot started استارت شروع")

add("command", "triggers", "دستور (Command)", "terminal",
    "وقتی کاربر دستوری مثل /help می‌فرستد اجرا می‌شود. متن بعد از دستور در args قرار می‌گیرد.",
    fields=[F("command", "دستور", required=True, default="start", placeholder="مثلاً help"),
            F("description", "توضیح برای منوی دستورات", "text", default="", placeholder="اختیاری")],
    outputs=[O("args", "arguments", "text", "متن بعد از دستور"), O("text", "متن کامل پیام", "text")],
    entry=True, keywords="command دستور کامند")

add("message_received", "triggers", "پیام دریافتی", "message",
    "با رسیدن پیام متنی یا فایل از کاربر اجرا می‌شود. می‌توانید با «شامل» آن را فیلتر کنید.",
    fields=[F("contains", "شامل متن (اختیاری)", "text", default="", help="خالی = همه پیام‌ها")],
    outputs=[O("text", "متن پیام", "text"), O("message_id", "شناسه پیام", "number"),
             O("file_id", "_file_id", "text", "شناسه فایل پیوست")],
    entry=True, keywords="message پیام دریافت")

add("callback_query", "triggers", "کلیک روی دکمه (Callback)", "click",
    "وقتی کاربر دکمه شیشه‌ای را می‌زند اجرا می‌شود. داده دکمه در data قرار می‌گیرد.",
    fields=[F("data", "داده برابر یا شروع‌شونده با (اختیاری)", "text", default="", placeholder="خالی = همه کلیک‌ها")],
    outputs=[O("data", "داده دکمه", "text"), O("message_id", "شناسه پیام", "number")],
    entry=True, keywords="callback کلیک دکمه کالبک")

add("member_joined", "triggers", "عضویت عضو جدید", "user-plus",
    "وقتی عضو جدیدی به گروه اضافه می‌شود اجرا می‌شود.",
    fields=[], outputs=[O("user_id", "شناسه عضو", "text"), O("first_name", "نام", "text"),
                        O("username", "نام کاربری", "text"), O("chat_id", "شناسه گروه", "text")],
    entry=True, requires="فقط در گروه‌هایی که ربات آن‌ها را می‌بیند؛ جزئیات عضویت ممکن است محدود باشد.",
    keywords="member joined عضو جدید")

add("member_left", "triggers", "خروج عضو", "user-minus",
    "وقتی عضوی گروه را ترک می‌کند یا حذف می‌شود اجرا می‌شود.",
    fields=[], outputs=[O("user_id", "شناسه عضو", "text"), O("first_name", "نام", "text"),
                        O("chat_id", "شناسه گروه", "text")],
    entry=True, requires="تلگرام رویداد خروج را فقط در گروه‌ها و با دسترسی ادمین ربات می‌فرستد.",
    keywords="member left خروج ترک")

add("scheduled", "triggers", "زمان‌بندی‌شده", "clock",
    "در بازه‌های زمانی مشخص یا هر روز در ساعت تعیین‌شده اجرا می‌شود.",
    fields=[F("kind", "نوع زمان‌بندی", "select", default="interval",
              options=[{"value": "interval", "label": "هر چند دقیقه"}, {"value": "daily", "label": "هر روز در ساعت"}]),
            F("interval_minutes", "هر چند دقیقه", "number", default=60, show_if={"kind": "interval"}, min=1, max=10080),
            F("time", "ساعت (UTC)", "text", default="09:00", placeholder="HH:MM", show_if={"kind": "daily"}),
            F("chat_id", "شناسه چت مقصد", "text", required=True, placeholder="عدد چت یا گروه")],
    outputs=[O("run_time", "زمان اجرا", "date")],
    entry=True, advanced=True, keywords="schedule scheduled زمان‌بندی کرون")

add("webhook", "triggers", "وب‌هوک ورودی", "webhook",
    "با درخواست POST از یک سرویس بیرونی به آدرس اختصاصی پروژه اجرا می‌شود.",
    fields=[F("secret", "کلید محرمانه", "text", default="", help="خالی = هنگام انتشار خودکار ساخته می‌شود.")],
    outputs=[O("payload", "داده JSON", "object"), O("body", "متن خام", "text")],
    entry=True, advanced=True, requires="آدرس فراخوانی پس از انتشار در پنجره انتشار نمایش داده می‌شود.",
    keywords="webhook وب‌هوک ورودی")

# ======================= B. Telegram Actions & Messaging =======================
add("send_message", "messaging", "ارسال پیام", "send",
    "یک پیام متنی به کاربر یا چت مشخص می‌فرستد.",
    fields=[F("text", "متن پیام", "textarea", required=True, placeholder="سلام {{user.first_name}} 👋"),
            _chat_id(), _buttons(), _parse_mode(),
            F("disable_preview", "بدون پیش‌نمایش لینک", "boolean", default=False, advanced=True)],
    inputs=[I("text", "متن", "text")],
    outputs=[O("message_id", "شناسه پیام", "number"), O("ok", "موفق", "boolean")],
    keywords="send message ارسال پیام")

add("edit_message", "messaging", "ویرایش پیام", "edit",
    "متن یا دکمه‌های یک پیام قبلی ربات را تغییر می‌دهد.",
    fields=[_message_id(), F("text", "متن جدید", "textarea", required=True),
            _buttons(), _parse_mode()],
    inputs=[I("message_id", "شناسه پیام", "number"), I("text", "متن", "text")],
    outputs=[O("ok", "موفق", "boolean")],
    keywords="edit ویرایش پیام")

add("delete_message", "messaging", "حذف پیام", "trash",
    "یک پیام ارسال‌شده را حذف می‌کند.",
    fields=[_message_id()],
    outputs=[O("ok", "موفق", "boolean")],
    keywords="delete حذف پیام")

add("forward_message", "messaging", "هدایت پیام (Forward)", "forward",
    "پیام را با نشان «Forwarded from» به چت دیگری می‌فرستد.",
    fields=[_message_id(),
            F("from_chat_id", "چت مبدأ", "text", default="", help="خالی = همین چت", advanced=True),
            F("to_chat_id", "چت مقصد", "text", default="", help="خالی = همین چت", advanced=True)],
    outputs=[O("message_id", "شناسه پیام جدید", "number")],
    keywords="forward هدایت فوروارد")

add("copy_message", "messaging", "کپی پیام", "copy",
    "پیام را بدون برچسب Forward به چت دیگری می‌فرستد.",
    fields=[_message_id(),
            F("from_chat_id", "چت مبدأ", "text", default="", help="خالی = همین چت", advanced=True),
            F("to_chat_id", "چت مقصد", "text", default="", help="خالی = همین چت", advanced=True),
            F("caption", "توضیح جدید (اختیاری)", "textarea", advanced=True)],
    outputs=[O("message_id", "شناسه پیام جدید", "number")],
    keywords="copy کپی")

add("send_photo", "messaging", "ارسال عکس", "image",
    "یک عکس با آدرس اینترنتی یا file_id می‌فرستد.",
    fields=[_media("photo", "عکس"), F("caption", "توضیح", "textarea"), _buttons(), _parse_mode()],
    inputs=[I("photo", "عکس", "text"), I("caption", "توضیح", "text")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="photo عکس تصویر")

add("send_video", "messaging", "ارسال ویدیو", "video",
    "یک ویدیو با آدرس اینترنتی یا file_id می‌فرستد.",
    fields=[_media("video", "ویدیو"), F("caption", "توضیح", "textarea"), _buttons(), _parse_mode()],
    inputs=[I("video", "ویدیو", "text"), I("caption", "توضیح", "text")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="video ویدیو فیلم")

add("send_document", "messaging", "ارسال فایل (Document)", "file",
    "یک فایل سند با آدرس اینترنتی یا file_id می‌فرستد.",
    fields=[_media("document", "فایل"), F("caption", "توضیح", "textarea"), _buttons(), _parse_mode()],
    inputs=[I("document", "فایل", "text"), I("caption", "توضیح", "text")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="document فایل سند")

add("send_audio", "messaging", "ارسال صدا (Audio)", "music",
    "یک فایل صوتی با آدرس اینترنتی یا file_id می‌فرستد.",
    fields=[_media("audio", "صدا"), F("caption", "توضیح", "textarea"), _buttons(), _parse_mode()],
    inputs=[I("audio", "صدا", "text"), I("caption", "توضیح", "text")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="audio music صدا موزیک")

add("send_location", "messaging", "ارسال موقعیت مکانی", "map-pin",
    "موقعیت جغرافیایی را روی نقشه می‌فرستد.",
    fields=[F("latitude", "عرض جغرافیایی", "text", required=True, placeholder="35.6892"),
            F("longitude", "طول جغرافیایی", "text", required=True, placeholder="51.3890")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="location موقعیت مکان")

add("send_contact", "messaging", "ارسال مخاطب", "contact",
    "یک کارت مخاطب با شماره تلفن می‌فرستد.",
    fields=[F("phone_number", "شماره تلفن", "text", required=True, placeholder="+98912..."),
            F("first_name", "نام", "text", required=True), F("last_name", "نام خانوادگی", "text")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="contact مخاطب شماره")

add("send_media", "messaging", "ارسال مجموعه رسانه", "layers",
    "یک یا چند عکس/ویدیو/فایل/صدا را می‌فرستد؛ چند مورد عکس یا ویدیو به‌صورت آلبوم ارسال می‌شود.",
    fields=[F("kind", "نوع رسانه", "select", required=True, default="photo",
              options=[{"value": "photo", "label": "عکس"}, {"value": "video", "label": "ویدیو"},
                       {"value": "document", "label": "فایل"}, {"value": "audio", "label": "صدا"}]),
            F("media", "فایل‌ها (هر خط یک آدرس یا file_id)", "textarea", required=True),
            F("caption", "توضیح", "textarea"), _buttons(), _parse_mode()],
    inputs=[I("media", "فایل‌ها", "text")],
    outputs=[O("message_id", "شناسه پیام", "number"), O("count", "تعداد", "number")],
    keywords="media album آلبوم رسانه چند")

add("answer_callback", "messaging", "پاسخ به کلیک دکمه", "check-circle",
    "انتظار چرخش دکمه را تمام می‌کند و می‌تواند یک پیام کوتاه یا هشدار نشان دهد.",
    fields=[F("text", "متن پاسخ (اختیاری)", "text", default=""),
            F("show_alert", "نمایش به‌صورت هشدار", "boolean", default=False)],
    outputs=[O("ok", "موفق", "boolean")], keywords="answer callback جواب دکمه")

add("pin_message", "messaging", "سنجاق پیام", "pin",
    "یک پیام را در چت سنجاق می‌کند.",
    fields=[_message_id(), F("disable_notification", "بدون اعلان", "boolean", default=False, advanced=True)],
    outputs=[O("ok", "موفق", "boolean")],
    requires="ربات باید در گروه ادمین باشد و پیام در همان چت باشد.", keywords="pin سنجاق")

add("unpin_message", "messaging", "برداشتن سنجاق", "pin-off",
    "سنجاق پیام را برمی‌دارد.",
    fields=[_message_id()], outputs=[O("ok", "موفق", "boolean")],
    requires="ربات باید اجازه مدیریت پیام‌ها را در چت داشته باشد.", keywords="unpin برداشتن سنجاق")

add("send_invoice", "messaging", "ارسال صورت‌حساب (پرداخت)", "credit-card",
    "صورت‌حساب پرداخت تلگرام می‌فرستد (ارز XTR برای Stars یا ارز رسمی با توکن پرداخت).",
    fields=[F("title", "عنوان", "text", required=True), F("description", "توضیح", "textarea", required=True),
            F("payload", "شناسه داخلی سفارش", "text", required=True, placeholder="order-1001"),
            F("currency", "ارز", "text", required=True, default="XTR", help="XTR برای Stars؛ مانند USD برای پرداخت عادی"),
            F("prices", "قیمت‌ها", "keyvalue", default=[{"key": "مبلغ", "value": "100"}], required=True,
              help="کلید = عنوان قلم، مقدار = مبلغ به کوچک‌ترین واحد (مثلاً سنت یا Stars)"),
            F("provider_token", "توکن درگاه پرداخت", "text", default="", advanced=True,
              help="برای XTR خالی بگذارید؛ برای ارز دیگر توکن BotFather را وارد کنید.")],
    outputs=[O("message_id", "شناسه پیام", "number")],
    requires="پرداخت واقعی به توکن درگاه BotFather یا Stars نیاز دارد؛ کاربر باید دکمه پرداخت را بزند.",
    keywords="payment invoice پرداخت صورتحساب فاکتور")
# ======================= C. Logic & Conditions =======================
add("if_else", "logic", "شرط اگر / وگرنه", "git-branch",
    "شرط‌ها را بررسی می‌کند و مسیر «درست» یا «نادرست» را ادامه می‌دهد.",
    fields=[F("mode", "حالت ترکیب شرط‌ها", "select", default="all",
              options=[{"value": "all", "label": "همه شرط‌ها برقرار باشد (AND)"},
                       {"value": "any", "label": "حداقل یکی برقرار باشد (OR)"}]),
            F("conditions", "شرط‌ها", "conditions", required=True, default=[],
              help="مقدارها می‌توانند متن، عدد یا متغیر {{...}} باشند.")],
    outputs=[B("true", "درست"), B("false", "نادرست")],
    keywords="if else شرط اگر وگرنه مقایسه")

add("switch", "logic", "انتخاب چندحالته (Switch)", "list-tree",
    "مقدار را با چند حالت مقایسه می‌کند و مسیر حالت منطبق یا پیش‌فرض را می‌رود.",
    fields=[F("value", "مقدار", "text", required=True, placeholder="{{vars.choice}}")] +
           [F(f"match_{i}", f"حالت {i}", "text", default="", placeholder="مقدار برابر") for i in range(1, 5)],
    outputs=[B("case_1", "حالت ۱"), B("case_2", "حالت ۲"), B("case_3", "حالت ۳"),
             B("case_4", "حالت ۴"), B("default", "پیش‌فرض")],
    advanced=True, keywords="switch حالت چندحالته")

add("compare", "logic", "مقایسه مقادیر", "scale",
    "دو مقدار را مقایسه می‌کند و نتیجه درست/نادرست می‌دهد.",
    fields=[F("left", "مقدار اول", "text", required=True),
            F("op", "عملگر", "select", required=True, default="eq",
              options=[{"value": "eq", "label": "برابر (=)"}, {"value": "neq", "label": "نابرابر (≠)"},
                       {"value": "gt", "label": "بزرگ‌تر (>)"}, {"value": "gte", "label": "بزرگ‌تر یا مساوی (≥)"},
                       {"value": "lt", "label": "کوچک‌تر (<)"}, {"value": "lte", "label": "کوچک‌تر یا مساوی (≤)"},
                       {"value": "contains", "label": "شامل"}, {"value": "not_contains", "label": "شامل نباشد"},
                       {"value": "starts", "label": "شروع‌شونده با"}, {"value": "ends", "label": "پایان‌یافته با"},
                       {"value": "empty", "label": "خالی باشد"}, {"value": "not_empty", "label": "خالی نباشد"}]),
            F("right", "مقدار دوم", "text", default=""),
            F("value_type", "نوع مقایسه", "select", default="auto", advanced=True,
              options=[{"value": "auto", "label": "تشخیص خودکار"}, {"value": "text", "label": "متن"},
                       {"value": "number", "label": "عدد"}, {"value": "boolean", "label": "درست/نادرست"}])],
    inputs=[I("left", "مقدار اول", "any"), I("right", "مقدار دوم", "any")],
    outputs=[O("result", "نتیجه", "boolean")], keywords="compare مقایسه برابر بزرگتر")

add("logic_gate", "logic", "ترکیب شرط‌ها (AND/OR)", "sliders",
    "چند شرط را با «همه» یا «حداقل یکی» ترکیب می‌کند و یک نتیجه درست/نادرست می‌دهد.",
    fields=[F("mode", "حالت", "select", default="all",
              options=[{"value": "all", "label": "همه (AND)"}, {"value": "any", "label": "حداقل یکی (OR)"}]),
            F("conditions", "شرط‌ها", "conditions", required=True, default=[])],
    outputs=[O("result", "نتیجه", "boolean")], advanced=True, keywords="and or همه یکی منطق")

add("delay", "logic", "مکث (انتظار زمانی)", "timer",
    "اجرای گردش‌کار را برای مدت مشخص متوقف می‌کند و سپس ادامه می‌دهد.",
    fields=[F("seconds", "مدت (ثانیه)", "number", required=True, default=5, min=0, max=86400)],
    outputs=[],
    requires="در ربات واقعی، ادامه پس از زمان مقرر توسط Worker انجام می‌شود؛ در شبیه‌ساز بدون توقف است.",
    keywords="delay wait مکث صبر تاخیر")

add("loop", "logic", "حلقه روی فهرست", "repeat",
    "روی آیتم‌های یک فهرست تکرار می‌کند. مسیر «بدنه» را برای هر آیتم و سپس «پایان» را ادامه می‌دهد؛ برای تکرار، انتهای بدنه را دوباره به همین بلوک وصل کنید.",
    fields=[F("items", "فهرست آیتم‌ها", "textarea", required=True,
              placeholder="{{out.n2.records}} یا هر خط یک آیتم"),
            F("item_var", "نام متغیر هر آیتم", "text", default="item"),
            F("max_iterations", "سقف تکرار", "number", default=100, min=1, max=500, advanced=True)],
    outputs=[B("body", "بدنه (هر آیتم)"), B("done", "پایان"), O("count", "تعداد تکرار", "number")],
    keywords="loop تکرار حلقه for each")

add("stop_flow", "logic", "پایان گردش‌کار", "square",
    "اجرای گردش‌کار را در همین نقطه تمام می‌کند.",
    fields=[F("status", "وضعیت", "select", default="success",
              options=[{"value": "success", "label": "موفق"}, {"value": "error", "label": "خطا"}]),
            F("message", "پیام پایان (اختیاری)", "text", default="")],
    outputs=[], keywords="stop end پایان توقف")

add("call_subflow", "logic", "فراخوانی زیرگردش‌کار", "boxes",
    "به زیرگردش‌کار انتخاب‌شده می‌رود و پس از Return، نتیجه را ادامه می‌دهد.",
    fields=[F("subflow", "زیرگردش‌کار", "subflow", required=True, default=""),
            F("args", "پارامترها", "keyvalue", default=[], advanced=True)],
    outputs=[O("result", "نتیجه Return", "any")],
    requires="ابتدا در بخش «زیرگردش‌کارها» یک زیرگردش‌کار با گره شروع تعریف کنید.",
    keywords="subflow زیرگردشکار فراخوانی تابع")

add("return", "logic", "بازگشت از زیرگردش‌کار (Return)", "corner-up-left",
    "زیرگردش‌کار را تمام می‌کند و مقدار را به بلوک فراخوان برمی‌گرداند.",
    fields=[F("value", "مقدار بازگشتی", "text", default="")],
    outputs=[], advanced=True, keywords="return بازگشت")

add("wait_input", "logic", "انتظار برای ورودی کاربر", "hourglass",
    "منتظر پیام بعدی کاربر (یا کلیک دکمه) می‌ماند و سپس ادامه می‌دهد.",
    fields=[F("prompt", "پیام درخواست (اختیاری)", "textarea", default=""),
            F("accept", "نوع ورودی", "select", default="any",
              options=[{"value": "any", "label": "پیام یا کلیک دکمه"}, {"value": "message", "label": "فقط پیام"},
                       {"value": "callback", "label": "فقط کلیک دکمه"}])],
    outputs=[O("text", "متن پیام", "text"), O("callback", "داده دکمه", "text"),
             O("data", "متن یا داده دکمه", "text"), O("message_id", "شناسه پیام", "number"),
             O("file_id", "شناسه فایل", "text")],
    keywords="wait input انتظار ورودی")

add("error_handler", "logic", "مسیر خطا (Error Route)", "alert-triangle",
    "اگر یک بلوک خطا بدهد و مسیر خطای محلی نداشته باشد، اجرا به این بلوک می‌رود. اطلاعات خطا در {{vars.error.message}} و {{vars.error.node_id}} است.",
    fields=[], outputs=[O("error", "اطلاعات خطا", "object")],
    keywords="error خطا مدیریت خطا")

# ======================= D. User & Data =======================
def _table():
    return F("table", "جدول داده", "table", required=True, default="", help="در تب «داده‌ها» جدول بسازید.")


add("create_record", "data", "ثبت رکورد جدید", "plus-square",
    "یک رکورد جدید در جدول انتخاب‌شده ذخیره می‌کند.",
    fields=[_table(), F("data", "مقادیر فیلدها", "keyvalue", required=True, default=[],
                        help="کلید = نام فنی فیلد، مقدار = مقدار یا {{...}}")],
    outputs=[O("id", "شناسه رکورد", "text"), O("record", "رکورد", "object")],
    keywords="create record ثبت رکورد ذخیره")

add("get_record", "data", "دریافت رکورد", "search",
    "یک رکورد را با شناسه‌اش می‌خواند.",
    fields=[_table(), F("record_id", "شناسه رکورد", "text", required=True)],
    outputs=[O("record", "رکورد", "object"), O("found", "پیدا شد", "boolean")],
    keywords="get record دریافت رکورد")

add("update_record", "data", "ویرایش رکورد", "edit-3",
    "فیلدهای یک رکورد موجود را به‌روزرسانی می‌کند.",
    fields=[_table(), F("record_id", "شناسه رکورد", "text", required=True),
            F("data", "مقادیر جدید", "keyvalue", required=True, default=[])],
    outputs=[O("record", "رکورد", "object"), O("ok", "موفق", "boolean")],
    keywords="update record ویرایش رکورد")

add("delete_record", "data", "حذف رکورد", "trash-2",
    "یک رکورد را با شناسه‌اش حذف می‌کند.",
    fields=[_table(), F("record_id", "شناسه رکورد", "text", required=True)],
    outputs=[O("ok", "موفق", "boolean")], keywords="delete record حذف رکورد")

add("query_records", "data", "جست‌وجو در جدول", "filter",
    "رکوردهای یک جدول را با فیلتر، جست‌وجو، مرتب‌سازی و صفحه‌بندی می‌خواند.",
    fields=[_table(), F("filters", "فیلترها", "keyvalue", default=[], help="کلید = نام فیلد، مقدار = مقدار برابر"),
            F("search", "جست‌وجوی متنی", "text", default="", advanced=True),
            F("sort_field", "مرتب‌سازی بر اساس", "text", default="created_at", advanced=True),
            F("sort_order", "جهت مرتب‌سازی", "select", default="desc", advanced=True,
              options=[{"value": "desc", "label": "نزولی"}, {"value": "asc", "label": "صعودی"}]),
            F("limit", "تعداد در صفحه", "number", default=20, min=1, max=500, advanced=True),
            F("offset", "شروع از ردیف", "number", default=0, min=0, advanced=True)],
    outputs=[O("records", "رکوردها", "list"), O("count", "تعداد این صفحه", "number"),
             O("total", "تعداد کل", "number")],
    keywords="query search filter جستجو فیلتر جدول لیست")

add("count_records", "data", "شمارش رکوردها", "hash",
    "تعداد رکوردهای جدول را با فیلتر اختیاری می‌شمارد.",
    fields=[_table(), F("filters", "فیلترها", "keyvalue", default=[], advanced=True)],
    outputs=[O("count", "تعداد", "number")], advanced=True, keywords="count شمارش تعداد")

add("register_user", "data", "ثبت / به‌روزرسانی کاربر", "user-check",
    "کاربر تلگرام را در دیتابیس ربات ثبت یا به‌روزرسانی می‌کند و می‌گوید کاربر جدید است یا نه.",
    fields=[F("tags", "برچسب‌ها (با ویرگول)", "text", default=""),
            F("profile", "فیلدهای پروفایل", "keyvalue", default=[], advanced=True)],
    outputs=[O("user", "کاربر", "object"), O("is_new", "کاربر جدید", "boolean"),
             O("is_admin", "ادمین", "boolean")],
    keywords="register user ثبت کاربر عضو")

add("get_user", "data", "دریافت اطلاعات کاربر", "user",
    "اطلاعات کاربر (نام، برچسب‌ها، وضعیت، متغیرها) را می‌خواند.",
    fields=[F("user_id", "شناسه کاربر (خالی = فرستنده)", "text", default="", advanced=True)],
    outputs=[O("user", "کاربر", "object"), O("found", "پیدا شد", "boolean")],
    keywords="get user کاربر اطلاعات")

add("update_profile", "data", "ویرایش پروفایل کاربر", "user-cog",
    "نام، نام خانوادگی، نام کاربری یا فیلدهای دلخواه پروفایل کاربر را تغییر می‌دهد.",
    fields=[F("fields", "فیلدها", "keyvalue", required=True, default=[],
              help="کلیدها: first_name، last_name، username یا هر نام دلخواه")],
    outputs=[O("user", "کاربر", "object")], keywords="profile پروفایل نام کاربر")

add("user_tags", "data", "برچسب‌های کاربر", "tag",
    "برچسب‌ها را به کاربر اضافه، حذف یا جایگزین می‌کند.",
    fields=[F("action", "عملیات", "select", required=True, default="add",
              options=[{"value": "add", "label": "افزودن"}, {"value": "remove", "label": "حذف"},
                       {"value": "set", "label": "جایگزینی همه"}, {"value": "clear", "label": "پاک کردن همه"}]),
            F("tags", "برچسب‌ها (با ویرگول)", "text", default="", placeholder="vip, خریدار")],
    outputs=[O("tags", "برچسب‌ها", "list")], keywords="tag tags برچسب")

add("user_status", "data", "وضعیت کاربر", "activity",
    "وضعیت کاربر (مثل active، vip، inactive) را می‌خواند یا تنظیم می‌کند.",
    fields=[F("action", "عملیات", "select", default="set",
              options=[{"value": "get", "label": "خواندن"}, {"value": "set", "label": "تنظیم"}]),
            F("status", "وضعیت", "select", default="active", show_if={"action": "set"},
              options=[{"value": "active", "label": "فعال"}, {"value": "vip", "label": "ویژه"},
                       {"value": "inactive", "label": "غیرفعال"}, {"value": "pending", "label": "در انتظار"}])],
    outputs=[O("status", "وضعیت", "text")], keywords="status وضعیت کاربر")

add("user_state", "data", "حالت کاربر (User State)", "bookmark",
    "مقادیر وضعیت دلخواه برای هر کاربر را ذخیره یا خوانده می‌کند (مثلاً مرحله گفتگو).",
    fields=[F("action", "عملیات", "select", default="get",
              options=[{"value": "get", "label": "خواندن"}, {"value": "set", "label": "ذخیره"}]),
            F("key", "نام حالت", "text", required=True, placeholder="مثلاً stage"),
            F("value", "مقدار", "text", default="", show_if={"action": "set"}),
            F("user_id", "شناسه کاربر (خالی = فرستنده)", "text", default="", advanced=True)],
    outputs=[O("value", "مقدار", "any")], keywords="state وضعیت حالت")

add("admin_check", "data", "بررسی ادمین بودن", "shield-check",
    "بررسی می‌کند کاربر جزو ادمین‌های ربات یا شناسه‌های مجاز است.",
    fields=[F("user_id", "شناسه کاربر (خالی = فرستنده)", "text", default="", advanced=True),
            F("extra_admin_ids", "شناسه‌های ادمین اضافه (با ویرگول)", "text", default="", advanced=True)],
    outputs=[O("is_admin", "ادمین است", "boolean")], keywords="admin ادمین مجوز")

add("block_user", "data", "مسدود کردن کاربر", "ban",
    "کاربر را در ربات مسدود می‌کند تا اجراهای بعدی او متوقف شود.",
    fields=[F("user_id", "شناسه کاربر (خالی = فرستنده)", "text", default="", advanced=True)],
    outputs=[O("ok", "موفق", "boolean")],
    requires="ربات فقط تا زمانی می‌تواند به کاربر پیام دهد که کاربر قبلاً ربات را استارت کرده باشد.",
    keywords="block مسدود بن")

add("unblock_user", "data", "رفع مسدودی کاربر", "unlock",
    "مسدودی کاربر را برمی‌دارد.",
    fields=[F("user_id", "شناسه کاربر (خالی = فرستنده)", "text", default="", advanced=True)],
    outputs=[O("ok", "موفق", "boolean")], keywords="unblock رفع مسدودی")

add("get_variable", "data", "خواندن متغیر", "variable",
    "مقدار یک متغیر را از حوزه انتخاب‌شده می‌خواند.",
    fields=[F("name", "نام متغیر", "variable", required=True, placeholder="مثلاً score"),
            F("scope", "حوزه", "select", default="user", options=SCOPE_OPTIONS)],
    outputs=[O("value", "مقدار", "any")], keywords="variable متغیر خواندن")

add("set_variable", "data", "تنظیم متغیر", "save",
    "یک متغیر را در حوزه انتخاب‌شده تنظیم می‌کند.",
    fields=[F("name", "نام متغیر", "text", required=True, placeholder="مثلاً score"),
            F("scope", "حوزه", "select", default="user", options=SCOPE_OPTIONS),
            F("value", "مقدار", "textarea", default="", placeholder="مقدار یا {{...}}")],
    outputs=[O("value", "مقدار", "any")], keywords="variable متغیر تنظیم ذخیره")

add("update_variable", "data", "به‌روزرسانی متغیر", "refresh-cw",
    "مقدار فعلی متغیر را تغییر می‌دهد: جمع، تفریق، ضرب، الحاق متن یا معکوس کردن.",
    fields=[F("name", "نام متغیر", "text", required=True),
            F("scope", "حوزه", "select", default="user", options=SCOPE_OPTIONS),
            F("operation", "عملیات", "select", default="add",
              options=[{"value": "add", "label": "افزودن عدد"}, {"value": "subtract", "label": "کم کردن عدد"},
                       {"value": "multiply", "label": "ضرب در عدد"}, {"value": "append", "label": "الحاق متن"},
                       {"value": "prepend", "label": "افزودن متن به اول"}, {"value": "toggle", "label": "معکوس کردن (درست/نادرست)"}]),
            F("value", "مقدار", "text", default="1")],
    outputs=[O("value", "مقدار جدید", "any")], keywords="variable update افزایش متغیر")

add("list_ops", "data", "عملیات فهرست", "list",
    "روی فهرست‌ها کار می‌کند: طول، آیتم، اولین/آخرین، شامل، اتصال، جداسازی، یکتاسازی، مرتب‌سازی.",
    fields=[F("action", "عملیات", "select", required=True, default="length",
              options=[{"value": "length", "label": "طول فهرست"}, {"value": "get", "label": "آیتم با اندیس"},
                       {"value": "first", "label": "اولین آیتم"}, {"value": "last", "label": "آخرین آیتم"},
                       {"value": "contains", "label": "شامل مقدار"}, {"value": "join", "label": "تبدیل به متن"},
                       {"value": "split", "label": "تبدیل متن به فهرست"}, {"value": "unique", "label": "حذف تکراری‌ها"},
                       {"value": "sort", "label": "مرتب‌سازی"}, {"value": "slice", "label": "برش"}]),
            F("list", "فهرست یا متن", "textarea", required=True, default=""),
            F("index", "اندیس / شمار", "number", default=0, advanced=True),
            F("value", "مقدار مقایسه", "text", default="", advanced=True),
            F("separator", "جداکننده", "text", default=",", advanced=True)],
    outputs=[O("result", "نتیجه", "any"), O("length", "طول", "number")],
    advanced=True, keywords="list فهرست لیست")

add("object_ops", "data", "عملیات شیء (Object)", "braces",
    "روی اشیاء JSON کار می‌کند: خواندن کلید، فهرست کلیدها/مقادیر، بررسی وجود، ادغام یا تغییر.",
    fields=[F("action", "عملیات", "select", required=True, default="get",
              options=[{"value": "get", "label": "خواندن کلید"}, {"value": "keys", "label": "کلیدها"},
                       {"value": "values", "label": "مقادیر"}, {"value": "has", "label": "بررسی وجود کلید"},
                       {"value": "merge", "label": "ادغام"}, {"value": "set", "label": "تنظیم کلید"},
                       {"value": "delete", "label": "حذف کلید"}]),
            F("object", "شیء", "textarea", required=True, default="{}"),
            F("key", "کلید", "text", default="", advanced=True),
            F("value", "مقدار", "text", default="", advanced=True),
            F("extra", "شیء دوم (برای ادغام)", "textarea", default="{}", advanced=True)],
    outputs=[O("result", "نتیجه", "any"), O("exists", "وجود دارد", "boolean")],
    advanced=True, keywords="object شیء آبجکت json")
# ======================= E. User Interaction =======================
add("reply_keyboard", "interaction", "کیبورد پایین صفحه", "grid",
    "پیام را با دکمه‌های متنی زیر کادر ورودی می‌فرستد. سپس با «انتظار ورودی» پاسخ را بگیرید.",
    fields=[F("text", "متن پیام", "textarea", required=True),
            F("buttons", "دکمه‌ها (هر ردیف یک فهرست)", "keyboard", required=True, default=[["گزینه ۱", "گزینه ۲"]]),
            F("resize", "اندازه خودکار کیبورد", "boolean", default=True, advanced=True),
            F("one_time", "مخفی شدن پس از انتخاب", "boolean", default=False, advanced=True)],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="keyboard reply کیبورد دکمه")

add("inline_keyboard", "interaction", "کیبورد شیشه‌ای (Inline)", "layout-grid",
    "پیام را با دکمه‌های شیشه‌ای زیر آن می‌فرستد؛ دکمه‌ها کال‌بک یا لینک هستند.",
    fields=[F("text", "متن پیام", "textarea", required=True), _buttons(), _parse_mode()],
    inputs=[I("text", "متن", "text")],
    outputs=[O("message_id", "شناسه پیام", "number")], keywords="inline keyboard دکمه شیشه‌ای")

add("input_text", "interaction", "گرفتن متن از کاربر", "text-cursor-input",
    "پیام درخواست را می‌فرستد و منتظر متن پاسخ کاربر می‌ماند؛ اعتبارسنجی اختیاری دارد.",
    fields=[F("prompt", "پیام درخواست", "textarea", required=True),
            F("save_var", "ذخیره پاسخ در متغیر کاربر", "text", default="", placeholder="مثلاً name؛ خالی = ذخیره نشود"),
            F("regex", "الگوی اعتبارسنجی (Regex)", "text", default="", advanced=True, placeholder="مثلاً ^[0-9]{10}$"),
            F("error_message", "پیام خطای ورودی", "text", default="ورودی نامعتبر است. دوباره تلاش کنید.", advanced=True),
            F("max_length", "حداکثر طول", "number", default=0, min=0, advanced=True)],
    outputs=[O("text", "متن پاسخ", "text"), O("value", "مقدار", "text")],
    keywords="input text ورودی متن گرفتن")

add("input_number", "interaction", "گرفتن عدد از کاربر", "hash",
    "عدد را با حداقل/حداکثر اختیاری می‌گیرد و تا ورود عدد درست صبر می‌کند.",
    fields=[F("prompt", "پیام درخواست", "textarea", required=True),
            F("save_var", "ذخیره پاسخ در متغیر کاربر", "text", default="", placeholder="مثلاً age"),
            F("integer", "فقط عدد صحیح", "boolean", default=True),
            F("min", "حداقل مقدار", "number", default=None, advanced=True),
            F("max", "حداکثر مقدار", "number", default=None, advanced=True),
            F("error_message", "پیام خطای ورودی", "text", default="لطفاً یک عدد معتبر وارد کنید.", advanced=True)],
    outputs=[O("value", "عدد", "number"), O("text", "متن", "text")],
    keywords="input number عدد ورودی")

add("input_file", "interaction", "گرفتن فایل از کاربر", "paperclip",
    "منتظر فرستادن عکس، فایل، ویدیو یا صدا از طرف کاربر می‌ماند.",
    fields=[F("prompt", "پیام درخواست", "textarea", required=True),
            F("accept", "نوع فایل", "select", default="any",
              options=[{"value": "any", "label": "هر نوع فایل"}, {"value": "photo", "label": "عکس"},
                       {"value": "document", "label": "سند"}, {"value": "video", "label": "ویدیو"},
                       {"value": "audio", "label": "صدا"}]),
            F("error_message", "پیام خطای ورودی", "text", default="فایل ارسالی قابل قبول نیست.", advanced=True)],
    outputs=[O("file_id", "شناسه فایل", "text"), O("file_type", "نوع فایل", "text"),
             O("file_name", "نام فایل", "text"), O("caption", "توضیح", "text")],
    keywords="input file فایل عکس سند گرفتن")

add("form", "interaction", "فرم چندمرحله‌ای", "clipboard-list",
    "فیلدها را یکی‌یکی از کاربر می‌پرسد و در پایان یک شیء داده تحویل می‌دهد.",
    fields=[F("prompt", "پیام مقدمه (اختیاری)", "textarea", default=""),
            F("fields", "فیلدهای فرم", "form_fields", required=True, default=[],
              help="برای هر فیلد کلید، عنوان، نوع و اجباری بودن را تعیین کنید.")],
    outputs=[O("data", "داده‌های فرم", "object")],
    keywords="form فرم نظرسنجی")

add("confirmation", "interaction", "تایید گرفتن", "check-square",
    "پیام را با دکمه‌های بله/خیر می‌فرستد و منتظر انتخاب کاربر می‌ماند.",
    fields=[F("prompt", "سوال", "textarea", required=True),
            F("yes_text", "متن دکمه بله", "text", default="بله", advanced=True),
            F("no_text", "متن دکمه خیر", "text", default="خیر", advanced=True)],
    outputs=[O("confirmed", "تایید شد", "boolean"), O("answer", "پاسخ", "text")],
    keywords="confirm confirmation تایید بله خیر")

add("selection", "interaction", "انتخاب از گزینه‌ها", "list-checks",
    "چند گزینه را نشان می‌دهد و انتخاب کاربر (متن یا مقدار فنی) را برمی‌گرداند.",
    fields=[F("prompt", "سوال", "textarea", required=True),
            F("options", "گزینه‌ها", "options", required=True, default=[],
              help="برچسب = متنی که کاربر می‌بیند، مقدار = داده داخلی"),
            F("mode", "نحوه نمایش", "select", default="inline",
              options=[{"value": "inline", "label": "دکمه شیشه‌ای"}, {"value": "reply", "label": "کیبورد پایین"}]),
            F("save_var", "ذخیره انتخاب در متغیر کاربر", "text", default="", placeholder="مثلاً plan"),
            F("branch", "خروجی جدا برای هر گزینه", "boolean", default=False,
              help="با روشن بودن، هر دکمه خروجی اجرای مستقل می‌گیرد (opt:۱، opt:۲، ...).")],
    outputs=[O("value", "مقدار انتخاب", "text"), O("label", "برچسب انتخاب", "text")],
    keywords="selection select انتخاب گزینه منو")

# ======================= F. Integrations & Advanced =======================
add("http_request", "integration", "درخواست HTTP / External API", "globe",
    "به یک API بیرونی درخواست می‌فرستد. آدرس‌های داخلی/خصوصی به‌صورت پیش‌فرض مسدودند.",
    fields=[F("method", "متد", "select", required=True, default="GET",
              options=[{"value": v, "label": v} for v in ("GET", "POST", "PUT", "PATCH", "DELETE")]),
            F("url", "آدرس URL", "variable", required=True, placeholder="https://api.example.com/items"),
            F("query", "پارامترهای Query", "keyvalue", default=[], advanced=True),
            F("headers", "هدرها", "keyvalue", default=[], advanced=True),
            F("body_type", "نوع بدنه", "select", default="none", advanced=True,
              options=[{"value": "none", "label": "بدون بدنه"}, {"value": "json", "label": "JSON"},
                       {"value": "form", "label": "Form"}, {"value": "text", "label": "متن خام"}]),
            F("body", "بدنه درخواست", "textarea", default="", advanced=True),
            F("save_var", "ذخیره پاسخ در متغیر کاربر", "text", default="", placeholder="مثلاً price"),
            F("timeout", "مهلت (ثانیه)", "number", default=15, min=1, max=60, advanced=True)],
    inputs=[I("url", "آدرس", "text"), I("body", "بدنه", "text")],
    outputs=[O("status", "کد وضعیت", "number"), O("ok", "موفق", "boolean"),
             O("json", "پاسخ JSON", "any"), O("text", "متن پاسخ", "text")],
    requires="آدرس‌های شبکه داخلی مسدود هستند؛ خطای شبکه یا پاسخ ناموفق را با مسیر خطا مدیریت کنید.",
    keywords="http api external درخواست وب سرویس")

add("json_select", "integration", "خواندن از JSON", "braces",
    "یک مقدار را از متن JSON یا شیء با مسیر نقطه‌ای مثل data.items.0.name بیرون می‌کشد.",
    fields=[F("source", "متن JSON یا متغیر", "textarea", required=True, default="{{out.n1.body}}"),
            F("path", "مسیر", "text", required=True, default="", placeholder="data.items.0.name"),
            F("default", "مقدار پیش‌فرض", "text", default="", advanced=True)],
    outputs=[O("value", "مقدار", "any"), O("found", "پیدا شد", "boolean")],
    advanced=True, keywords="json parser مسیر خواندن")

add("ai_request", "integration", "درخواست به هوش مصنوعی", "sparkles",
    "یک درخواست متنی به سرویس هوش مصنوعی سازگار با OpenAI می‌فرستد و پاسخ را برمی‌گرداند.",
    fields=[F("prompt", "درخواست (Prompt)", "textarea", required=True, placeholder="متن کاربر را خلاصه کن:\n{{out.n2.text}}"),
            F("system", "دستور سیستمی", "textarea", default="تو یک دستیار مفید هستی. پاسخ کوتاه و دقیق بده.", advanced=True),
            F("json_mode", "پاسخ به‌صورت JSON", "boolean", default=False, advanced=True),
            F("temperature", "خلاقیت (0 تا 2)", "number", default=0.7, min=0, max=2, advanced=True),
            F("max_tokens", "حداکثر طول پاسخ", "number", default=800, min=16, max=4000, advanced=True)],
    outputs=[O("text", "متن پاسخ", "text"), O("json", "پاسخ JSON", "any")],
    requires="نیاز به تنظیم AI_BASE_URL، AI_API_KEY و AI_MODEL در متغیرهای محیطی سرور دارد؛ در غیر این صورت به مسیر خطا می‌رود.",
    keywords="ai هوش مصنوعی chatgpt llm")

add("date_time", "integration", "تاریخ و ساعت", "calendar",
    "زمان فعلی را می‌دهد، متن تاریخ را قالب‌بندی می‌کند یا مقدار زمانی اضافه می‌کند.",
    fields=[F("operation", "عملیات", "select", default="now",
              options=[{"value": "now", "label": "همین حالا"}, {"value": "format", "label": "قالب‌بندی مقدار"},
                       {"value": "add", "label": "افزودن مدت به زمان"}]),
            F("value", "مقدار تاریخ", "text", default="", show_if={"operation": ["format", "add"]},
              placeholder="2026-12-26 10:30 یا {{vars.run_time}}"),
            F("format", "قالب خروجی", "text", default="YYYY-MM-DD HH:mm", advanced=True,
              help="YYYY سال، MM ماه، DD روز، HH ساعت، mm دقیقه"),
            F("amount", "مقدار", "number", default=0, show_if={"operation": "add"}),
            F("unit", "واحد", "select", default="days", show_if={"operation": "add"},
              options=[{"value": "minutes", "label": "دقیقه"}, {"value": "hours", "label": "ساعت"},
                       {"value": "days", "label": "روز"}])],
    outputs=[O("text", "متن تاریخ", "text"), O("iso", "ISO", "date"), O("timestamp", "ثانیه", "number")],
    keywords="date time تاریخ ساعت زمان")

add("format_date", "integration", "قالب‌بندی تاریخ", "calendar-clock",
    "متن یا مقدار تاریخ را به قالب خوانا تبدیل می‌کند.",
    fields=[F("value", "مقدار تاریخ", "text", required=True, placeholder="{{vars.run_time}}"),
            F("format", "قالب خروجی", "text", default="YYYY-MM-DD", help="YYYY-MM-DD HH:mm")],
    outputs=[O("text", "متن تاریخ", "text"), O("iso", "ISO", "date"), O("timestamp", "ثانیه", "number")],
    keywords="format date تاریخ قالب")

add("schedule_task", "integration", "زمان‌بندی ادامه کار", "calendar-plus",
    "ادامه گردش‌کار را برای زمانی در آینده ذخیره می‌کند؛ بعداً با «لغو کار زمان‌بندی‌شده» قابل لغو است.",
    fields=[F("task_name", "نام یکتای کار", "text", required=True, placeholder="یادآور-{{user.id}}"),
            F("mode", "نوع زمان", "select", default="delay",
              options=[{"value": "delay", "label": "بعد از مدت مشخص"}, {"value": "at", "label": "در تاریخ و ساعت مشخص"}]),
            F("delay_minutes", "بعد از چند دقیقه", "number", default=60, min=1, show_if={"mode": "delay"}),
            F("run_at", "زمان اجرا", "text", default="", show_if={"mode": "at"}, placeholder="2026-12-31 09:00 (UTC)")],
    outputs=[O("resume_at", "زمان ادامه", "date")], advanced=True,
    requires="زمان بر اساس UTC است؛ Worker باید فعال باشد.", keywords="schedule task زمانبندی یاداور")

add("cancel_task", "integration", "لغو کار زمان‌بندی‌شده", "calendar-x",
    "یک کار زمان‌بندی‌شده (با نام یکتا) را قبل از اجرا لغو می‌کند.",
    fields=[F("task_name", "نام کار", "text", required=True, placeholder="یادآور-{{user.id}}")],
    outputs=[O("cancelled", "لغو شد", "boolean")], advanced=True, keywords="cancel schedule لغو زمانبندی")

# ======================= G. Time, Notifications & Admin =======================
add("custom_module", "integration", "ماژول سفارشی", "package",
    "یک زیرگردش‌کار قابل استفاده مجدد را مثل یک تابع صدا می‌زند؛ بدون کد و فقط از بلوک‌های مجاز.",
    fields=[F("subflow", "زیرگردش‌کار", "subflow", required=True, default=""),
            F("args", "پارامترها", "keyvalue", default=[], advanced=True)],
    outputs=[O("result", "نتیجه", "any")], advanced=True,
    requires="فقط زیرگردش‌کار ساخته‌شده از بلوک‌های همین کتابخانه اجرا می‌شود؛ کد دلخواه پذیرفته نمی‌شود.",
    keywords="custom module ماژول سفارشی")

add("notify_admin", "admin", "اعلان به ادمین", "bell",
    "پیام را برای ادمین‌های پروژه (ADMIN_IDS سرور و ادمین‌های ربات) می‌فرستد.",
    fields=[F("text", "متن اعلان", "textarea", required=True),
            _buttons(),
            F("admin_ids", "شناسه‌های اضافه (با ویرگول)", "text", default="", advanced=True)],
    outputs=[O("ok", "موفق", "boolean"), O("count", "تعداد ارسال", "number")],
    keywords="notify admin اعلان ادمین")

add("broadcast", "admin", "ارسال همگانی", "megaphone",
    "پیام را با محدودیت نرخ برای کاربران ربات می‌فرستد.",
    fields=[F("text", "متن پیام", "textarea", required=True), _buttons(), _parse_mode(),
            F("target", "مخاطبان", "select", default="all",
              options=[{"value": "all", "label": "همه کاربران"}, {"value": "active", "label": "کاربران فعال"},
                       {"value": "tagged", "label": "کاربران با برچسب"}]),
            F("tag", "برچسب", "text", default="", show_if={"target": "tagged"}),
            F("max_recipients", "حداکثر گیرنده", "number", default=500, min=1, max=5000, advanced=True)],
    outputs=[O("sent", "ارسال‌شده", "number"), O("failed", "ناموفق", "number")],
    requires="فقط کاربرانی که ربات را استارت کرده‌اند پیام می‌گیرند؛ ارسال با فاصله زمانی و سقف انجام می‌شود.",
    keywords="broadcast ارسال همگانی پیام گروهی")

add("activity_log", "admin", "ثبت در گزارش فعالیت", "file-text",
    "یک رویداد را در گزارش فعالیت پروژه ثبت می‌کند.",
    fields=[F("message", "متن گزارش", "textarea", required=True),
            F("level", "سطح", "select", default="info",
              options=[{"value": "info", "label": "اطلاع"}, {"value": "warn", "label": "هشدار"},
                       {"value": "error", "label": "خطا"}])],
    outputs=[O("ok", "موفق", "boolean")], keywords="log activity گزارش")

add("error_notify", "admin", "اعلان خطا", "siren",
    "خطای اجرا را به ادمین‌ها اطلاع می‌دهد. در مسیر خطا یا بلوک Error Route استفاده کنید.",
    fields=[F("text", "متن (اختیاری)", "textarea", default="",
              help="خالی = متن خودکار از {{vars.error.message}}")],
    outputs=[O("ok", "موفق", "boolean")], keywords="error notify خطا اعلان")

add("execution_summary", "admin", "خلاصه اجرا", "bar-chart",
    "خلاصه‌ای از گام‌ها، بلوک‌های اجراشده و خطاها را برای ادمین یا چت مشخص می‌فرستد.",
    fields=[_chat_id("خالی = ارسال به ادمین‌ها"), F("include_vars", "نمایش متغیرهای اجرا", "boolean", default=False, advanced=True)],
    outputs=[O("ok", "موفق", "boolean")], advanced=True, keywords="summary summary خلاصه گزارش")

add("admin_action", "admin", "مدیریت ادمین‌ها", "user-shield",
    "یک کاربر را ادمین ربات می‌کند یا دسترسی ادمین را از او می‌گیرد.",
    fields=[F("action", "عملیات", "select", default="add_admin",
              options=[{"value": "add_admin", "label": "افزودن ادمین"}, {"value": "remove_admin", "label": "حذف ادمین"}]),
            F("user_id", "شناسه کاربر", "text", required=True)],
    outputs=[O("ok", "موفق", "boolean")], advanced=True, keywords="admin action ادمین مدیریت")

# ======================= خروجی‌های کاتالوگ =======================
NODES = {s.type: s for s in SPECS}
CATALOG = {
    "schema_version": SCHEMA_VERSION,
    "categories": CATEGORIES,
    "nodes": [s.to_dict() for s in SPECS],
}


def get_spec(typ):
    return NODES.get(typ)


def all_types():
    return list(NODES.keys())


def entry_types():
    return [s.type for s in SPECS if s.entry]


def defaults_for(typ):
    spec = NODES.get(typ)
    return spec.defaults() if spec else {}


def public_catalog():
    return CATALOG

