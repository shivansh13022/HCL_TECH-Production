import { Moon, Sun } from "lucide-react";
import { useTheme } from "../context/ThemeContext";

export function ThemeToggle() {
  const { theme, toggleTheme, label } = useTheme();

  return (
    <button
      type="button"
      onClick={toggleTheme}
      title={`Theme: ${label}`}
      aria-label={`Switch theme, current: ${label}`}
      className="inline-flex items-center gap-1.5 rounded-lg border border-edge bg-surface px-2.5 py-1 text-xs text-ink hover:bg-surface-alt"
    >
      {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
      <span className="hidden sm:inline">{label}</span>
    </button>
  );
}
