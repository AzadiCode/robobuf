import type { EditorMode } from "./types";
import { Icon } from "./icons";

type Props = {
  projectName: string;
  onRename: (name: string) => void;
  saveStatus: "saved" | "saving" | "dirty" | "error";
  saveError?: string;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  mode: EditorMode;
  onModeChange: (m: EditorMode) => void;
  libraryOpen: boolean;
  onToggleLibrary: () => void;
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
  onOpenCopilot: () => void;
  bottomOpen: boolean;
  activeBottom: string;
  onOpenBottom: (tab: "simulator" | "diagnostics" | "data" | "versions" | "logs") => void;
  onLiveTest: () => void;
  onPublish: () => void;
  onProjects: () => void;
  errorsCount: number;
  warningsCount: number;
  botActive: boolean;
  mobile: boolean;
  moreOpen: boolean;
  onOpenMore: () => void;
  theme: "dark" | "light";
  onToggleTheme: () => void;
};

const SAVE_LABEL: Record<string, string> = {
  saved: "ذخیره شد",
  saving: "در حال ذخیره...",
  dirty: "ذخیره‌نشده",
  error: "خطا در ذخیره",
};

export default function Toolbar(props: Props) {
  const {
    projectName, onRename, saveStatus, saveError, canUndo, canRedo, onUndo, onRedo,
    mode, onModeChange, libraryOpen, onToggleLibrary, sidebarOpen, onToggleSidebar, onOpenCopilot,
    bottomOpen, activeBottom, onOpenBottom, onLiveTest, onPublish, onProjects,
    errorsCount, warningsCount, botActive, mobile, moreOpen, onOpenMore, theme, onToggleTheme,
  } = props;

  if (mobile) {
    return (
      <header className="toolbar mobile-top">
        <div className="mt-start">
          <button className="brand brand-mini" onClick={onProjects} title="پروژه‌ها و قالب‌ها" aria-label="پروژه‌ها و قالب‌ها">
            <span className="brand-logo">
              <Icon name="bot" size={18} />
            </span>
          </button>
          <input className="project-name" value={projectName} onChange={(e) => onRename(e.target.value)} placeholder="نام پروژه" aria-label="نام پروژه" />
          <span className={`save-dot ${saveStatus}`} title={saveError || SAVE_LABEL[saveStatus]} aria-label={SAVE_LABEL[saveStatus]} />
        </div>
        <div className="mt-end">
          <button className="btn primary small publish-btn" onClick={onPublish} title="انتشار و نسخه‌ها">
            <Icon name={botActive ? "bolt" : "rocket"} size={15} />
            <span>{botActive ? "فعال" : "انتشار"}</span>
          </button>
          <button className={"icon-btn" + (moreOpen ? " active" : "")} onClick={onOpenMore} title="ابزارها و تنظیمات بیشتر" aria-label="ابزارها و تنظیمات بیشتر">
            <Icon name="dots" size={19} />
          </button>
        </div>
      </header>
    );
  }

  return (
    <header className="toolbar">
      <div className="toolbar-right">
        <button className="brand" onClick={onProjects} title="پروژه‌ها و قالب‌ها">
          <span className="brand-logo">
            <Icon name="bot" size={19} />
          </span>
          <span className="brand-name">
            RoboBuf
            <small>Bot Studio</small>
          </span>
        </button>
        <input className="project-name" value={projectName} onChange={(e) => onRename(e.target.value)} placeholder="نام پروژه" aria-label="نام پروژه" />
        <span className={`save-status ${saveStatus}`} title={saveError || SAVE_LABEL[saveStatus]}>
          <Icon name={saveStatus === "saving" ? "loader" : saveStatus === "error" ? "alert-triangle" : "check-circle"} size={14} />
          <span className="hide-sm">{SAVE_LABEL[saveStatus]}</span>
        </span>
      </div>

      <div className="toolbar-left">
        <div className="segmented hide-sm" role="tablist" aria-label="حالت ویرایش">
          <button className={mode === "simple" ? "active" : ""} onClick={() => onModeChange("simple")} title="حالت ساده: فقط تنظیمات ضروری">
            <Icon name="star" size={13} /> ساده
          </button>
          <button className={mode === "pro" ? "active" : ""} onClick={() => onModeChange("pro")} title="حالت حرفه‌ای: داده‌ها، رویدادها و تنظیمات کامل">
            <Icon name="bolt" size={13} /> حرفه‌ای
          </button>
        </div>

        <div className="tool-group hide-sm">
          <button className="icon-btn" onClick={onUndo} disabled={!canUndo} title="واگرد (Ctrl+Z)" aria-label="واگرد">
            <Icon name="undo" size={17} />
          </button>
          <button className="icon-btn" onClick={onRedo} disabled={!canRedo} title="ازنو (Ctrl+Y)" aria-label="ازنو">
            <Icon name="redo" size={17} />
          </button>
        </div>

        <div className="tool-group">
          <button className={"btn ghost icon-only hide-sm" + (libraryOpen ? " on" : "")} onClick={onToggleLibrary} title="کتابخانه بلوک‌ها">
            <Icon name="panel-right" size={16} />
            <span>بلوک‌ها</span>
          </button>
          <button className={"btn ghost icon-only hide-sm" + (sidebarOpen ? " on" : "")} onClick={onToggleSidebar} title="بازرسی تنظیمات">
            <Icon name="sliders" size={16} />
            <span>تنظیمات</span>
          </button>
          <button className={"btn ghost icon-only hide-sm" + (sidebarOpen ? " on" : "")} onClick={onOpenCopilot} title="دستیار هوش مصنوعی (Copilot)">
            <Icon name="sparkles" size={16} />
            <span>Copilot</span>
          </button>
        </div>

        <div className="tool-group">
          <button className={"btn ghost icon-only hide-sm" + (bottomOpen && activeBottom === "simulator" ? " on" : "")} onClick={() => onOpenBottom("simulator")} title="پیش‌نمایش و شبیه‌ساز">
            <Icon name="eye" size={16} />
            <span>پیش‌نمایش</span>
          </button>
          <button className={"btn ghost icon-only" + (bottomOpen && activeBottom === "diagnostics" ? " on" : "")} onClick={() => onOpenBottom("diagnostics")} title="عیب‌یابی و اعتبارسنجی">
            <Icon name="bug" size={16} />
            <span className="hide-md">عیب‌یابی</span>
            {(errorsCount > 0 || warningsCount > 0) && <span className={"count-dot" + (errorsCount > 0 ? " err" : " warn")}>{errorsCount || warningsCount}</span>}
          </button>
          <button className="btn ghost icon-only" onClick={onToggleTheme} title={theme === "dark" ? "تم روشن" : "تم تیره"} aria-label="تغییر تم">
            <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
          </button>
        </div>

        <div className="tool-group">
          <button className="btn ghost icon-only hide-md" onClick={onLiveTest} title="تست زنده با ربات واقعی">
            <Icon name="flask" size={16} />
            <span>تست زنده</span>
          </button>
          <button className="btn primary" onClick={onPublish} title="انتشار و نسخه‌ها">
            <Icon name={botActive ? "bolt" : "rocket"} size={15} />
            <span>{botActive ? "منتشرشده" : "انتشار"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
