import type { GameSlice } from "./types.ts";
import type { StoryFontSize, UiTheme } from "../api/client.ts";

export interface UiSlice {
  settleWarnings: string[];
  error: string | null;
  storyPixelFont: boolean;
  storyFontSize: StoryFontSize;
  uiFontScale: number;
  uiTheme: UiTheme;
  toggleStoryPixelFont: () => void;
  setStoryFontSize: (size: StoryFontSize) => void;
  cycleStoryFontSize: () => void;
  setUiFontScale: (scalePct: number) => void;
  stepUiFontScale: (delta: number) => void;
  toggleUiTheme: () => void;
  clearError: () => void;
  clearWarnings: () => void;
}

const FONT_SIZE_KEY = "douluo_story_font_size";
const UI_FONT_SCALE_KEY = "douluo_ui_font_scale";
const THEME_KEY = "douluo_ui_theme";
const FONT_SIZE_ORDER: StoryFontSize[] = ["sm", "md", "lg", "xl"];
const DEFAULT_UI_FONT_SCALE = 115;

function loadInitialFontSize(): StoryFontSize {
  try {
    const v = localStorage.getItem(FONT_SIZE_KEY);
    if (v === "sm" || v === "md" || v === "lg" || v === "xl") return v;
  } catch {
    // ignore
  }
  return "md";
}

function loadInitialUiFontScale(): number {
  try {
    const raw = localStorage.getItem(UI_FONT_SCALE_KEY);
    if (raw) {
      const n = Number(raw);
      if (Number.isFinite(n) && n >= 85 && n <= 150) {
        return Math.round(n);
      }
    }
  } catch {
    // ignore
  }
  return DEFAULT_UI_FONT_SCALE;
}

function applyUiFontScaleToDom(scalePct: number) {
  if (typeof document !== "undefined") {
    const clamped = Math.max(85, Math.min(150, Math.round(scalePct)));
    document.documentElement.style.setProperty("--px-ui-scale", String(clamped / 100));
  }
}

function loadInitialTheme(): UiTheme {
  try {
    const v = localStorage.getItem(THEME_KEY);
    if (v === "bright" || v === "dark") return v;
  } catch {
    // ignore
  }
  return "bright";
}

function applyThemeToDom(theme: UiTheme) {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
}

const initialTheme = loadInitialTheme();
applyThemeToDom(initialTheme);
const initialUiFontScale = loadInitialUiFontScale();
applyUiFontScaleToDom(initialUiFontScale);

export const createUiSlice: GameSlice<UiSlice> = (set, get) => ({
  settleWarnings: [],
  error: null,
  storyPixelFont: false,
  storyFontSize: loadInitialFontSize(),
  uiFontScale: initialUiFontScale,
  uiTheme: initialTheme,

  toggleStoryPixelFont: () => set((state) => ({ storyPixelFont: !state.storyPixelFont })),
  setStoryFontSize: (size: StoryFontSize) => {
    try {
      localStorage.setItem(FONT_SIZE_KEY, size);
    } catch {
      // ignore
    }
    set({ storyFontSize: size });
  },
  cycleStoryFontSize: () => {
    const cur = get().storyFontSize;
    const next = FONT_SIZE_ORDER[(FONT_SIZE_ORDER.indexOf(cur) + 1) % FONT_SIZE_ORDER.length];
    get().setStoryFontSize(next);
  },
  setUiFontScale: (scalePct: number) => {
    const clamped = Math.max(85, Math.min(150, Math.round(scalePct)));
    try {
      localStorage.setItem(UI_FONT_SCALE_KEY, String(clamped));
    } catch {
      // ignore
    }
    applyUiFontScaleToDom(clamped);
    set({ uiFontScale: clamped });
  },
  stepUiFontScale: (delta: number) => {
    get().setUiFontScale(get().uiFontScale + delta);
  },
  toggleUiTheme: () => {
    const next: UiTheme = get().uiTheme === "bright" ? "dark" : "bright";
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // ignore
    }
    applyThemeToDom(next);
    set({ uiTheme: next });
  },
  clearError: () => set({ error: null }),
  clearWarnings: () => set({ settleWarnings: [] }),
});
