import { useStore } from '../store/useStore';

export type ThemeMode = 'dark' | 'light';

export const THEME_STORAGE_KEY = 'algotrade_theme_v1';

export function loadSavedTheme(): ThemeMode {
  try {
    const raw = localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === 'light' || raw === 'dark') return raw;
  } catch {
    // ignore storage failures
  }
  return 'dark';
}

export function applyThemeToDom(theme: ThemeMode): void {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  root.classList.toggle('light', theme === 'light');
  root.classList.toggle('dark', theme === 'dark');
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
}

export interface ChartPalette {
  bgPrimary: string;
  bgSecondary: string;
  bgCard: string;
  border: string;
  grid: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  profit: string;
  loss: string;
  warning: string;
  accent: string;
  neutralSlice: string;
  volUp: string;
  volDown: string;
}

export const CHART_PALETTES: Record<ThemeMode, ChartPalette> = {
  dark: {
    bgPrimary: '#0a0e17',
    bgSecondary: '#111827',
    bgCard: '#1a1f2e',
    border: '#2d3748',
    grid: '#1e293b',
    textPrimary: '#f8fafc',
    textSecondary: '#94a3b8',
    textMuted: '#64748b',
    profit: '#00d4aa',
    loss: '#ff6b6b',
    warning: '#ffd93d',
    accent: '#4ecdc4',
    neutralSlice: '#334155',
    volUp: 'rgba(0, 212, 170, 0.35)',
    volDown: 'rgba(255, 107, 107, 0.35)',
  },
  light: {
    bgPrimary: '#f1f5f9',
    bgSecondary: '#ffffff',
    bgCard: '#ffffff',
    border: '#cbd5e1',
    grid: '#e2e8f0',
    textPrimary: '#0f172a',
    textSecondary: '#475569',
    textMuted: '#64748b',
    profit: '#059669',
    loss: '#dc2626',
    warning: '#d97706',
    accent: '#0d9488',
    neutralSlice: '#cbd5e1',
    volUp: 'rgba(5, 150, 105, 0.30)',
    volDown: 'rgba(220, 38, 38, 0.30)',
  },
};

export function useChartTheme(): ChartPalette {
  const theme = useStore((s) => s.theme);
  return CHART_PALETTES[theme];
}
