import type { CSSProperties } from "react";

// آیکون‌های خطی ساده (SVG داخلی، بدون وابستگی بیرونی)
const P: Record<string, string[]> = {
  play: ["M7 4l13 8-13 8V4z"],
  terminal: ["M4 6h16v12H4z", "M8 10l3 2-3 2", "M13 14h3"],
  message: ["M4 5h16v11H9l-5 4V5z"],
  click: ["M9 3l10 8-5 1 3 6-2 1-3-6-3 3V3z"],
  "user-plus": ["M9 11a4 4 0 100-8 4 4 0 000 8z", "M2 21c0-4 3-6 7-6s7 2 7 6", "M19 8v6", "M16 11h6"],
  "user-minus": ["M9 11a4 4 0 100-8 4 4 0 000 8z", "M2 21c0-4 3-6 7-6s7 2 7 6", "M16 11h6"],
  clock: ["M12 3a9 9 0 100 18 9 9 0 000-18z", "M12 7v5l3 2"],
  webhook: ["M12 3v6", "M5 21a4 4 0 100-8 4 4 0 000 8z", "M19 21a4 4 0 100-8 4 4 0 000 8z", "M8 17h8", "M12 9l-5 6", "M12 9l5 6"],
  send: ["M21 3L10 14", "M21 3l-7 18-4-7-7-4 18-7z"],
  edit: ["M4 20h4L20 8l-4-4L4 16v4z", "M14 6l4 4"],
  trash: ["M4 7h16", "M9 7V4h6v3", "M6 7l1 13h10l1-13", "M10 11v6", "M14 11v6"],
  forward: ["M4 12h14", "M13 6l6 6-6 6"],
  copy: ["M9 9h11v11H9z", "M5 15H4V4h11v1"],
  image: ["M4 5h16v14H4z", "M8 11a2 2 0 100-4 2 2 0 000 4z", "M4 17l5-5 4 4 3-3 4 4"],
  video: ["M3 6h12v12H3z", "M15 10l6-3v10l-6-3"],
  file: ["M6 3h8l4 4v14H6z", "M14 3v4h4"],
  music: ["M9 18V5l10-2v13", "M9 18a3 3 0 11-3-3 3 3 0 013 3z", "M19 16a3 3 0 11-3-3 3 3 0 013 3z"],
  "map-pin": ["M12 21s7-6 7-12a7 7 0 10-14 0c0 6 7 12 7 12z", "M12 11a2 2 0 100-4 2 2 0 000 4z"],
  contact: ["M4 5h16v14H4z", "M9 12a2 2 0 100-4 2 2 0 000 4z", "M6 16c1-2 5-2 6 0", "M15 9h3", "M15 13h3"],
  layers: ["M12 3l9 5-9 5-9-5 9-5z", "M3 13l9 5 9-5", "M3 17l9 5 9-5"],
  "check-circle": ["M12 3a9 9 0 100 18 9 9 0 000-18z", "M8 12l3 3 5-6"],
  pin: ["M9 3h6l-1 6 4 4H6l4-4-1-6z", "M12 13v8"],
  "pin-off": ["M9 3h6l-1 6 4 4H6l4-4-1-6z", "M12 13v8", "M3 3l18 18"],
  "credit-card": ["M3 6h18v12H3z", "M3 10h18"],
  "git-branch": ["M6 4v10", "M6 20a2 2 0 100-4 2 2 0 000 4z", "M6 8a2 2 0 100-4 2 2 0 000 4z", "M18 10a2 2 0 100-4 2 2 0 000 4z", "M18 10c0 4-12 2-12 6"],
  "list-tree": ["M4 5h6", "M4 12h6", "M4 19h6", "M14 5h6", "M14 12h6", "M14 19h6", "M10 5v14"],
  scale: ["M12 4v16", "M5 8h14", "M5 8l-3 6h6l-3-6z", "M19 8l-3 6h6l-3-6z", "M8 20h8"],
  sliders: ["M4 7h10", "M18 7h2", "M4 17h2", "M10 17h10", "M16 4v6", "M8 14v6"],
  timer: ["M12 8v5l3 2", "M9 2h6", "M12 4a8 8 0 100 16 8 8 0 000-16z"],
  repeat: ["M4 11V8a3 3 0 013-3h12", "M16 2l3 3-3 3", "M20 13v3a3 3 0 01-3 3H5", "M8 22l-3-3 3-3"],
  square: ["M6 6h12v12H6z"],
  boxes: ["M3 8l4-4 4 4-4 4-4-4z", "M13 8l4-4 4 4-4 4-4-4z", "M8 17l4-4 4 4-4 4-4-4z"],
  "corner-up-left": ["M9 14L4 9l5-5", "M4 9h11a4 4 0 010 8h-3"],
  hourglass: ["M6 3h12", "M6 21h12", "M7 3c0 6 10 6 10 9s-10 3-10 9", "M17 3c0 6-10 6-10 9s10 3 10 9"],
  "alert-triangle": ["M12 3l10 18H2L12 3z", "M12 10v5", "M12 18h.01"],
  "plus-square": ["M4 4h16v16H4z", "M12 8v8", "M8 12h8"],
  search: ["M11 4a7 7 0 100 14 7 7 0 000-14z", "M16 16l5 5"],
  "edit-3": ["M4 20h4L20 8l-4-4L4 16v4z"],
  "trash-2": ["M4 7h16", "M9 7V4h6v3", "M6 7l1 13h10l1-13"],
  filter: ["M3 5h18l-7 8v6l-4 2v-8L3 5z"],
  hash: ["M5 9h14", "M5 15h14", "M10 4l-2 16", "M16 4l-2 16"],
  "user-check": ["M9 11a4 4 0 100-8 4 4 0 000 8z", "M2 21c0-4 3-6 7-6 2 0 4 .5 5 1.5", "M15 17l2 2 4-5"],
  user: ["M12 12a4 4 0 100-8 4 4 0 000 8z", "M4 21c0-4 3.5-7 8-7s8 3 8 7"],
  "user-cog": ["M9 11a4 4 0 100-8 4 4 0 000 8z", "M2 21c0-4 3-6 7-6", "M17 14a3 3 0 100 6 3 3 0 000-6z", "M17 11v2", "M17 21v-2", "M14 16h2", "M18 16h2"],
  tag: ["M3 12V4h8l10 10-8 8L3 12z", "M7 8h.01"],
  activity: ["M3 12h4l3-8 4 16 3-8h4"],
  bookmark: ["M6 3h12v18l-6-4-6 4V3z"],
  "shield-check": ["M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6l8-3z", "M9 12l2 2 4-4"],
  ban: ["M12 3a9 9 0 100 18 9 9 0 000-18z", "M5 5l14 14"],
  unlock: ["M6 11h12v9H6z", "M8 11V8a4 4 0 017-2"],
  variable: ["M4 6c4 0 4 12 8 12", "M20 6c-4 0-4 12-8 12", "M4 12h16"],
  save: ["M4 4h13l3 3v13H4z", "M8 4v5h7V4", "M8 20v-6h8v6"],
  "refresh-cw": ["M20 11a8 8 0 00-14-5L4 8", "M4 4v4h4", "M4 13a8 8 0 0014 5l2-2", "M20 20v-4h-4"],
  list: ["M8 6h13", "M8 12h13", "M8 18h13", "M4 6h.01", "M4 12h.01", "M4 18h.01"],
  braces: ["M8 3c-2 0-3 1-3 3v3c0 1-1 2-2 3 1 1 2 2 2 3v3c0 2 1 3 3 3", "M16 3c2 0 3 1 3 3v3c0 1 1 2 2 3-1 1-2 2-2 3v3c0 2-1 3-3 3"],
  grid: ["M4 4h7v7H4z", "M13 4h7v7h-7z", "M4 13h7v7H4z", "M13 13h7v7h-7z"],
  "layout-grid": ["M4 4h16v16H4z", "M4 10h16", "M10 10v10"],
  "text-cursor-input": ["M5 4h3M5 20h3", "M7 4v16", "M12 8h8v8h-8z"],
  paperclip: ["M20 11l-8 8a5 5 0 01-7-7l8-8a3 3 0 014 4l-8 8a1 1 0 01-2-2l7-7"],
  "clipboard-list": ["M8 4h8v3H8z", "M6 5H4v16h16V5h-2", "M8 11h8", "M8 15h5"],
  "check-square": ["M4 4h16v16H4z", "M8 12l3 3 5-6"],
  "list-checks": ["M4 6l2 2 3-3", "M4 14l2 2 3-3", "M12 6h8", "M12 14h8"],
  globe: ["M12 3a9 9 0 100 18 9 9 0 000-18z", "M3 12h18", "M12 3c3 3 3 15 0 18", "M12 3c-3 3-3 15 0 18"],
  sparkles: ["M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2 2-5z", "M19 15l1 2 2 1-2 1-1 2-1-2-2-1 2-1 1-2z"],
  calendar: ["M4 6h16v15H4z", "M4 10h16", "M8 3v4", "M16 3v4"],
  "calendar-clock": ["M4 6h16v13H4z", "M4 10h16", "M8 3v4", "M16 3v4", "M12 13v3l2 1"],
  "calendar-plus": ["M4 6h16v15H4z", "M4 10h16", "M8 3v4", "M16 3v4", "M12 13v5", "M9.5 15.5h5"],
  "calendar-x": ["M4 6h16v15H4z", "M4 10h16", "M8 3v4", "M16 3v4", "M10 14l4 4", "M14 14l-4 4"],
  package: ["M3 8l9-4 9 4v8l-9 4-9-4V8z", "M3 8l9 4 9-4", "M12 12v8"],
  bell: ["M6 16V11a6 6 0 1112 0v5l2 2H4l2-2z", "M10 21h4"],
  megaphone: ["M3 10v4l12 5V5L3 10z", "M15 8c3 0 5 1 5 4s-2 4-5 4", "M7 15v4"],
  "file-text": ["M6 3h8l4 4v14H6z", "M14 3v4h4", "M9 12h6", "M9 16h6"],
  siren: ["M6 18v-5a6 6 0 1112 0v5", "M4 21h16", "M12 3V1", "M4 6L3 5", "M20 6l1-1"],
  "bar-chart": ["M4 20V10", "M10 20V4", "M16 20v-8", "M22 20H2"],
  "user-shield": ["M9 11a4 4 0 100-8 4 4 0 000 8z", "M2 21c0-4 3-6 7-6", "M17 13l4 1.5V18c0 2-2 3-4 4-2-1-4-2-4-4v-3.5L17 13z"],
  undo: ["M9 14L4 9l5-5", "M4 9h11a5 5 0 010 10h-4"],
  redo: ["M15 14l5-5-5-5", "M20 9H9a5 5 0 000 10h4"],
  x: ["M5 5l14 14", "M19 5L5 19"],
  plus: ["M12 5v14", "M5 12h14"],
  minus: ["M5 12h14"],
  check: ["M5 12l5 5 9-10"],
  "chevron-down": ["M6 9l6 6 6-6"],
  "chevron-up": ["M6 15l6-6 6 6"],
  "chevron-left": ["M15 6l-6 6 6 6"],
  "chevron-right": ["M9 6l6 6-6 6"],
  "zoom-in": ["M11 4a7 7 0 100 14 7 7 0 000-14z", "M16 16l5 5", "M8 11h6", "M11 8v6"],
  "zoom-out": ["M11 4a7 7 0 100 14 7 7 0 000-14z", "M16 16l5 5", "M8 11h6"],
  maximize: ["M4 9V4h5", "M20 9V4h-5", "M4 15v5h5", "M20 15v5h-5"],
  bot: ["M5 8h14v11H5z", "M12 4v4", "M9 13h.01", "M15 13h.01", "M9 16h6"],
  rocket: ["M12 3c4 2 6 6 6 11l-3 3h-6l-3-3c0-5 2-9 6-11z", "M9 20l-1 2", "M15 20l1 2", "M12 10a1 1 0 100-.01"],
  eye: ["M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z", "M12 15a3 3 0 100-6 3 3 0 000 6z"],
  flask: ["M9 3h6", "M10 3v6l-5 10a1.5 1.5 0 001.3 2h11.4A1.5 1.5 0 0019 19L14 9V3", "M7.5 15h9"],
  panels: ["M4 4h16v16H4z", "M9 4v16"],
  wand: ["M4 20L16 8", "M14 4l1 2 2 1-2 1-1 2-1-2-2-1 2-1 1-2z", "M19 12l.5 1 1 .5-1 .5-.5 1-.5-1-1-.5 1-.5.5-1z"],
  data: ["M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3z", "M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6", "M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"],
  history: ["M3 12a9 9 0 109-9", "M3 4v5h5", "M12 8v5l3 2"],
  bug: ["M8 6h8v10a4 4 0 01-8 0V6z", "M8 10H4", "M16 10h4", "M8 15H5", "M16 15h3", "M9 4l1 2", "M15 4l-1 2", "M12 16v5"],
  menu: ["M4 7h16", "M4 12h16", "M4 17h16"],
  link: ["M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1", "M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"],
  external: ["M14 4h6v6", "M20 4l-9 9", "M18 14v6H4V6h6"],
  info: ["M12 3a9 9 0 100 18 9 9 0 000-18z", "M12 11v6", "M12 8h.01"],
  power: ["M12 3v8", "M6 7a8 8 0 1012 0"],
  loader: ["M12 3v4", "M12 17v4", "M3 12h4", "M17 12h4", "M5.6 5.6l2.8 2.8", "M15.6 15.6l2.8 2.8", "M18.4 5.6l-2.8 2.8", "M8.4 15.6l-2.8 2.8"],
  "play-circle": ["M12 3a9 9 0 100 18 9 9 0 000-18z", "M10 8l6 4-6 4V8z"],
  stop: ["M6 6h12v12H6z"],
  table: ["M4 5h16v14H4z", "M4 10h16", "M4 15h16", "M10 5v14"],
  folder: ["M3 6h7l2 2h9v11H3V6z"],
  "arrow-right": ["M4 12h16", "M14 6l6 6-6 6"],
  "arrow-left": ["M20 12H4", "M10 6l-6 6 6 6"],
  shield: ["M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6l8-3z"],
  bolt: ["M13 2L4 14h7l-1 8 9-12h-7l1-8z"],
  chat: ["M4 5h16v11H9l-5 4V5z", "M8 10h8", "M8 13h5"],
  plug: ["M9 3v6", "M15 3v6", "M7 9h10v3a5 5 0 01-10 0V9z", "M12 17v4"],
  user2: ["M12 12a4 4 0 100-8 4 4 0 000 8z", "M4 21c0-4 3.5-7 8-7s8 3 8 7"],
  dots: ["M5 12h.01", "M12 12h.01", "M19 12h.01"],
  "panel-left": ["M4 4h16v16H4z", "M10 4v16"],
  "panel-right": ["M4 4h16v16H4z", "M14 4v16"],
};

export function Icon({
  name,
  size = 18,
  className = "",
  style,
  strokeWidth = 1.8,
}: {
  name: string;
  size?: number;
  className?: string;
  style?: CSSProperties;
  strokeWidth?: number;
}) {
  const paths = P[name] || P.dots;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`icon ${className}`}
      style={style}
      aria-hidden="true"
    >
      {paths.map((d, i) => (
        <path key={i} d={d} />
      ))}
    </svg>
  );
}
