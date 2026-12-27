# 00 — AI READ THIS FIRST

این فایل نقشه سریع پروژه **Telegram Bot Studio** است. قبل از هر تغییری، همین فایل را بخوانید تا بدانید هر قابلیت کجا زندگی می‌کند.

- محصول: استودیوی بصری ساخت ربات تلگرام به‌صورت **Mini App** (React + TypeScript) با بک‌اند **FastAPI**، دیتابیس **PostgreSQL/SQLite**، صف/وضعیت **Redis/صف دیتابیسی** و **Worker مستقل** برای اجرای واقعی ربات‌ها.
- ساختار: **Flat Root** — همه فایل‌های سورس مستقیماً در ریشه مخزن‌اند؛ پوشه `src/` وجود ندارد. خروجی بیلد فرانت در `static/` ساخته می‌شود و توسط FastAPI سرو می‌شود.
- اصل طلایی: **UI هیچ منطق اجرایی ربات ندارد.** شبیه‌ساز و Runtime هر دو از `engine.py` + `node_executors.py` + `node_registry.py` استفاده می‌کنند. هر بلوک در کاتالوگ باید Schema، فرم تنظیمات، ورودی/خروجی تایپ‌دار، اعتبارسنجی، Executor و رفتار خطای واقعی داشته باشد.

---

## 1) File Map

### بک‌اند (Python / FastAPI)

| فایل | مسئولیت |
|---|---|
| `app.py` | نقطه ورود FastAPI: همه مسیرهای `/api/*`، وب‌هوک‌های تلگرام و ورودی، lifespan (init db، Worker داخلی در توسعه)، mount کردن `static/` با fallback به صفحه راهنما. |
| `config.py` | خواندن `.env` با `setdefault`، `missing_env()` برای Production، سقف‌ها (MAX_PROJECTS/MAX_NODES/MAX_VERSIONS/...). |
| `models.py` | مدل‌های SQLAlchemy: User, Project (=Mini App), Bot, Version, AiProposal, DataTable/DataRecord (JSON در SQLite)، TableSchema، Log، Job. |
| `db.py` | موتور SQLAlchemy، `init()`، Session؛ اگر `DATABASE_URL` نباشد SQLite موقت `studio_dev.db`. |
| `node_schemas.py` | تعریف انواع فیلدها و ساخت اسکیمای نودها (types: text, textarea, number, boolean, select, variable, json, keyvalue, conditions, buttons, options, form_fields, keyboard, table, subflow). |
| `node_registry.py` | **منبع یگانه کاتالوگ**: `SPECS`، `NODES`، `CATEGORIES`، `public_catalog()`. ۷۷ نوع بلوک در ۷ دسته. |
| `node_executors.py` | `NODE_EXECUTORS` و `execute_node`؛ همه ۷۷ بلوک اجرای واقعی دارند (از جمله `_safe_url` برای جلوگیری از SSRF، `send_invoice`، `broadcast` با محدودیت نرخ، `ai_request`، `json_select`، زمان‌بندی، حلقه، زیرگردش‌کار، متغیرها، داده‌ها). |
| `expr.py` | موتور عبارت‌ها و قالب‌ها: `{{user.*}}`, `{{vars.*}}`, `{{user_vars.*}}`, `{{workflow.*}}`, `{{global.*}}`, `{{out.<node>.<out>}}`, `{{input}}`, `{{error}}`؛ مقایسه/شرط. |
| `engine.py` | موتور اجرای مشترک: `run_workflow`, `FlowContext`, `PauseFlow`, `StopFlow`, `JumpTo`, `ReturnFrom`, `RunResult`؛ پشتیبانی مکث/ادامه، حلقه، زیرگردش‌کار، مسیر خطا، retry/timeout سیاست نود. |
| `validator.py` | اعتبارسنجی گردش‌کار: ساختار، نودهاییتیم/نامعتبر، فیلدهای الزامی، اتصالات، دسترس‌پذیری از تریگرها، متغیرها، جدول‌ها، حلقه/زیرگردش‌کار. خروجی `{ok, errors, warnings, summary}`. |
| `editor.py` | ویرایش ساختاری گردش‌کار: `normalize_workflow`, `new_workflow`, `add_node`, `update_node`, `remove_nodes`, `add_edge`, `remove_edge`, `apply_operations`, `diff_workflows`. |
| `templates.py` | ۵ قالب آماده: `welcome`, `support`, `shop`, `feedback`, `reminder` + بوم خالی. |
| `studio.py` | لایه سرویس: احراز هویت `verify_init_data` (HMAC تلگرام) و `resolve_user`، CRUD پروژه با بررسی مالکیت، Data Studio (records/tables/logs). خطاها: `StudioError`, `NotFound`, `Denied`, `AuthError`. |
| `tg.py` | کلاینت Bot API با httpx: `call`, `set_webhook`, `delete_webhook`, `send_message`, `edit_message`, `answer_callback_query`, `set_my_commands`, `get_me`, `send_invoice` و ... . |
| `jobs.py` | صف: اگر `REDIS_URL` باشد Redis، وگرنه صف دیتابیسی (`Job`). `enqueue`, `dequeue`, `finish`. |
| `simulator.py` | `SimIO`, `simulate`, `resume_sim`, `reset_sim`, `build_event`: اجرای گردش‌کار در حافظه با موتور واقعی، بدون ارسال پیام واقعی. |
| `runtime.py` | `LiveIO` و اجرای واقعی: `process_update` (ضدتکرار Update)، `resume_run`, `run_scheduled`, `run_webhook`, `process_schedules`, `sync_schedules`, `live_test`, `process_job`. |
| `publisher.py` | `connect_bot` (اعتبارسنجی توکن با getMe، رمزنگاری با SECRET_KEY)، `publish` (ساخت Version ثابت + setWebhook با secret_token + setMyCommands + همگام‌سازی زمان‌بندی‌ها)، `stop_bot`, `disconnect_bot`, `bot_status`. |
| `rollback.py` | `list_versions` و `rollback` به نسخه قبلی (Webhook و active_version دوباره تنظیم می‌شوند). |
| `ai_planner.py` | لایه OpenAI-compatible (`/chat/completions`): `chat_completion`, `build_plan_messages`, `parse_plan_json`, `normalize_plan`, `plan`, `require_ai`, `ai_configured`. عملیات مجاز: add_node, update_node, remove_node, add_edge, remove_edge, add_var, add_table, remove_var. |
| `ai_copilot.py` | `propose` (ساخت Proposal و diff و اعتبارسنجی)، `apply_proposal` (با کلید `base_updated_at` ضد تغییر هم‌زمان)، `reject_proposal`, `list_proposals`. |
| `worker.py` | Worker مستقل: `process_due_once`, `loop_forever`؛ صف Jobها + `runtime.process_schedules()`. |
| `test_all.py` | تست‌های یکپارچه (۲۰ تست) با SQLite + FakeBot + AI تقلبی. |

### فرانت‌اند (React + TypeScript + Vite)

| فایل | مسئولیت |
|---|---|
| `main.tsx` | رندر React و ایمپورت `styles.css`. |
| `App.tsx` | وضعیت کل استودیو: بارگذاری پروژه/کاتالوگ/قالب‌ها، Undo/Redo (history)، ذخیره خودکار debounce، اعتبارسنجی زنده، افزودن/جابه‌جایی/حذف/کپی نود، اتصال یال‌ها با قواعد اعتبار، شبیه‌ساز، میان‌برها، ناوبری موبایل، مودال‌ها. |
| `types.ts` | تایپ‌های مشترک (Workflow, WFNode, WFEdge, Validation, SimResult, ProposalResult, Diff, ...). |
| `api.ts` | `initTelegram()` و کلاینت `api` با هدر `X-Telegram-Init-Data` (یا `X-Dev-User` در توسعه). |
| `Canvas.tsx` | بوم سفارشی: pan/zoom/pinch، درگ نودها (تک و چندتایی)، کشیدن اتصال بین پورت‌ها، یال‌های SVG بزیه (اجرا آبی، شرط بنفش، داده سبز خط‌چین)، نمایش خطا/هشدار/اجراشده روی نود؛ در موبایل تمرکز خودکار روی بلوک شروع با بزرگ‌نمایی خوانا، دکمه «شروع» و لمس نود = باز شدن تنظیمات. |
| `Library.tsx` | کتابخانه ۷۷ بلوک با جست‌وجو، دسته‌بندی، فیلتر حالت ساده/حرفه‌ای، drag&drop و کلیک برای افزودن؛ در موبایل چیپ‌های افقی دسته‌بندی. |
| `Inspector.tsx` | بازرسی: ویرایش عنوان/تنظیمات همه انواع فیلد، انتخابگر متغیر `ƒx`، تعریف متغیرهای پروژه، تنظیمات پیشرفته (گروه، retry/timeout)، مدیریت زیرگردش‌کارها، نمایش خطاهای نود. |
| `Toolbar.tsx` | نوار بالا: در دسکتاپ نام پروژه، وضعیت ذخیره، Undo/Redo، حالت ساده/حرفه‌ای، باز کردن پنل‌ها، تست زنده، انتشار؛ در موبایل نوار جمع‌وجور (لوگو، نام پروژه، نقطه ذخیره، دکمه انتشار، دکمه «بیشتر»). |
| `Panels.tsx` | داک پایین: شبیه‌ساز/پیش‌نمایش گفتگو (حباب‌ها، دکمه‌های شیشه‌ای کلیک‌پذیر، پاسخ به انتظار، در موبایل چیپ‌های سناریوی آماده از روی تریگرهای واقعی و کنترل‌های «رویداد دلخواه»)، عیب‌یابی، نسخه‌ها، گزارش‌ها، و شیت موبایل `MoreSheet` (دسترسی به داده‌ها/نسخه‌ها/گزارش‌ها/عیب‌یابی/تست زنده/پروژه‌ها/انتشار/تاریخچه/حالت ویرایش). |
| `DataStudio.tsx` | مدیریت جدول‌ها (ساخت/ویرایش اسکیما) و رکوردها (ایجاد/ویرایش/حذف/جست‌وجو/مرتب‌سازی/صفحه‌بندی). |
| `Copilot.tsx` | چت Copilot با حالت‌های ساخت/اصلاح/توضیح/رفع خطا، نمایش Diff، تأیید یا رد پیشنهاد. |
| `modals.tsx` | مودال‌های پروژه‌ها و قالب‌ها، انتشار/اتصال توکن/نسخه‌ها/بازگشت، تست زنده، زیرگردش‌کارها. |
| `ui.tsx` | `Modal`, `CopyButton`, `Spinner`. |
| `icons.tsx` | آیکون‌های SVG داخلی (بدون وابستگی بیرونی). |
| `styles.css` | تم تیره زغالی + آبی، RTL فارسی، دسکتاپ سه‌ستونه + داک پایین؛ موبایل ≤۱۰۸۰px با نوار بالا جمع‌وجور، شیت‌های پایین با دستگیره و بک‌دراپ، داک پایین شیشه‌ای، HUD وضعیت روی بوم و رعایت safe-area. |
| `index.html`, `vite.config.ts`, `tsconfig.json`, `package.json` | پیکربندی Vite (خروجی `static/`، پروکسی `/api` در dev). |

### استقرار و مستندات

- `requirements.txt`، `package.json`، `package-lock.json`
- `.env.example`، `render.yaml` (سرویس Web + سرویس Worker)، `.gitignore`
- `README.md` (راهنمای فارسی اجرا و استقرار)

---

## 2) Quick Routing — «می‌خواهم X را عوض کنم»

| نیاز | فایل‌ها |
|---|---|
| افزودن/تغییر یک نوع بلوک | `node_registry.py` (schema، فیلدها، پورت‌ها) → `node_executors.py` (اجرا) → `validator.py` (اگر قاعده خاصی لازم است) → تست در `test_all.py`. UI خودکار از کاتالوگ می‌سازد. |
| تغییر رفتار موتور اجرا (پرش، حلقه، مکث) | `engine.py` + `node_executors.py`؛ مطمئن شوید شبیه‌ساز و Runtime هر دو از همان مسیر استفاده می‌کنند. |
| تغییر ساختار Workflow JSON | `editor.normalize_workflow` + `types.ts` + `validator.py` + `engine.py`. |
| افزودن API جدید | `studio.py`/`runtime.py` → route در `app.py` → متد در `api.ts` → تایپ در `types.ts`. |
| تغییر ظاهر/تم | `styles.css` (متغیرهای CSS در `:root`)، آیکون‌ها در `icons.tsx`. |
| تغییر بوم (درگ، زوم، یال) | `Canvas.tsx` (هندسه پورت‌ها: `NODE_W=236`, `HEADER=46`, `TOP=22`, `ROW=24`). |
| تغییر فرم تنظیمات نود | `Inspector.tsx` (فیلدها از `spec.fields` ساخته می‌شوند؛ نوع جدید فیلد در `node_schemas.py` + `Inspector.tsx`). |
| تغییر Copilot | `ai_planner.py` (پرامپت/عملیات مجاز)، `ai_copilot.py` (Proposal/اعمال)، `Copilot.tsx`. |
| انتشار/بازگشت/توقف ربات | `publisher.py`, `rollback.py`, `modals.tsx` (PublishModal)، `Panels.tsx` (VersionsPanel). |
| پردازش Update تلگرام | `app.py` → `/webhook/telegram/{hid}` → `runtime.process_update` → `jobs` → `worker.py`/inline worker. |
| داده‌های کاربران | `studio.py` (records)، `node_executors.py` (نودهای داده)، `DataStudio.tsx`. |
| استقرار Render | `render.yaml`, `README.md` (بخش استقرار). |

---

## 3) اجرای محلی

```bash
# 1) وابستگی‌های پایتون
python -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2) وابستگی‌های فرانت و بیلد (خروجی در static/)
npm ci
npm run build

# 3) اجرا (توسعه: SQLite + صف داخلی + ورود آزمایشی)
DEV_AUTH=1 .venv/bin/uvicorn app:app --host 0.0.0.0 --port 3000
```

- برنامه: `http://localhost:3000`
- سلامتی: `/api/health` (و `/api/healthz` برای Render)
- توسعه فرانت با HMR: `npm run dev` (Vite روی 5173 با پروکسی `/api` به 8000) یا صرفاً `npm run build` و رفرش.
- تست‌ها: `.venv/bin/python test_all.py` (فایل `test_studio.db` را خودش بازسازی می‌کند؛ خروجی باید `20 passed, 0 failed` باشد).
- تایپ‌چک فرانت: `npm run typecheck`.

### حالت‌های ورود
- **توسعه (`DEV_AUTH=1`)**: هدر `X-Dev-User` (پیش‌فرض `dev`) یا پارامتر `?dev_user=`؛ بدون تلگرام.
- **تلگرام**: هدر `X-Telegram-Init-Data` که طبق الگوریتم رسمی تلگرام (HMAC-SHA256 با کلید مشتق‌شده از `STUDIO_BOT_TOKEN`) بررسی می‌شود.

---

## 4) متغیرهای محیطی

| متغیر | ضروری در Production | توضیح |
|---|---|---|
| `APP_ENV` | – | `production` در Render؛ رفتار سخت‌گیرانه `missing_env()` را فعال می‌کند. |
| `DEBUG` | – | `1` در توسعه. |
| `SECRET_KEY` | ✅ | حداقل ۲۴ نویسه؛ رمزنگاری توکن ربات‌ها و کلید HMAC initData. |
| `DATABASE_URL` | ✅ | `postgresql://...` (در توسعه خالی = SQLite موقت). |
| `REDIS_URL` | ✅ | `redis://...` (در توسعه خالی = صف دیتابیسی). |
| `BASE_URL` | ✅ | آدرس عمومی HTTPS سرویس، مثل `https://my-studio.onrender.com`؛ برای `setWebhook` و آدرس Webhook ورودی. |
| `STUDIO_BOT_TOKEN` | ✅ | توکن رباتی که Mini App را باز می‌کند. |
| `ADMIN_IDS` | – | شناسه‌های عددی ادمین با کاما؛ دریافت اعلان خطا و دسترسی مدیریت. |
| `DEV_AUTH` | – | در Production خاموش. |
| `INLINE_WORKER` | – | در Production `0` (سرویس Worker جدا). |
| `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` / `AI_MAX_TOKENS` | – | فعال‌سازی Copilot و نود AI Request (سازگار با OpenAI). |
| `MAX_PROJECTS`, `MAX_NODES`, `MAX_VERSIONS`, `MAX_BROADCAST` | – | سقف‌های ایمنی. |
| `ALLOW_PRIVATE_HTTP` | – | پیش‌فرض `0`؛ محافظت SSRF برای درخواست HTTP. |

---

## 5) قراردادهای مهم

- **Workflow JSON**: `{version, nodes[{id,type,title,pos,config,policy?,group?}], edges[{id,source,sourceHandle,target,targetHandle,kind}], subflows[], tables[], var_defs[]}`.
- **انواع یال**: `exec` (ادامه)، `conditional` (شاخه شرط/خطا)، `data` (تزریق خروجی نود مبدأ به کلید `targetHandle` در تنظیمات نود مقصد).
- **انتظار برای کاربر**: نودهای Wait با `ctx.resume_input` دوباره از همان نود ادامه می‌یابند. ساختار `resume_input`: `{kind:"message"|"callback"|"file", text, data, message_id, file_id, file_type, file_name}`.
- **حلقه/زیرگردش‌کار**: `JumpTo`/`ReturnFrom` با پشته فراخوانی؛ `ctx.loops` برای شمارنده.
- **شبیه‌ساز**: داده‌ها و وضعیت در حافظه; هیچ پیام واقعی ارسال نمی‌شود. قبل از simulate/resume فرانت ابتدا ذخیره می‌کند چون بک‌اند نسخه ذخیره‌شده را می‌خواند.
- **انتشار**: هر بار انتشار یک `Version` تغییرناپذیر می‌سازد، Webhook را روی `BASE_URL/webhook/telegram/{hid}` با `secret_token` تنظیم می‌کند، دستورات را با `setMyCommands` می‌فرستد و زمان‌بندی‌ها را همگام می‌کند. Rollback نسخه قبلی را دوباره فعال و Webhook را به‌روز می‌کند.
- **ضد تکرار**: Updateهای تلگرام بر اساس `(bot, update_id)` یکتا هستند؛ Update تکراری نادیده گرفته می‌شود.
- **Webhook ورودی پروژه**: `/webhook/in/{pid}/{node_id}` با هدر `X-Webhook-Secret` (یا `?secret=`) که باید با `secret` ذخیره‌شده نود برابر باشد.
- **Copilot**: خروجی AI فقط JSON عملیات مجاز است → `editor.apply_operations` → اعتبارسنجی → ذخیره `AIProposal` → نمایش Diff → اعمال فقط با تأیید کاربر و بررسی `base_updated_at`.

---

## 6) تست‌ها و وضعیت تأیید (صادقانه)

**تأیید شده (اجرا شده):**
- `.venv/bin/python test_all.py` → **۲۰ تست موفق، ۰ ناموفق**:
  - کاتالوگ و رجیستری (هر ۷۷ نوع بلوک executor دارد؛ همه ۵ قالب ۰ خطا دارند).
  - رمزنگاری توکن/کلیدها، صف، احراز هویت initData (HMAC).
  - CRUD پروژه و مالکیت.
  - شبیه‌سازی هر ۵ قالب (از جمله انتظار چندمرحله‌ای، callback، اعتبارسنجی فرم، حلقه ورودی نامعتبر).
  - منطق/حلقه/زیرگردش‌کار/مقایسه/switch/list_ops/object_ops/json_select/date_time.
  - مسیر خطا، تأییدیه، input_file.
  - قواعد validator.
  - API دیتا استودیو.
  - انتشار/Runtime/Rollback با `FakeBot` (بررسی secret وب‌هوک، حذف Update تکراری، `/start`، callback، `/support` با wait و resume، ثبت تیکت، بازگشت به v1، کاربر مسدود، توقف، انتشار مسدود به‌خاطر خطای اعتبارسنجی، قطع اتصال).
  - مکث delay + resume، schedule_task + cancel_task، Webhook ورودی، Copilot (propose/apply/reject/stale/needs_info با AI تقلبی)، درخواست HTTP واقعی محلی + بلاک SSRF، رخداد زمان‌بندی، موارد لبه عبارت‌ها.
- `npm run typecheck` (بدون خطا) و `npm run build` (خروجی در `static/`).
- اجرای واقعی `uvicorn` با SQLite + ورود توسعه روی پورت 3000 و بررسی UI در مرورگر: بارگذاری پروژه/کاتالوگ/قالب، نمایش بوم و یال‌ها، افزودن بلوک از کتابخانه، ویرایش عنوان در بازرسی، Undo، اعتبارسنجی زنده و عیب‌یابی، اجرای شبیه‌ساز (`/start`، کلیک دکمه، `/support` → انتظار پیام → پاسخ → ثبت تیکت و اعلان ادمین)، Data Studio (ساخت رکورد)، مودال‌های انتشار/تست زنده/پروژه‌ها و ساخت پروژه از قالب.

**تأیید نشده (نیاز به محیط واقعی دارد):**
- ارسال واقعی به تلگرام (`FakeBot` در تست‌ها و توکن واقعی در دسترس نبود): `sendMessage`، `setWebhook`، `setMyCommands`، `answerCallbackQuery`، ارسال مدیا/صورت‌حساب.
- PostgreSQL واقعی و Redis واقعی (تست‌ها با SQLite و صف دیتابیسی اجرا شدند).
- استقرار واقعی روی Render و Worker جدا در محیط ابری.
- فراخوانی ارائه‌دهنده واقعی AI (تست Copilot با AI تقلبی بود؛ در UI فقط حالت «تنظیم نشده» دیده شد).
- تست زنده واقعی از داخل UI و Drag&Drop با ماوس فیزیکی (فقط کلیک/افزودن از کتابخانه و اتصال‌ها در کد بررسی شد؛ کشیدن یال با درگ در مرورگر خودکار آزمایش نشد).

---

## 7) محدودیت‌های شناخته‌شده

- بک‌اند/فرانت برای توسعه سریع با SQLite اجرا می‌شود؛ JSON ستون‌ها در PostgreSQL هم به‌صورت JSON متنی نگهداری می‌شود (بدون ایندکس JSONB تخصصی).
- شبیه‌ساز داده‌ها را در حافظه نگه می‌دارد و با پروژه واقعی/Data Studio همگام نیست (این عمدی است تا تست‌ها داده واقعی را آلوده نکنند).
- ارسال مدیا در Runtime نیازمند URL/file_id معتبر از تلگرام است؛ آپلود فایل از Mini App پیاده‌سازی نشده است.
- Broadcast به محدودیت نرخ تلگرام (حدود ۳۰ پیام/ثانیه) پایبند است و صف بزرگ را در یک اجرای ساده انجام می‌دهد؛ تحویل تضمینی با تلاش مجدد کامل نیست.
- ذخیره‌سازی وضعیت مکث‌ها در دیتابیس است؛ Workerها به‌صورت «حداقل یک بار» پردازش می‌کنند و قفل توزیع‌شده کامل برای اجرای هم‌زمان دو Worker روی یک مکث وجود ندارد.
- Copilot به مدل سازگار با OpenAI نیاز دارد و فقط عملیات از پیش‌مجاز (بدون کد دلخواه) را پیشنهاد می‌دهد؛ در تست‌ها با AI تقلبی سنجیده شد.
- Live Test پیام واقعی می‌فرستد و فقط برای ربات متصل کار می‌کند.
- استودیو یک بوم فعال در هر تب مرورگر دارد؛ تغییر هم‌زمان دو کاربر روی یک پروژه به‌صورت CRDT حل نمی‌شود (آخرین ذخیره برنده است؛ Copilot با `base_updated_at` تعارض را تشخیص می‌دهد).
- فونت Vazirmatn از CDN بارگذاری نمی‌شود؛ فونت سیستمی/fallback استفاده می‌شود.

---

## 8) Changelog

### v1.1.0 — بازطراحی تجربه موبایل
- نوار بالای موبایل جمع‌وجور شد: لوگو (پروژه‌ها/قالب‌ها)، نام پروژه، نقطه وضعیت ذخیره، دکمه انتشار و دکمه «بیشتر»؛ سایر ابزارها به داک پایین و شیت «بیشتر» منتقل شدند.
- داک پایین ۵ گزینه‌ای: بلوک‌ها، تنظیمات، Copilot، پیش‌نمایش، بیشتر — با حالت فعال، لمس = باز/بسته کردن همان شیت.
- همه پنل‌ها در موبایل شیت پایین با دستگیره، گوشه‌های گرد، بک‌دراپ تار و انیمیشن ورود هستند و زیر داک باز می‌شوند؛ لمس بک‌دراپ همه را می‌بندد.
- بوم موبایل: به‌جای نمای کلی ریز، روی بلوک شروع با بزرگ‌نمایی ۹۰٪ تمرکز می‌کند؛ دکمه «شروع» و «نمای کلی» دارد؛ لمس هر نود شیت تنظیمات همان نود را باز می‌کند؛ HUD وضعیت (آماده/هشدار/خطا + تعداد بلوک) بالای بوم.
- کتابخانه موبایل: چیپ‌های افقی دسته‌بندی + کارت‌های بزرگ‌تر قابل لمس.
- شبیه‌ساز موبایل چت‌محور شد: اول گفتگو (شبیه تلگرام)، پایین چیپ‌های سناریوی آماده از روی تریگرهای واقعی (شروع و دستورها) و «رویداد دلخواه» برای کنترل‌های کامل.
- شیت «بیشتر»: داده‌ها، عیب‌یابی، نسخه‌ها، گزارش‌ها، حالت ساده/حرفه‌ای، واگرد/ازنو، تست زنده، پروژه‌ها و انتشار.
- ورودی‌ها در موبایل ۱۶px و دکمه‌ها حداقل ۴۰px شدند تا لمس راحت باشد و زوم خودکار مرورگر رخ ندهد؛ رعایت `safe-area` برای تلگرام تمام‌صفحه.
- اصلاح نمایش جهت متن حباب‌ها (`unicode-bidi: plaintext`) و هم‌ردیف شدن دکمه `ƒx` با ورودی.
- دسکتاپ بدون تغییر ساختاری حفظ شد.

### v1.0.0 — انتشار اولیه
- کاتالوگ ۷۷ بلوک واقعی در ۷ دسته با schema، اعتبارسنجی، executor و رفتار خطا؛ ۵ قالب آماده.
- موتور اجرای مشترک شبیه‌ساز و Runtime با انتظار/ادامه، حلقه، زیرگردش‌کار، مسیر خطا و سیاست retry/timeout.
- Runtime واقعی تلگرام: Webhook امن با secret_token، ضدتکرار Update، صف Redis/دیتابیسی، Worker مستقل، زمان‌بندی‌ها (روزانه/هفتگی/فاصله‌ای)، Webhook ورودی، اعلان ادمین.
- انتشار نسخه‌دار، توقف/قطع اتصال، بازگشت (Rollback)، اعتبارسنجی مسدودکننده انتشار.
- Copilot با پیشنهاد JSON، Diff، تأیید کاربر و محافظت از تعارض.
- Data Studio: جدول‌ها، رکوردها، جست‌وجو، مرتب‌سازی، صفحه‌بندی.
- فرانت Mini App: بوم بصری، کتابخانه، بازرسی، Undo/Redo، ذخیره خودکار، شبیه‌ساز تعاملی، عیب‌یابی، نسخه‌ها، گزارش‌ها، تست زنده، واکنش‌گرا و RTL.
- استقرار: `render.yaml` (Web + Worker)، `.env.example`، `README.md`، `test_all.py` (۲۰ تست موفق).

## استقرار و ساختار فعلی (این بخش بر توضیحات قدیمی مقدم است)
- همه‌چیز Flat است و پوشه‌ی static وجود ندارد. رابط ساخته‌شده: ui.html، ui.js، ui.css.
- بعد از تغییر فایل‌های tsx یا styles.css: `npm ci && npm run build` و هر سه فایل ui را Commit کنید.
- Render: یک Web Service. Build: `pip install -r requirements.txt` ، Start: `gunicorn app:app --workers 1 --threads 8 --timeout 120` ، INLINE_WORKER=1.

## مهاجرت به MongoDB و Flask (مرحله‌ای)
- [x] ۱: mongo.py + memory_db.py؛ گزارش‌ها و متغیرهای workflow/global در Mongo
- [x] ۲: پروژه‌ها، ربات‌ها، نسخه‌ها، پیشنهادهای AI
- [x] ۳: کاربران، اجرای فلو، صف Job، زمان‌بندی، Update تکراری
- [x] ۴: رکوردها (Data Studio) و حذف SQLAlchemy
- [x] ۵: مسیرها به Flask، وب‌هوک و Worker مثل نمونه، اجرا با gunicorn
دیتابیس فقط MongoDB است (MONGO_URI). mdb.py تراکنش ندارد: هر flush جدا ذخیره می‌شود.

مرحله ۵ تمام شد: سرور Flask است (web.py). هر جا توضیح قدیمی FastAPI/SQL آمده، این بخش مقدم است.
