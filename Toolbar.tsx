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
};

const SAVE_LABEL: Record<string, string> = {
  saved: "ذخیره شد",
  saving: "در حال ذخیره...",
  dirty: "تغییرات ذخیره‌نشده",
  error: "خطا در ذخیره",
};

export default function Toolbar(props: Props) {
  const {
    projectName,
    onRename,
    saveStatus,
    saveError,
    canUndo,
    canRedo,
    onUndo,
    onRedo,
    mode,
    onModeChange,
    libraryOpen,
    onToggleLibrary,
    sidebarOpen,
    onToggleSidebar,
    onOpenCopilot,
    bottomOpen,
    activeBottom,
    onOpenBottom,
    onLiveTest,
    onPublish,
    onProjects,
    errorsCount,
    warningsCount,
    botActive,
    mobile,
    moreOpen,
    onOpenMore,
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
          <input
            className="project-name"
            value={projectName}
            onChange={(e) => onRename(e.target.value)}
            placeholder="نام پروژه"
            aria-label="نام پروژه"
          />
          <span className={`save-dot ${saveStatus}`} title={saveError || SAVE_LABEL[saveStatus]} aria-label={SAVE_LABEL[saveStatus]} />
        </div>
        <div className="mt-end">
          <button className="btn primary small publish-btn" onClick={onPublish} title="انتشار و نسخه‌ها">
            <Icon name={botActive ? "bolt" : "rocket"} size={15} />
            <span>{botActive ? "فعال" : "انتشار"}</span>
          </button>
          <button
            className={"icon-btn" + (moreOpen ? " active" : "")}
            onClick={onOpenMore}
            title="ابزارها و تنظیمات بیشتر"
            aria-label="ابزارها و تنظیمات بیشتر"
          >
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
          <span className="brand-name">Bot Studio</span>
        </button>
        <input
          className="project-name"
          value={projectName}
          onChange={(e) => onRename(e.target.value)}
          placeholder="نام پروژه"
          aria-label="نام پروژه"
        />
        <span className={`save-status ${saveStatus}`} title={saveError || SAVE_LABEL[saveStatus]}>
          <Icon
            name={saveStatus === "saving" ? "loader" : saveStatus === "error" ? "alert-triangle" : "check-circle"}
            size={14}
          />
          <span className="hide-sm">{SAVE_LABEL[saveStatus]}</span>
        </span>
      </div>

      <div className="toolbar-left">
        <div className="segmented hide-sm" role="tablist" aria-label="حالت ویرایش">
          <button
            className={mode === "simple" ? "active" : ""}
            onClick={() => onModeChange("simple")}
            title="حالت ساده: فقط تنظیمات ضروری"
          >
            ساده
          </button>
          <button
            className={mode === "pro" ? "active" : ""}
            onClick={() => onModeChange("pro")}
            title="حالت حرفه‌ای: داده‌ها، رویدادها و تنظیمات کامل"
          >
            حرفه‌ای
          </button>
        </div>

        <div className="tool-group">
          <button className="icon-btn hide-sm" onClick={onUndo} disabled={!canUndo} title="واگرد (Ctrl+Z)">
            <Icon name="undo" size={17} />
          </button>
          <button className="icon-btn hide-sm" onClick={onRedo} disabled={!canRedo} title="ازنو (Ctrl+Y)">
            <Icon name="redo" size={17} />
          </button>
        </div>

        <div className="tool-group">
          <button className={"btn ghost icon-only" + (libraryOpen ? " on" : "")} onClick={onToggleLibrary} title="کتابخانه بلوک‌ها">
            <Icon name="panel-right" size={17} />
            <span className="hide-sm">بلوک‌ها</span>
          </button>
          <button className={"btn ghost icon-only" + (sidebarOpen ? " on" : "")} onClick={onToggleSidebar} title="بازرسی تنظیمات">
            <Icon name="sliders" size={17} />
            <span className="hide-sm">بازرسی</span>
          </button>
          <button
            className={"btn ghost icon-only" + (sidebarOpen && activeBottom !== "simulator" ? "" : "")}
            onClick={onOpenCopilot}
            title="دستیار هوش مصنوعی (Copilot)"
          >
            <Icon name="sparkles" size={17} />
            <span className="hide-sm">Copilot</span>
          </button>
        </div>

        <div className="tool-group">
          <button
            className={"btn ghost icon-only" + (bottomOpen && activeBottom === "simulator" ? " on" : "")}
            onClick={() => onOpenBottom("simulator")}
            title="پیش‌نمایش و شبیه‌ساز"
          >
            <Icon name="eye" size={17} />
            <span className="hide-sm">پیش‌نمایش</span>
          </button>
          <button
            className={"btn ghost icon-only" + (bottomOpen && activeBottom === "diagnostics" ? " on" : "")}
            onClick={() => onOpenBottom("diagnostics")}
            title="عیب‌یابی و اعتبارسنجی"
          >
            <Icon name="bug" size={17} />
            <span className="hide-sm">عیب‌یابی</span>
            {(errorsCount > 0 || warningsCount > 0) && (
              <span className={"count-dot" + (errorsCount > 0 ? " err" : " warn")}>{errorsCount || warningsCount}</span>
            )}
          </button>
        </div>

        <div className="tool-group">
          <button className="btn ghost icon-only" onClick={onLiveTest} title="تست زنده با ربات واقعی">
            <Icon name="flask" size={17} />
            <span className="hide-sm">تست زنده</span>
          </button>
          <button className="btn primary" onClick={onPublish} title="انتشار و نسخه‌ها">
            <Icon name={botActive ? "bolt" : "rocket"} size={16} />
            <span className="hide-sm">{botActive ? "منتشرشده" : "انتشار"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
