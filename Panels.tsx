import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { Icon } from "./icons";
import type { BottomTab, ButtonRow, Issue, LogEntry, SimEventPayload, SimResult, TranscriptEntry, VersionInfo } from "./types";
import { Spinner } from "./ui";

const TABS: { id: BottomTab; label: string; icon: string }[] = [
  { id: "simulator", label: "پیش‌نمایش و شبیه‌ساز", icon: "eye" },
  { id: "diagnostics", label: "عیب‌یابی", icon: "bug" },
  { id: "data", label: "داده‌ها", icon: "data" },
  { id: "versions", label: "نسخه‌ها", icon: "history" },
  { id: "logs", label: "گزارش‌ها", icon: "file-text" },
];

export function BottomPanel({
  open,
  activeTab,
  errorCount,
  onTabChange,
  onClose,
  className,
  children,
}: {
  open: boolean;
  activeTab: BottomTab;
  errorCount: number;
  onTabChange: (t: BottomTab) => void;
  onClose: () => void;
  className?: string;
  children: React.ReactNode;
}) {
  if (!open) return null;
  const activeMeta = TABS.find((t) => t.id === activeTab) || TABS[0];
  return (
    <section className={"bottom-panel panel" + (className ? " " + className : "")}>
      <div className="sheet-head bottom-sheet-head">
        <div className="sheet-title">
          <Icon name={activeMeta.icon} size={16} />
          <span>{activeMeta.label}</span>
        </div>
        <button className="icon-btn" onClick={onClose} title="بستن پنل">
          <Icon name="x" size={16} />
        </button>
      </div>
      <div className="bottom-tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            className={"bottom-tab" + (activeTab === t.id ? " active" : "")}
            onClick={() => onTabChange(t.id)}
          >
            <Icon name={t.icon} size={15} />
            <span>{t.label}</span>
            {t.id === "diagnostics" && errorCount > 0 && <span className="count-dot err">{errorCount}</span>}
          </button>
        ))}
        <button className="icon-btn bottom-close" onClick={onClose} title="بستن پنل">
          <Icon name="chevron-down" size={17} />
        </button>
      </div>
      <div className="bottom-body">{children}</div>
    </section>
  );
}

// ============================== شبیه‌ساز و پیش‌نمایش ==============================
const EVENT_TYPES = [
  { value: "start", label: "شروع ربات (/start)" },
  { value: "command", label: "دستور (Command)" },
  { value: "message", label: "پیام متنی" },
  { value: "callback", label: "کلیک دکمه (Callback)" },
  { value: "member_joined", label: "عضویت عضو جدید" },
  { value: "member_left", label: "خروج عضو" },
  { value: "scheduled", label: "اجرای زمان‌بندی‌شده" },
  { value: "webhook", label: "وب‌هوک ورودی" },
];

export function SimulatorPanel({
  result,
  running,
  error,
  onRun,
  onResume,
  onReset,
  mobile,
  commands = [],
}: {
  result: SimResult | null;
  running: boolean;
  error: string | null;
  onRun: (payload: SimEventPayload) => void;
  onResume: (payload: Record<string, any>) => void;
  onReset: () => void;
  mobile?: boolean;
  commands?: string[];
}) {
  const [eventType, setEventType] = useState("start");
  const [command, setCommand] = useState("start");
  const [args, setArgs] = useState("");
  const [text, setText] = useState("سلام");
  const [callbackData, setCallbackData] = useState("");
  const [reply, setReply] = useState("");
  const [customOpen, setCustomOpen] = useState(false);
  const chatRef = useRef<HTMLDivElement | null>(null);

  const waiting = result?.status === "waiting" ? result.wait || null : null;

  useEffect(() => {
    const el = chatRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [result]);

  const run = () => {
    const payload: SimEventPayload = { event_type: eventType };
    if (eventType === "command") {
      payload.command = command.replace(/^\//, "").trim() || "start";
      payload.args = args;
    } else if (eventType === "message") {
      payload.text = text;
    } else if (eventType === "callback") {
      payload.callback_data = callbackData;
    }
    setReply("");
    onRun(payload);
  };

  const sendText = () => {
    const value = reply.trim();
    if (!value) return;
    setReply("");
    onResume({ text: value, kind: "message" });
  };

  const sendCallback = (data: string) => {
    if (running) return;
    // اگر گردش‌کار در انتظار کلیک است، همان اجرا ادامه پیدا می‌کند؛ وگرنه یک رویداد کلیک جدید اجرا می‌شود.
    if (waiting && waiting.accept === "callback") onResume({ callback_data: data, kind: "callback" });
    else onRun({ event_type: "callback", callback_data: data });
  };

  const clickableButtons = !running;
  const clickableReply = !!(waiting && (waiting.accept === "message" || waiting.accept === "any"));

  return (
    <div className={"sim-panel" + (mobile ? " mobile" : "")}>
      <div className="sim-controls">
        {mobile && (
          <div className="sim-quick" role="group" aria-label="سناریوهای آماده">
            <button className="sim-chip primary" onClick={() => onRun({ event_type: "start" })} disabled={running}>
              <Icon name="play" size={13} /> شروع /start
            </button>
            {commands.map((c) => (
              <button key={c} className="sim-chip" onClick={() => onRun({ event_type: "command", command: c })} disabled={running}>
                /{c}
              </button>
            ))}
            <button
              className={"sim-chip ghost" + (customOpen ? " on" : "")}
              onClick={() => setCustomOpen((o) => !o)}
              aria-expanded={customOpen}
            >
              <Icon name="sliders" size={13} /> رویداد دلخواه
            </button>
          </div>
        )}
        <div className={"sim-custom" + (mobile && !customOpen ? " collapsed" : "")}>
        <div className="field">
          <label className="field-label">رویداد آزمایشی</label>
          <select className="inp" value={eventType} onChange={(e) => setEventType(e.target.value)}>
            {EVENT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </div>
        {eventType === "command" && (
          <>
            <div className="field">
              <label className="field-label">دستور</label>
              <input className="inp" value={command} onChange={(e) => setCommand(e.target.value)} placeholder="مثلاً support" />
            </div>
            <div className="field">
              <label className="field-label">متن بعد از دستور (args)</label>
              <input className="inp" value={args} onChange={(e) => setArgs(e.target.value)} placeholder="اختیاری" />
            </div>
          </>
        )}
        {eventType === "message" && (
          <div className="field">
            <label className="field-label">متن پیام کاربر</label>
            <textarea className="inp" rows={2} value={text} onChange={(e) => setText(e.target.value)} />
          </div>
        )}
        {eventType === "callback" && (
          <div className="field">
            <label className="field-label">داده دکمه (callback_data)</label>
            <input className="inp" value={callbackData} onChange={(e) => setCallbackData(e.target.value)} placeholder="مثلاً about" />
          </div>
        )}
        {["member_joined", "member_left", "scheduled", "webhook"].includes(eventType) && (
          <div className="hint">این رویداد با داده آزمایشی آماده اجرا می‌شود.</div>
        )}
        <div className="sim-run-row">
          <button className="btn primary" onClick={run} disabled={running}>
            <Icon name={running ? "loader" : "play"} size={15} />
            {running ? "در حال اجرا..." : "اجرای شبیه‌سازی"}
          </button>
          <button className="btn ghost" onClick={onReset} disabled={running} title="پاک کردن وضعیت شبیه‌ساز">
            <Icon name="refresh-cw" size={15} /> شروع دوباره
          </button>
        </div>
        <div className="hint">شبیه‌ساز هیچ پیام واقعی به تلگرام نمی‌فرستد و از همان موتور اجرای ربات استفاده می‌کند.</div>
        </div>
        {mobile && error && !customOpen && (
          <div className="err-box">
            <Icon name="alert-triangle" size={14} />
            <span>{error}</span>
          </div>
        )}
        {error && (!mobile || customOpen) && (
          <div className="err-box">
            <Icon name="alert-triangle" size={14} />
            <span>{error}</span>
          </div>
        )}
        {result && (
          <div className="sim-meta">
            <div className={"status-chip " + result.status}>
              {result.status === "completed"
                ? "پایان موفق"
                : result.status === "waiting"
                ? "در انتظار پاسخ کاربر"
                : result.status === "failed"
                ? "خطا در اجرا"
                : result.status}
            </div>
            <span>گام‌ها: {result.steps ?? 0}</span>
            <span>بلوک‌های اجراشده: {result.visited?.length ?? 0}</span>
          </div>
        )}
        {result?.error && (
          <div className="err-box">
            <Icon name="alert-triangle" size={14} />
            <span>{result.error}</span>
          </div>
        )}
        {result?.message && <div className="hint">پیام پایان: {result.message}</div>}
      </div>

      <div className="sim-phone">
        <div className="sim-phone-head">
          <Icon name="bot" size={15} />
          <span>پیش‌نمایش گفتگو</span>
        </div>
        <div className="sim-chat" ref={chatRef}>
          {!result && !running && (
            <div className="sim-placeholder">
              <Icon name="chat" size={30} />
              <p>
                {mobile
                  ? "یکی از سناریوهای آماده را از پایین بزنید تا گفتگو، دکمه‌ها و مسیر اجرا اینجا نمایش داده شود."
                  : "رویداد را انتخاب کنید و «اجرای شبیه‌سازی» را بزنید تا پیام‌ها، دکمه‌ها و مسیر اجرا را ببینید."}
              </p>
            </div>
          )}
          {result?.transcript.map((entry, i) => (
            <TranscriptBubble
              key={i}
              entry={entry}
              clickableButtons={clickableButtons}
              clickableReply={clickableReply}
              onCallback={sendCallback}
              onReply={(value) => onResume({ text: value, kind: "message" })}
            />
          ))}
          {running && (
            <div className="sim-thinking">
              <Spinner label="در حال اجرا..." />
            </div>
          )}
        </div>
        {result?.status === "waiting" && waiting && (
          <div className="sim-input">
            {waiting.accept === "callback" && waiting.buttons?.length ? (
              <div className="hint">روی یکی از دکمه‌های پیام بالا بزنید.</div>
            ) : (
              <>
                <input
                  className="inp"
                  value={reply}
                  onChange={(e) => setReply(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && sendText()}
                  placeholder={
                    waiting.kind === "number"
                      ? "عدد را وارد کنید..."
                      : waiting.kind === "file"
                      ? "توضیح فایل (اختیاری)"
                      : "پاسخ کاربر را بنویسید..."
                  }
                />
                <button className="btn primary" onClick={sendText} disabled={running || !reply.trim() || waiting.kind === "file"}>
                  <Icon name="send" size={14} /> ارسال
                </button>
                {waiting.kind === "file" && (
                  <button
                    className="btn ghost"
                    disabled={running}
                    onClick={() => onResume({ kind: "file", file_id: "FILE_DEMO_123", file_type: "photo", text: reply || "sample.jpg" })}
                  >
                    <Icon name="paperclip" size={14} /> ارسال فایل نمونه
                  </button>
                )}
              </>
            )}
          </div>
        )}
        {result && result.status !== "waiting" && (
          <div className="sim-input done">
            <span className="hint">اجرا تمام شد. برای آزمایش دوباره «اجرای شبیه‌سازی» را بزنید.</span>
          </div>
        )}
      </div>
    </div>
  );
}

function TranscriptBubble({
  entry,
  clickableButtons,
  clickableReply,
  onCallback,
  onReply,
}: {
  entry: TranscriptEntry;
  clickableButtons: boolean;
  clickableReply: boolean;
  onCallback: (data: string) => void;
  onReply: (text: string) => void;
}) {
  if (entry.role === "system") {
    if (entry.type === "log") {
      return (
        <div className={"sim-log " + (entry.level || "info")}>
          <Icon name="file-text" size={12} /> {entry.text}
        </div>
      );
    }
    return (
      <div className="sim-system">
        <Icon name="info" size={12} /> {entry.text}
      </div>
    );
  }
  if (entry.role === "user") {
    return (
      <div className="bubble-row user">
        <div className="bubble user">{entry.text}</div>
      </div>
    );
  }
  if (entry.role === "admin") {
    return (
      <div className="bubble-row admin">
        <div className="bubble admin">
          <div className="bubble-tag">🔔 اعلان ادمین</div>
          <div className="bubble-text">{entry.text}</div>
        </div>
      </div>
    );
  }
  const botBubble = (
    <div className="bubble bot">
      {entry.type === "edit" && <div className="bubble-tag">✏️ ویرایش پیام #{entry.message_id}</div>}
      {entry.type === "media" && (
        <div className="media-chip">
          <Icon name={entry.media_kind === "photo" ? "image" : entry.media_kind === "video" ? "video" : entry.media_kind === "audio" ? "music" : entry.media_kind === "location" ? "map-pin" : entry.media_kind === "contact" ? "contact" : entry.media_kind === "invoice" ? "credit-card" : "file"} size={16} />
          <span>
            {entry.media_kind === "invoice"
              ? `صورت‌حساب: ${entry.extra?.title || ""}`
              : entry.media_kind === "media_group"
              ? `آلبوم (${Array.isArray(entry.media) ? entry.media.length : 1} مورد)`
              : entry.media_kind === "location"
              ? `موقعیت مکانی (${entry.extra?.latitude}, ${entry.extra?.longitude})`
              : entry.media_kind === "contact"
              ? `مخاطب: ${entry.extra?.first_name || ""} ${entry.extra?.phone_number || ""}`
              : `${entry.media_kind}: ${typeof entry.media === "string" ? entry.media : ""}`}
          </span>
        </div>
      )}
      {entry.text && <div className="bubble-text">{entry.text}</div>}
      {entry.buttons && entry.buttons.length > 0 && (
        <div className="inline-buttons">
          {entry.buttons.map((row, ri) => (
            <div className="inline-row" key={ri}>
              {row.map((btn, bi) => (
                <button
                  key={bi}
                  className={"inline-btn" + (btn.action === "url" ? " url" : "")}
                  disabled={btn.action === "url" || !clickableButtons || !btn.value}
                  onClick={() => btn.value && onCallback(btn.value)}
                  title={btn.action === "url" ? btn.value : "کلیک آزمایشی (اجرای رویداد callback)"}
                >
                  {btn.text}
                  {btn.action === "url" && <Icon name="external" size={11} />}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
      {entry.reply_keyboard && entry.reply_keyboard.length > 0 && (
        <div className="reply-keys">
          {entry.reply_keyboard.map((row, ri) => (
            <div className="inline-row" key={ri}>
              {row.map((label, li) => (
                <button
                  key={li}
                  className="inline-btn reply"
                  disabled={!clickableReply}
                  onClick={() => onReply(label)}
                >
                  {label}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
  return <div className="bubble-row bot">{botBubble}</div>;
}

// ============================== عیب‌یابی ==============================
export function DiagnosticsPanel({
  issues,
  errors,
  warnings,
  onSelectNode,
}: {
  issues: Issue[];
  errors: number;
  warnings: number;
  onSelectNode: (id: string) => void;
}) {
  return (
    <div className="diag-panel">
      <div className="diag-summary">
        <span className={"chip " + (errors ? "err" : "ok")}>
          <Icon name={errors ? "alert-triangle" : "check-circle"} size={14} /> {errors} خطا
        </span>
        <span className={"chip " + (warnings ? "warn" : "ok")}>
          <Icon name="info" size={14} /> {warnings} هشدار
        </span>
        <span className="hint">خطاها انتشار را متوقف می‌کنند؛ هشدارها فقط اطلاع‌رسانی هستند.</span>
      </div>
      {issues.length === 0 ? (
        <div className="empty-note">
          <Icon name="check-circle" size={26} />
          <p>مشکلی پیدا نشد. گردش‌کار آماده آزمایش و انتشار است.</p>
        </div>
      ) : (
        <div className="issue-list">
          {issues.map((it, i) => (
            <button
              key={i}
              className={"issue-item " + it.level}
              onClick={() => it.node_id && onSelectNode(it.node_id)}
              disabled={!it.node_id}
            >
              <Icon name={it.level === "error" ? "alert-triangle" : "info"} size={15} />
              <span className="issue-msg">{it.message}</span>
              {it.node_id && <span className="issue-go">نمایش بلوک</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ============================== نسخه‌ها ==============================
export function VersionsPanel({
  projectId,
  refreshKey,
  onRollback,
  onNotify,
}: {
  projectId: string;
  refreshKey: number;
  onRollback: (no: number) => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}) {
  const [versions, setVersions] = useState<VersionInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .versions(projectId)
      .then((r) => setVersions(r.versions))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, refreshKey]);

  const doRollback = async (no: number) => {
    if (!window.confirm(`ربات فعال به نسخه ${no} برگردد؟`)) return;
    setBusy(no);
    try {
      await onRollback(no);
      load();
    } catch (e: any) {
      onNotify(e.message || "بازگشت ناموفق بود", "err");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="versions-panel">
      <div className="panel-row">
        <span className="hint">هر انتشار یک نسخه ثابت ذخیره می‌کند. بازگشت، نسخه قبلی را دوباره فعال می‌کند.</span>
        <button className="btn ghost small" onClick={load}>
          <Icon name="refresh-cw" size={13} /> به‌روزرسانی
        </button>
      </div>
      {error && <div className="err-box">{error}</div>}
      {loading ? (
        <Spinner label="در حال بارگذاری..." />
      ) : versions.length === 0 ? (
        <div className="empty-note">
          <Icon name="history" size={26} />
          <p>هنوز نسخه‌ای منتشر نشده است. از دکمه «انتشار» در نوار بالا استفاده کنید.</p>
        </div>
      ) : (
        <div className="version-list">
          {versions.map((v) => (
            <div key={v.no} className={"version-row" + (v.active ? " active" : "")}>
              <div className="version-no">نسخه {v.no}</div>
              <div className="version-info">
                <span>{v.note || "بدون توضیح"}</span>
                <span className="hint">
                  {v.nodes} بلوک • {v.edges} اتصال • {v.created_at ? new Date(v.created_at).toLocaleString("fa-IR") : ""}
                </span>
              </div>
              {v.active ? (
                <span className="chip ok">
                  <Icon name="check-circle" size={13} /> فعال
                </span>
              ) : (
                <button className="btn ghost small" onClick={() => doRollback(v.no)} disabled={busy !== null}>
                  <Icon name={busy === v.no ? "loader" : "undo"} size={13} /> بازگشت
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============================== گزارش‌ها ==============================
export function LogsPanel({ projectId, refreshKey }: { projectId: string; refreshKey: number }) {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .logs(projectId)
      .then((r) => setLogs(r.logs))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, refreshKey]);

  return (
    <div className="logs-panel">
      <div className="panel-row">
        <span className="hint">رویدادهای انتشار، خطا و فعالیت‌هایی که بلوک «ثبت در گزارش فعالیت» ثبت کرده است.</span>
        <button className="btn ghost small" onClick={load}>
          <Icon name="refresh-cw" size={13} /> به‌روزرسانی
        </button>
      </div>
      {error && <div className="err-box">{error}</div>}
      {loading ? (
        <Spinner label="در حال بارگذاری..." />
      ) : logs.length === 0 ? (
        <div className="empty-note">
          <Icon name="file-text" size={26} />
          <p>هنوز گزارشی ثبت نشده است.</p>
        </div>
      ) : (
        <div className="log-list">
          {logs.map((l) => (
            <div key={l.id} className={"log-row " + l.level}>
              <span className="log-time">{l.created_at ? new Date(l.created_at).toLocaleString("fa-IR") : ""}</span>
              <span className={"log-level " + l.level}>{l.level === "error" ? "خطا" : l.level === "warn" ? "هشدار" : "اطلاع"}</span>
              <span className="log-msg">{l.message}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============================== شیت «بیشتر» در موبایل ==============================
export function MoreSheet({
  onClose,
  mode,
  onModeChange,
  theme,
  onToggleTheme,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  errorsCount,
  warningsCount,
  onOpenTab,
  onLiveTest,
  onProjects,
  onPublish,
}: {
  onClose: () => void;
  mode: "simple" | "pro";
  onModeChange: (m: "simple" | "pro") => void;
  theme: "dark" | "light";
  onToggleTheme: () => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  errorsCount: number;
  warningsCount: number;
  onOpenTab: (tab: BottomTab) => void;
  onLiveTest: () => void;
  onProjects: () => void;
  onPublish: () => void;
}) {
  const issueCount = errorsCount || warningsCount;
  return (
    <section className="more-sheet" role="dialog" aria-label="ابزارها و تنظیمات بیشتر">
      <div className="sheet-head">
        <div className="sheet-title">
          <Icon name="menu" size={16} />
          <span>ابزارها و تنظیمات</span>
        </div>
        <button className="icon-btn" onClick={onClose} title="بستن" aria-label="بستن">
          <Icon name="x" size={16} />
        </button>
      </div>
      <div className="sheet-body more-body">
        <div className="more-grid">
          <button onClick={() => onOpenTab("data")}>
            <span className="more-ic"><Icon name="data" size={18} /></span>
            <b>داده‌ها</b>
            <small>جدول‌ها و رکوردها</small>
          </button>
          <button onClick={() => onOpenTab("diagnostics")}>
            <span className="more-ic"><Icon name="bug" size={18} /></span>
            <b>عیب‌یابی</b>
            <small>{errorsCount ? `${errorsCount} خطا` : warningsCount ? `${warningsCount} هشدار` : "بدون مشکل"}</small>
            {issueCount > 0 && <span className={"count-dot " + (errorsCount ? "err" : "warn")}>{issueCount}</span>}
          </button>
          <button onClick={() => onOpenTab("versions")}>
            <span className="more-ic"><Icon name="history" size={18} /></span>
            <b>نسخه‌ها</b>
            <small>انتشار و بازگشت</small>
          </button>
          <button onClick={() => onOpenTab("logs")}>
            <span className="more-ic"><Icon name="file-text" size={18} /></span>
            <b>گزارش‌ها</b>
            <small>رویدادهای ربات</small>
          </button>
        </div>
        <div className="more-list">
          <div className="more-row">
            <span>حالت ویرایش</span>
            <div className="segmented" role="tablist" aria-label="حالت ویرایش">
              <button className={mode === "simple" ? "active" : ""} onClick={() => onModeChange("simple")}>
                ساده
              </button>
              <button className={mode === "pro" ? "active" : ""} onClick={() => onModeChange("pro")}>
                حرفه‌ای
              </button>
            </div>
          </div>
          <div className="more-row">
            <span>تم نمایش</span>
            <div className="segmented" role="tablist" aria-label="تم نمایش">
              <button className={theme === "dark" ? "active" : ""} onClick={() => theme !== "dark" && onToggleTheme()}>
                <Icon name="moon" size={13} /> تیره
              </button>
              <button className={theme === "light" ? "active" : ""} onClick={() => theme !== "light" && onToggleTheme()}>
                <Icon name="sun" size={13} /> روشن
              </button>
            </div>
          </div>
          <div className="more-row">
            <span>تاریخچه تغییرات</span>
            <div className="more-hist">
              <button className="btn ghost small" onClick={onUndo} disabled={!canUndo}>
                <Icon name="undo" size={14} /> واگرد
              </button>
              <button className="btn ghost small" onClick={onRedo} disabled={!canRedo}>
                <Icon name="redo" size={14} /> ازنو
              </button>
            </div>
          </div>
          <button className="more-link" onClick={onLiveTest}>
            <Icon name="flask" size={17} />
            <span>تست زنده با ربات واقعی</span>
            <Icon name="chevron-left" size={15} />
          </button>
          <button className="more-link" onClick={onProjects}>
            <Icon name="folder" size={17} />
            <span>پروژه‌ها و قالب‌ها</span>
            <Icon name="chevron-left" size={15} />
          </button>
          <button className="more-link primary" onClick={onPublish}>
            <Icon name="rocket" size={17} />
            <span>انتشار و نسخه‌ها</span>
            <Icon name="chevron-left" size={15} />
          </button>
        </div>
        <div className="hint more-hint">همه امکانات استودیو در یک جای جمع‌وجور. برای بستن، پشت شیت را لمس کنید.</div>
      </div>
    </section>
  );
}
