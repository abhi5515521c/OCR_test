import { useState, useEffect } from 'react';
import Header from './components/Header.jsx';
import UploadSection from './components/UploadSection.jsx';
import ResultsSection from './components/ResultsSection.jsx';

export default function App() {
  const [darkMode, setDarkMode] = useState(() => {
    return localStorage.getItem('theme') === 'dark' ||
      (!localStorage.getItem('theme') && window.matchMedia('(prefers-color-scheme: dark)').matches);
  });

  const [ocrState, setOcrState] = useState({
    status: 'idle',  // idle | loading | success | error
    imageFile: null,
    imageUrl: null,
    fileType: 'image', // 'image' | 'pdf'
    text: '',
    results: [],
    wordCount: 0,
    pageCount: 1,
    error: null,
  });

  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
    }
  }, [darkMode]);

  const handleReset = () => {
    if (ocrState.imageUrl) URL.revokeObjectURL(ocrState.imageUrl);
    setOcrState({ status: 'idle', imageFile: null, imageUrl: null, fileType: 'image', text: '', results: [], wordCount: 0, pageCount: 1, error: null });
  };

  return (
    <div className="min-h-dvh flex flex-col bg-[var(--color-bg)] transition-colors duration-300">
      <Header darkMode={darkMode} onToggleDark={() => setDarkMode(d => !d)} />

      <main className="flex-1 w-full max-w-6xl mx-auto px-4 py-10 sm:py-14">
        {ocrState.status === 'idle' && (
          <UploadSection onOcrStateChange={setOcrState} />
        )}

        {(ocrState.status === 'loading' || ocrState.status === 'success' || ocrState.status === 'error') && (
          <ResultsSection state={ocrState} onReset={handleReset} />
        )}
      </main>

      <footer className="py-6 text-center text-xs text-[var(--color-muted)]">
        Powered by&nbsp;
        <span className="font-semibold text-primary-600 dark:text-primary-400">PaddleOCR</span>
        &nbsp;·&nbsp;Built with React + FastAPI
      </footer>
    </div>
  );
}
