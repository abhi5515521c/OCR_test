import { ScanText, Moon, Sun } from 'lucide-react';

export default function Header({ darkMode, onToggleDark }) {
  return (
    <header className="sticky top-0 z-50 backdrop-blur-md bg-[var(--color-bg)]/80 border-b border-[var(--color-border)] transition-colors duration-300">
      <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
        {/* Logo */}
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center shadow-sm">
            <ScanText className="w-5 h-5 text-white" />
          </div>
          <span className="font-bold text-lg tracking-tight text-[var(--color-text)]">
            OCR<span className="text-primary-600 dark:text-primary-400">.</span>io
          </span>
        </div>

        {/* Dark mode toggle */}
        <button
          id="dark-mode-toggle"
          onClick={onToggleDark}
          aria-label="Toggle dark mode"
          className="w-9 h-9 rounded-xl flex items-center justify-center
                     border border-[var(--color-border)] text-[var(--color-muted)]
                     hover:bg-surface-100 dark:hover:bg-white/5
                     hover:text-[var(--color-text)] active:scale-90
                     transition-all duration-150"
        >
          {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>
      </div>
    </header>
  );
}
