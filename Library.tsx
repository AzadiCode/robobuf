import { useMemo, useState } from "react";
import type { Catalog, EditorMode, NodeSpec } from "./types";
import { Icon } from "./icons";

type Props = {
  catalog: Catalog;
  mode: EditorMode;
  open: boolean;
  mobile?: boolean;
  onClose: () => void;
  onAdd: (type: string) => void;
};

export default function Library({ catalog, mode, open, mobile, onClose, onAdd }: Props) {
  const [query, setQuery] = useState("");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [catFilter, setCatFilter] = useState<string>("all");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return catalog.nodes.filter((n) => {
      if (mode === "simple" && n.advanced && !showAdvanced) return false;
      if (!q) return true;
      return (
        n.title.toLowerCase().includes(q) ||
        n.description.toLowerCase().includes(q) ||
        n.keywords.toLowerCase().includes(q) ||
        n.type.toLowerCase().includes(q)
      );
    });
  }, [catalog.nodes, query, mode, showAdvanced]);

  const grouped = useMemo(() => {
    const map = new Map<string, NodeSpec[]>();
    catalog.categories.forEach((c) => map.set(c.id, []));
    filtered.forEach((n) => {
      if (!map.has(n.category)) map.set(n.category, []);
      map.get(n.category)!.push(n);
    });
    return map;
  }, [catalog.categories, filtered]);

  const hiddenAdvancedCount = useMemo(
    () => (mode === "simple" && !showAdvanced ? catalog.nodes.filter((n) => n.advanced).length : 0),
    [catalog.nodes, mode, showAdvanced]
  );

  if (!open) return null;

  const visibleCats = mobile && catFilter !== "all" ? catalog.categories.filter((c) => c.id === catFilter) : catalog.categories;

  return (
    <aside className="library panel">
      <div className="panel-head">
        <div className="panel-title">
          <Icon name="boxes" size={17} />
          <span>کتابخانه بلوک‌ها</span>
        </div>
        <button className="icon-btn mobile-only" onClick={onClose} title="بستن">
          <Icon name="x" size={16} />
        </button>
      </div>
      <div className="library-search">
        <Icon name="search" size={15} />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="جست‌وجوی بلوک..."
          aria-label="جست‌وجوی بلوک"
        />
        {query && (
          <button className="icon-btn tiny" onClick={() => setQuery("")} title="پاک کردن">
            <Icon name="x" size={13} />
          </button>
        )}
      </div>
      {mobile && (
        <div className="lib-chips" role="tablist" aria-label="دسته‌بندی بلوک‌ها">
          <button className={"lib-chip" + (catFilter === "all" && !query ? " active" : "")} onClick={() => { setCatFilter("all"); setCollapsed({}); }}>
            همه
          </button>
          {catalog.categories.map((c) => {
            const count = catalog.nodes.filter((n) => n.category === c.id && (mode === "pro" || !n.advanced || showAdvanced)).length;
            if (!count) return null;
            return (
              <button
                key={c.id}
                className={"lib-chip" + (catFilter === c.id ? " active" : "")}
                onClick={() => setCatFilter(c.id)}
              >
                {c.title}
              </button>
            );
          })}
        </div>
      )}
      <div className="library-list">
        {filtered.length === 0 && (
          <div className="empty-note">
            <Icon name="search" size={22} />
            <p>بلوکی با این نام پیدا نشد.</p>
          </div>
        )}
        {visibleCats.map((cat) => {
          const items = grouped.get(cat.id) || [];
          if (!items.length) return null;
          const isCollapsed = collapsed[cat.id] && !query && !(mobile && catFilter === cat.id);
          return (
            <section key={cat.id} className="lib-cat">
              <button className="lib-cat-head" onClick={() => setCollapsed((c) => ({ ...c, [cat.id]: !c[cat.id] }))}>
                <span className="lib-cat-dot" style={{ background: cat.color }} />
                <span className="lib-cat-title">{cat.title}</span>
                <span className="lib-cat-count">{items.length}</span>
                <Icon name={isCollapsed ? "chevron-down" : "chevron-up"} size={14} />
              </button>
              {!isCollapsed && (
                <div className="lib-cards">
                  {items.map((spec) => (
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
                      <span className="lib-card-icon" style={{ background: `${cat.color}1f`, color: cat.color }}>
                        <Icon name={spec.icon} size={17} />
                      </span>
                      <span className="lib-card-body">
                        <span className="lib-card-title">{spec.title}</span>
                        <span className="lib-card-desc">{spec.description}</span>
                      </span>
                      {spec.requires ? <span className="lib-card-lock" title={spec.requires}>!</span> : null}
                    </button>
                  ))}
                </div>
              )}
            </section>
          );
        })}
        {hiddenAdvancedCount > 0 && (
          <button className="btn ghost small full" onClick={() => setShowAdvanced(true)}>
            نمایش {hiddenAdvancedCount} بلوک پیشرفته دیگر
          </button>
        )}
      </div>
      <div className="library-foot">برای افزودن، روی کارت بزنید یا آن را روی بوم بکشید.</div>
    </aside>
  );
}
