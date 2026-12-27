import { useEffect, useState } from "react";
import { api } from "./api";
import { Icon } from "./icons";
import type { BotStatus, Project, ProjectBrief, Subflow, TemplateInfo, VersionInfo, Workflow } from "./types";
import { CopyButton, Modal, Spinner } from "./ui";

// ============================== پروژه‌ها و قالب‌ها ==============================
export function ProjectsModal({
  initialTab,
  projects,
  templates,
  currentId,
  onClose,
  onOpen,
  onCreated,
  onDeleted,
  onReload,
}: {
  initialTab?: "projects" | "new";
  projects: ProjectBrief[];
  templates: TemplateInfo[];
  currentId?: string;
  onClose: () => void;
  onOpen: (id: string) => void;
  onCreated: (p: Project) => void;
  onDeleted: (id: string) => void;
  onReload: () => void;
}) {
  const [name, setName] = useState("");
  const [template, setTemplate] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"projects" | "new">(initialTab || "projects");

  const create = async (tpl?: string) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.createProject({ name: name.trim() || undefined, template_id: tpl || template || undefined });
      onCreated(res.project);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (p: ProjectBrief) => {
    if (!window.confirm(`پروژه «${p.name}» و همه داده‌ها و نسخه‌های آن حذف شود؟`)) return;
    try {
      await api.deleteProject(p.id);
      onDeleted(p.id);
      onReload();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <Modal title="پروژه‌ها و قالب‌ها" icon="folder" onClose={onClose} wide>
      <div className="modal-tabs">
        <button className={tab === "projects" ? "active" : ""} onClick={() => setTab("projects")}>
          <Icon name="folder" size={15} /> پروژه‌های من ({projects.length})
        </button>
        <button className={tab === "new" ? "active" : ""} onClick={() => setTab("new")}>
          <Icon name="plus-square" size={15} /> پروژه جدید
        </button>
      </div>
      {error && <div className="err-box">{error}</div>}
      {tab === "projects" ? (
        <div className="project-list">
          {projects.length === 0 && (
            <div className="empty-note">
              <Icon name="folder" size={26} />
              <p>هنوز پروژه‌ای ندارید. از تب «پروژه جدید» شروع کنید.</p>
            </div>
          )}
          {projects.map((p) => (
            <div key={p.id} className={"project-row" + (p.id === currentId ? " active" : "")}>
              <button className="project-main" onClick={() => onOpen(p.id)}>
                <span className="project-icon">
                  <Icon name="bot" size={18} />
                </span>
                <span className="project-info">
                  <b>{p.name}</b>
                  <small>
                    {p.nodes} بلوک • آخرین تغییر: {p.updated_at ? new Date(p.updated_at).toLocaleString("fa-IR") : "—"}
                  </small>
                </span>
                {p.id === currentId && <span className="chip ok">باز</span>}
              </button>
              <button className="icon-btn danger" title="حذف پروژه" onClick={() => remove(p)} disabled={busy}>
                <Icon name="trash" size={15} />
              </button>
            </div>
          ))}
        </div>
      ) : (
        <div className="new-project">
          <div className="field">
            <label className="field-label">نام پروژه</label>
            <input
              className="inp"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={template ? templates.find((t) => t.id === template)?.name || "نام پروژه" : "نام پروژه (اختیاری)"}
            />
          </div>
          <div className="field-label">شروع از کجا؟</div>
          <div className="template-grid">
            <button className={"template-card" + (template === "" ? " active" : "")} onClick={() => setTemplate("")}>
              <span className="template-icon">
                <Icon name="file-text" size={20} />
              </span>
              <b>بوم خالی</b>
              <small>شروع از صفر با یک بلوک «شروع ربات»</small>
            </button>
            {templates.map((t) => (
              <button key={t.id} className={"template-card" + (template === t.id ? " active" : "")} onClick={() => setTemplate(t.id)}>
                <span className="template-icon">
                  <Icon name={t.icon} size={20} />
                </span>
                <b>{t.name}</b>
                <small>{t.description}</small>
              </button>
            ))}
          </div>
          <div className="modal-inline-foot">
            <button className="btn primary" onClick={() => create()} disabled={busy}>
              <Icon name={busy ? "loader" : "plus"} size={15} /> {busy ? "در حال ساخت..." : "ساخت پروژه"}
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}

// ============================== انتشار و اتصال ربات ==============================
export function PublishModal({
  project,
  initialBot,
  onClose,
  onProjectUpdated,
  onNotify,
}: {
  project: Project;
  initialBot?: BotStatus;
  onClose: () => void;
  onProjectUpdated: () => void;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}) {
  const [bot, setBot] = useState<BotStatus>(initialBot || project.bot || { connected: false });
  const [token, setToken] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [versions, setVersions] = useState<VersionInfo[]>([]);
  const [webhooks, setWebhooks] = useState<{ node_id: string; title: string; url: string; secret: string }[]>([]);
  const [validation, setValidation] = useState(project.validation || null);

  const refresh = async () => {
    try {
      const [b, v, val] = await Promise.all([
        api.botStatus(project.id),
        api.versions(project.id),
        api.validate(project.id, project.workflow),
      ]);
      setBot(b);
      setVersions(v.versions);
      setValidation(val);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id]);

  const connect = async () => {
    if (!token.trim()) return;
    setBusy("connect");
    setError(null);
    try {
      const res = await api.connectBot(project.id, token.trim());
      setBot((b) => ({ ...b, connected: true, username: res.username, active_version: res.active_version }));
      setToken("");
      onNotify(`ربات @${res.username} وصل شد.`, "ok");
      onProjectUpdated();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };

  const publish = async () => {
    setBusy("publish");
    setError(null);
    try {
      const res = await api.publish(project.id, note.trim());
      setVersions(res.versions);
      setBot(res.bot);
      setWebhooks(res.webhooks || []);
      setNote("");
      onNotify(`نسخه ${res.version} منتشر شد و ربات @${res.username} فعال است.`, "ok");
      onProjectUpdated();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };

  const stop = async () => {
    if (!window.confirm("ربات موقتاً متوقف شود؟ Webhook حذف می‌شود و کاربران پاسخی نمی‌گیرند.")) return;
    setBusy("stop");
    setError(null);
    try {
      await api.stopBot(project.id);
      await refresh();
      onNotify("ربات متوقف شد.", "ok");
      onProjectUpdated();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };

  const disconnect = async () => {
    if (!window.confirm("اتصال ربات قطع شود؟ توکن ذخیره‌شده حذف می‌شود.")) return;
    setBusy("disconnect");
    setError(null);
    try {
      await api.disconnectBot(project.id);
      setBot({ connected: false });
      setWebhooks([]);
      await refresh();
      onNotify("اتصال ربات قطع شد.", "ok");
      onProjectUpdated();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };

  const rollback = async (no: number) => {
    if (!window.confirm(`ربات فعال به نسخه ${no} برگردد؟`)) return;
    setBusy("rollback");
    setError(null);
    try {
      await api.rollback(project.id, no);
      await refresh();
      onNotify(`ربات به نسخه ${no} برگشت.`, "ok");
      onProjectUpdated();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };

  const errors = validation?.errors || [];
  const warnings = validation?.warnings || [];
  const active = (bot.active_version || 0) > 0;

  return (
    <Modal title="انتشار ربات" icon="rocket" onClose={onClose} wide>
      {error && (
        <div className="err-box">
          <Icon name="alert-triangle" size={15} /> <span>{error}</span>
        </div>
      )}

      <div className="publish-grid">
        <section className="pub-card">
          <h4>
            <span className="step-no">۱</span> اتصال ربات تلگرام
          </h4>
          {bot.connected ? (
            <div className="bot-connected">
              <div className="bot-line">
                <span className="bot-status-dot on" />
                <b>@{bot.username}</b>
                <span className={"chip " + (active ? "ok" : "warn")}>{active ? `فعال • نسخه ${bot.active_version}` : "متصل، منتشر نشده"}</span>
              </div>
              <div className="pub-actions">
                {active && (
                  <button className="btn ghost small danger" onClick={stop} disabled={!!busy}>
                    <Icon name={busy === "stop" ? "loader" : "power"} size={14} /> توقف ربات
                  </button>
                )}
                <button className="btn ghost small danger" onClick={disconnect} disabled={!!busy}>
                  <Icon name="x" size={14} /> قطع اتصال
                </button>
              </div>
            </div>
          ) : (
            <>
              <p className="hint">
                در تلگرام به <b>@BotFather</b> بروید، دستور <code>/newbot</code> را بزنید و توکن دریافتی را اینجا وارد کنید. توکن
                رمزنگاری‌شده ذخیره می‌شود و در Git قرار نمی‌گیرد.
              </p>
              <div className="token-row">
                <input
                  className="inp"
                  dir="ltr"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="123456789:AAH..."
                  type="password"
                  autoComplete="off"
                />
                <button className="btn primary" onClick={connect} disabled={!!busy || !token.trim()}>
                  <Icon name={busy === "connect" ? "loader" : "link"} size={14} /> اتصال
                </button>
              </div>
            </>
          )}
        </section>

        <section className="pub-card">
          <h4>
            <span className="step-no">۲</span> اعتبارسنجی
          </h4>
          {!validation ? (
            <Spinner label="در حال بررسی..." />
          ) : (
            <>
              <div className="val-row">
                <span className={"chip " + (errors.length ? "err" : "ok")}>
                  <Icon name={errors.length ? "alert-triangle" : "check-circle"} size={13} /> {errors.length} خطا
                </span>
                <span className={"chip " + (warnings.length ? "warn" : "ok")}>
                  <Icon name="info" size={13} /> {warnings.length} هشدار
                </span>
              </div>
              {errors.length > 0 && (
                <ul className="pub-issues err">
                  {errors.slice(0, 5).map((e, i) => (
                    <li key={i}>{e.message}</li>
                  ))}
                  {errors.length > 5 && <li>و {errors.length - 5} خطای دیگر...</li>}
                </ul>
              )}
              {warnings.length > 0 && (
                <ul className="pub-issues warn">
                  {warnings.slice(0, 3).map((w, i) => (
                    <li key={i}>{w.message}</li>
                  ))}
                </ul>
              )}
              {errors.length === 0 && <div className="hint">گردش‌کار آماده انتشار است.</div>}
            </>
          )}
        </section>

        <section className="pub-card">
          <h4>
            <span className="step-no">۳</span> انتشار نسخه جدید
          </h4>
          <p className="hint">
            با انتشار، یک نسخه ثابت ذخیره می‌شود، Webhook روی سرور تنظیم می‌شود و ربات مستقل از باز بودن Mini App پاسخ می‌دهد.
          </p>
          <div className="token-row">
            <input className="inp" value={note} onChange={(e) => setNote(e.target.value)} placeholder="توضیح نسخه (اختیاری)" />
            <button className="btn primary" onClick={publish} disabled={!!busy || !bot.connected || errors.length > 0}>
              <Icon name={busy === "publish" ? "loader" : "rocket"} size={14} /> {active ? "انتشار نسخه جدید" : "انتشار"}
            </button>
          </div>
          {webhooks.length > 0 && (
            <div className="webhook-list">
              <div className="field-label">آدرس Webhook ورودی (برای سرویس‌های بیرونی)</div>
              {webhooks.map((w) => (
                <div key={w.node_id} className="webhook-item">
                  <b>{w.title}</b>
                  <div className="copy-row">
                    <code>{w.url}</code>
                    <CopyButton text={w.url} />
                  </div>
                  <div className="copy-row">
                    <span className="hint">هدر X-Webhook-Secret:</span>
                    <code>{w.secret}</code>
                    <CopyButton text={w.secret} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="pub-card">
          <h4>
            <span className="step-no">۴</span> نسخه‌های منتشرشده
          </h4>
          {versions.length === 0 ? (
            <div className="hint">هنوز نسخه‌ای منتشر نشده است.</div>
          ) : (
            <div className="version-list compact">
              {versions.map((v) => (
                <div key={v.no} className={"version-row" + (v.active ? " active" : "")}>
                  <div className="version-no">نسخه {v.no}</div>
                  <div className="version-info">
                    <span>{v.note || "بدون توضیح"}</span>
                    <span className="hint">{v.created_at ? new Date(v.created_at).toLocaleString("fa-IR") : ""}</span>
                  </div>
                  {v.active ? (
                    <span className="chip ok">فعال</span>
                  ) : (
                    <button className="btn ghost small" onClick={() => rollback(v.no)} disabled={!!busy || !bot.connected}>
                      <Icon name="undo" size={13} /> بازگشت
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </Modal>
  );
}

// ============================== تست زنده ==============================
export function LiveTestModal({
  project,
  onClose,
  onNotify,
}: {
  project: Project;
  onClose: () => void;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}) {
  const [chatId, setChatId] = useState("");
  const [eventType, setEventType] = useState("start");
  const [text, setText] = useState("سلام");
  const [command, setCommand] = useState("start");
  const [callbackData, setCallbackData] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);

  const connected = project.bot?.connected;

  const run = async () => {
    if (!chatId.trim()) {
      setError("شناسه چت مقصد را وارد کنید (برای دریافت عدد، در ربات همراه /id را بفرستید).");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const payload: Record<string, any> = { chat_id: chatId.trim(), event_type: eventType };
      if (eventType === "command") payload.command = command.replace(/^\//, "").trim() || "start";
      if (eventType === "message") payload.text = text;
      if (eventType === "callback") payload.callback_data = callbackData;
      const res = await api.liveTest(project.id, payload);
      setResult(res);
      onNotify("تست زنده اجرا شد.", res.error ? "err" : "ok");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="تست زنده با ربات واقعی" icon="flask" onClose={onClose}>
      <div className="notice-box warn">
        <Icon name="alert-triangle" size={15} />
        <div>
          <b>این تست پیام‌های واقعی به تلگرام می‌فرستد.</b>
          <p>گردش‌کار فعلی (ذخیره‌شده) با توکن ربات اجرا می‌شود و پیام‌ها به چت مقصد ارسال می‌شوند.</p>
        </div>
      </div>
      {!connected && (
        <div className="err-box">
          <Icon name="alert-triangle" size={14} /> ابتدا از پنجره «انتشار» توکن ربات را وصل کنید.
        </div>
      )}
      <div className="field">
        <label className="field-label">شناسه چت مقصد (chat_id)</label>
        <input className="inp" dir="ltr" value={chatId} onChange={(e) => setChatId(e.target.value)} placeholder="مثلاً 123456789" />
      </div>
      <div className="field">
        <label className="field-label">رویداد</label>
        <select className="inp" value={eventType} onChange={(e) => setEventType(e.target.value)}>
          <option value="start">شروع ربات (/start)</option>
          <option value="command">دستور</option>
          <option value="message">پیام متنی</option>
          <option value="callback">کلیک دکمه</option>
          <option value="scheduled">زمان‌بندی‌شده</option>
        </select>
      </div>
      {eventType === "command" && (
        <div className="field">
          <label className="field-label">دستور</label>
          <input className="inp" value={command} onChange={(e) => setCommand(e.target.value)} />
        </div>
      )}
      {eventType === "message" && (
        <div className="field">
          <label className="field-label">متن پیام</label>
          <textarea className="inp" rows={2} value={text} onChange={(e) => setText(e.target.value)} />
        </div>
      )}
      {eventType === "callback" && (
        <div className="field">
          <label className="field-label">داده دکمه</label>
          <input className="inp" value={callbackData} onChange={(e) => setCallbackData(e.target.value)} placeholder="about" />
        </div>
      )}
      {error && (
        <div className="err-box">
          <Icon name="alert-triangle" size={14} /> {error}
        </div>
      )}
      {result && (
        <div className="live-result">
          <div className={"status-chip " + result.status}>{result.status === "completed" ? "اجرا شد" : result.status}</div>
          {result.note && <div className="hint">{result.note}</div>}
          {result.error && <div className="err-box">{result.error}</div>}
          <pre>{JSON.stringify(result.transcript?.map((t: any) => ({ role: t.role, text: t.text })), null, 1)}</pre>
        </div>
      )}
      <div className="modal-inline-foot">
        <button className="btn ghost" onClick={onClose}>
          بستن
        </button>
        <button className="btn primary" onClick={run} disabled={busy || !connected}>
          <Icon name={busy ? "loader" : "flask"} size={15} /> {busy ? "در حال ارسال..." : "ارسال تست واقعی"}
        </button>
      </div>
    </Modal>
  );
}

// ============================== زیرگردش‌کارها ==============================
export function SubflowsModal({
  workflow,
  onClose,
  onSave,
}: {
  workflow: Workflow;
  onClose: () => void;
  onSave: (subflows: Subflow[]) => void;
}) {
  const [subs, setSubs] = useState<Subflow[]>(() => (workflow.subflows || []).map((s) => ({ ...s })));

  const add = () => {
    const id = "s" + Math.random().toString(16).slice(2, 8);
    setSubs((cur) => [...cur, { id, name: `زیرگردش‌کار ${cur.length + 1}`, entry_node_id: "" }]);
  };

  return (
    <Modal
      title="زیرگردش‌کارها"
      icon="corner-up-left"
      onClose={onClose}
      footer={
        <>
          <button className="btn ghost" onClick={onClose}>
            انصراف
          </button>
          <button className="btn primary" onClick={() => onSave(subs)}>
            <Icon name="save" size={14} /> ذخیره
          </button>
        </>
      }
    >
      <p className="hint">
        زیرگردش‌کار مجموعه‌ای از بلوک‌های همین بوم است که از یک بلوک شروع می‌شود و با «بازگشت از زیرگردش‌کار (Return)» پایان
        می‌یابد. بلوک «فراخوانی زیرگردش‌کار» یا «ماژول سفارشی» آن را اجرا می‌کند.
      </p>
      <div className="rows-editor">
        {subs.length === 0 && <div className="hint">هنوز زیرگردش‌کاری تعریف نشده است.</div>}
        {subs.map((s, i) => (
          <div key={s.id} className="subflow-row">
            <input
              className="inp"
              placeholder="نام زیرگردش‌کار"
              value={s.name}
              onChange={(e) => setSubs(subs.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
            />
            <select
              className="inp"
              value={s.entry_node_id}
              onChange={(e) => setSubs(subs.map((x, j) => (j === i ? { ...x, entry_node_id: e.target.value } : x)))}
            >
              <option value="">— گره شروع —</option>
              {workflow.nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.title} ({n.id})
                </option>
              ))}
            </select>
            <button className="icon-btn danger" title="حذف" onClick={() => setSubs(subs.filter((_, j) => j !== i))}>
              <Icon name="trash" size={14} />
            </button>
          </div>
        ))}
        <button className="btn ghost small" onClick={add}>
          <Icon name="plus" size={13} /> افزودن زیرگردش‌کار
        </button>
      </div>
    </Modal>
  );
}
