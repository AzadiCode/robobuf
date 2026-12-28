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
  onSave: () => void;
  onArrange: () => void;
};

const SAVE_LABEL: Record<string, string> = {
  saved: "ذخیره شد",
  saving: "در حال ذخیره…",
  dirty: "ذخیره‌نشده",
  error: "ذخیره نشد",
};

export default function Toolbar(props: Props) {
  const {
    projectName, onRename, saveStatus, saveError, canUndo, canRedo, onUndo, onRedo,
    onOpenBottom, onOpenMore, errorsCount, onSave, onArrange, onProjects,
  } = props;

  return (
    <header className="toolbar sample-top">
      <div className="tb-title">
        <input
          className="tb-name"
          value={projectName}
          onChange={(e) => onRename(e.target.value)}
          placeholder="نام پروژه"
          aria-label="نام پروژه"
        />
        <button className={"tb-save " + saveStatus} onClick={onSave} title={saveError || SAVE_LABEL[saveStatus]}>
          {SAVE_LABEL[saveStatus]}
        </button>
        <button className="tb-logo" onClick={onProjects} title="پروژه‌ها و قالب‌ها" aria-label="پروژه‌ها">
          <Icon name="bot" size={16} />
        </button>
      </div>

      <div className="tb-actions">
        <button className="tb-btn" onClick={onUndo} disabled={!canUndo} title="واگرد (Ctrl+Z)" aria-label="واگرد">
          <Icon name="undo" size={16} />
        </button>
        <button className="tb-btn" onClick={onRedo} disabled={!canRedo} title="ازنو (Ctrl+Y)" aria-label="ازنو">
          <Icon name="redo" size={16} />
        </button>
        <button
          className={"tb-btn tb-chk" + (errorsCount > 0 ? " err" : "")}
          onClick={() => onOpenBottom("diagnostics")}
          title="بررسی ربات"
        >
          {errorsCount > 0 ? `⚠ ${errorsCount}` : "✓ سالم"}
        </button>
        <button className="tb-btn" onClick={onArrange} title="مرتب کردن بلوک‌ها">
          مرتب
        </button>
        <button className="tb-btn" onClick={onSave} title="ذخیره (Ctrl+S)">
          ذخیره
        </button>
        <button className="tb-btn go" onClick={() => onOpenBottom("simulator")} title="تست ربات">
          تست ربات
        </button>
        <button className="tb-btn dots" onClick={onOpenMore} title="بیشتر" aria-label="بیشتر">
          ⋯
        </button>
      </div>
    </header>
  );
}
