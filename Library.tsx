import { useMemo, useState } from "react";
import type { Catalog, EditorMode, NodeSpec } from "./types";
import { Icon } from "./icons";

type Props = {
  catalog: Catalog;
  mode: EditorMode;
  open: boolean;
  mobile?: boolean;
  recent?: string[];
  onClose: () => void;
  onAdd: (type: string) => void;
};

type Goal = { id: string; title: string; icon: string; hint: string; types: string[] };

/** Blocks are grouped around what the user wants to do, not around internal node types. */
const GOALS: Goal[] = [
  {
    id: "start",
    title: "شروع گفتگو",
    icon: "play",
    hint: "رویدادهایی که ربات را اجرا می‌کنند",
    types: ["start", "command", "message_received", "callback_query", "member_joined", "member_left", "scheduled", "webhook"],
  },
  {
    id: "message",
    title: "ارسال پیام",
    icon: "send",
    hint: "پیام متنی، عکس، ویدیو، فایل و دکمه شیشه‌ای",
    types: [
      "send_message", "inline_keyboard", "reply_keyboard", "edit_message", "answer_callback",
      "send_photo", "send_video", "send_document", "send_audio", "send_media",
      "send_location", "send_contact", "forward_message", "copy_message", "delete_message",
      "pin_message", "unpin_message", "send_invoice",
    ],
  },
  {
    id: "ask",
    title: "پرسیدن از کاربر",
    icon: "chat",
    hint: "سؤال بپرسید و پاسخ را دریافت کنید",
    types: ["input_text", "input_number", "input_file", "form", "confirmation", "selection", "wait_input"],
  },
  {
    id: "decide",
    title: "تصمیم‌گیری",
    icon: "git-branch",
    hint: "شرط، مسیر جایگزین، تکرار و توقف",
    types: ["if_else", "switch", "compare", "logic_gate", "loop", "delay", "stop_flow", "error_handler"],
  },
  {
    id: "data",
    title: "ذخیره و مدیریت اطلاعات",
    icon: "data",
    hint: "ثبت در جدول، متغیرها، پروفایل و وضعیت کاربر",
    types: [
      "create_record", "get_record", "update_record", "delete_record", "query_records", "count_records",
      "set_variable", "get_variable", "update_variable",
      "register_user", "get_user", "update_profile", "user_tags", "user_status", "user_state",
      "admin_check", "block_user", "unblock_user", "list_ops", "object_ops",
    ],
  },
  {
    id: "connect",
    title: "اتصال به سرویس‌ها",
    icon: "plug",
    hint: "API بیرونی، هوش مصنوعی، تاریخ، زیرگردش‌کار و زمان‌بندی",
    types: ["http_request", "ai_request", "json_select", "date_time", "format_date", "schedule_task", "cancel_task", "call_subflow", "return", "custom_module"],
  },
  {
    id: "notify",
    title: "اطلاع‌رسانی و مدیریت",
    icon: "bell",
    hint: "اعلان به ادمین، ارسال همگانی و ثبت گزارش",
    types: ["notify_admin", "broadcast", "activity_log", "error_notify", "execution_summary", "admin_action"],
  },
];

export default function Library({ catalog, mode, open, mobile, recent = [], onClose, onAdd }: Props) {
  const [query, setQuery] = useState("");
  const [goal, setGoal] = useState<string>("all");
  const [techView, setTechView] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const specByType = useMemo(() => new Map(catalog.nodes.map((n) => [n.type, n])), [catalog.nodes]);
  const catByType = useMemo(() => {
    const byId = new Map(catalog.categories.map((c) => [c.id, c]));
    const m = new Map<string, { color: string; title: string }>();
    catalog.nodes.forEach((n) => {
      const c = byId.get(n.category);
      m.set(n.type, { color: c?.color || "#5b8cff", title: c?.title || "" });
    });
    return m;
  }, [catalog]);

  const allowed = (n: NodeSpec) => mode === "pro" || !n.advanced || showAdvanced;
  const q = query.trim().toLowerCase();

  const filtered = useMemo(() => {
    const list = catalog.nodes.filter((n) => {
      if (!allowed(n)) return false;
      if (!q) return true;
      return (
        n.title.toLowerCase().includes(q) ||
        n.description.toLowerCase().includes(q) ||
        n.keywords.toLowerCase().includes(q) ||
        n.type.toLowerCase().includes(q)
      );
    });
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalog.nodes, query, mode, showAdvanced]);

  const specsInGoal = (g: Goal): NodeSpec[] => {
    const out: NodeSpec[] = [];
    g.types.forEach((t) => {
      const s = specByType.get(t);
      if (s && allowed(s) && (!q || filtered.includes(s))) out.push(s);
    });
    return out;
  };

  const goalGroups = useMemo(() => {
    const used = new Set<string>();
    const groups = GOALS.map((g) => {
      const items = specsInGoal(g);
      g.types.forEach((t) => used.add(t));
      return { goal: g, items };
    });
    // Any node type not listed in a goal (future blocks) stays reachable.
    const rest = filtered.filter((n) => !used.has(n.type));
    if (rest.length) groups.push({ goal: { id: "other", title: "سایر بلوک‌ها", icon: "boxes", hint: "بلوک‌های بیشتر", types: [] }, items: rest });
    return groups;
  }, [filtered, specByType, mode, showAdvanced, q]);

  const recentSpecs = useMemo(
    () => recent.map((t) => specByType.get(t)).filter((s): s is NodeSpec => !!s && allowed(s)).slice(0, 4),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [recent, specByType, mode, showAdvanced]
  );

  const techGroups = useMemo(() => {
    const map = new Map<string, NodeSpec[]>();
    catalog.categories.forEach((c) => map.set(c.id, []));
    filtered.forEach((n) => {
      if (!map.has(n.category)) map.set(n.category, []);
      map.get(n.category)!.push(n);
    });
    return catalog.categories.map((c) => ({ cat: c, items: map.get(c.id) || [] })).filter((g) => g.items.length);
  }, [catalog.categories, filtered]);

  const hiddenAdvancedCount = useMemo(
    () => (mode === "simple" && !showAdvanced ? catalog.nodes.filter((n) => n.advanced).length : 0),
    [catalog.nodes, mode, showAdvanced]
  );

  if (!open) return null;

  const renderCard = (spec: NodeSpec) => {
    const meta = catByType.get(spec.type);
    const color = meta?.color || "#5b8cff";
    return (
      <button
        key={spec.type}
        className="lib-card"
        draggable
        onDragStart={(e) => {
          e.dataTransfer.setData("application/x-node-type", spec.type);
          e.dataTransfer.effectAllowed = "copy";
        }}
        onClick={() => onAdd(spec.type)}
        title={`افزودن «${spec.title}» به بوم`}
      >
        <span className="lib-card-icon" style={{ background: `${color}1f`, color }}>
          <Icon name={spec.icon} size={17} />
        </span>
        <span className="lib-card-body">
          <span className="lib-card-title">{spec.title}</span>
          <span className="lib-card-desc">{spec.description}</span>
        </span>
        {spec.requires ? <span className="lib-card-lock" title={spec.requires}>!</span> : null}
        <span className="lib-card-plus" aria-hidden="true">
          <Icon name="plus" size={14} strokeWidth={2.2} />
        </span>
      </button>
    );
  };

  const activeGoal = goal === "all" ? null : goalGroups.find((g) => g.goal.id === goal);
  const visibleGoals = activeGoal ? [activeGoal] : goalGroups;

  return (
    <aside className="library panel">
      <div className="panel-head">
        <div className="panel-title">
          <Icon name="boxes" size={17} />
          <span>کتابخانه بلوک‌ها</span>
        </div>
        <button className="icon-btn mobile-only" onClick={onClose} title="بستن" aria-label="بستن کتابخانه">
          <Icon name="x" size={16} />
        </button>
      </div>
      <div className="library-search">
        <Icon name="search" size={15} />
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="چه کاری انجام دهیم؟ جست‌وجو…" aria-label="جست‌وجوی بلوک" />
        {query && (
          <button className="icon-btn tiny" onClick={() => setQuery("")} title="پاک کردن">
            <Icon name="x" size={13} />
          </button>
        )}
      </div>

      <div className="lib-chips" role="tablist" aria-label="هدف‌ها">
        <button className={"lib-goal-chip" + (goal === "all" && !techView ? " active" : "")} onClick={() => { setGoal("all"); setTechView(false); setCollapsed({}); }}>
          <Icon name="sparkles" size={13} /> همه
        </button>
        {goalGroups.map((g) => (
          <button
            key={g.goal.id}
            className={"lib-goal-chip" + (goal === g.goal.id && !techView ? " active" : "")}
            onClick={() => { setGoal(g.goal.id); setTechView(false); }}
            title={g.goal.hint}
          >
            <Icon name={g.goal.icon} size={13} /> {g.goal.title}
          </button>
        ))}
        {mode === "pro" && (
          <button className={"lib-goal-chip" + (techView ? " active" : "")} onClick={() => setTechView((v) => !v)} title="نمایش بر اساس دسته‌بندی فنی">
            <Icon name="sliders" size={13} /> دسته‌بندی فنی
          </button>
        )}
      </div>
      <div className="lib-mode-row">
        <span className="lib-mode-note">
          {mode === "simple" ? "حالت ساده: فقط بلوک‌های کاربردی نمایش داده می‌شوند" : "حالت حرفه‌ای: همه بلوک‌ها فعال‌اند"}
        </span>
      </div>

      <div className="library-list">
        {filtered.length === 0 && (
          <div className="empty-note">
            <Icon name="search" size={24} />
            <p>بلوکی با این نام پیدا نشد. عبارت دیگری را امتحان کنید.</p>
          </div>
        )}

        {!q && !techView && activeGoal === null && recentSpecs.length > 0 && (
          <section className="lib-cat">
            <div className="lib-subhead">
              <Icon name="history" size={13} /> اخیراً استفاده‌شده
            </div>
            <div className="lib-cards">{recentSpecs.map(renderCard)}</div>
          </section>
        )}

        {techView ? (
          techGroups.map(({ cat, items }) => {
            const isCollapsed = collapsed["t:" + cat.id] && !q;
            return (
              <section key={cat.id} className="lib-cat">
                <button className="lib-cat-head" onClick={() => setCollapsed((c) => ({ ...c, ["t:" + cat.id]: !c["t:" + cat.id] }))}>
                  <span className="lib-cat-dot" style={{ background: cat.color }} />
                  <span className="lib-cat-title">{cat.title}</span>
                  <span className="lib-cat-count">{items.length}</span>
                  <Icon name={isCollapsed ? "chevron-down" : "chevron-up"} size={14} />
                </button>
                {!isCollapsed && <div className="lib-cards">{items.map(renderCard)}</div>}
              </section>
            );
          })
        ) : (
          visibleGoals.map(({ goal: g, items }) => {
            if (!items.length) return null;
            const isCollapsed = activeGoal === null && collapsed[g.id] && !q;
            return (
              <section key={g.id} className="lib-cat">
                <button
                  className="lib-cat-head"
                  onClick={() => setCollapsed((c) => ({ ...c, [g.id]: !c[g.id] }))}
                  title={g.hint}
                >
                  <span className="lib-cat-dot" style={{ background: "var(--accent)" }} />
                  <Icon name={g.icon} size={14} />
                  <span className="lib-cat-title">{g.title}</span>
                  <span className="lib-cat-count">{items.length}</span>
                  <Icon name={isCollapsed ? "chevron-down" : "chevron-up"} size={14} />
                </button>
                {!isCollapsed && <div className="lib-cards">{items.map(renderCard)}</div>}
              </section>
            );
          })
        )}

        {hiddenAdvancedCount > 0 && (
          <button className="btn ghost small full" onClick={() => setShowAdvanced(true)} style={{ marginTop: 6 }}>
            <Icon name="unlock" size={13} /> نمایش {hiddenAdvancedCount} بلوک پیشرفته دیگر
          </button>
        )}
      </div>
      <div className="library-foot">روی کارت بزنید یا آن را روی بوم بکشید.</div>
    </aside>
  );
}
