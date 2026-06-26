import { useState, useRef } from 'react';
import {
  ArrowLeft, Copy, Download, Check, AlertCircle,
  FileText, Hash, Layers, BookOpen, FileSearch
} from 'lucide-react';
import toast from 'react-hot-toast';
import ImageCanvas from './ImageCanvas.jsx';

export default function ResultsSection({ state, onReset }) {
  const { status, imageUrl, imageFile, fileType, text, results, wordCount, pageCount, error } = state;
  const [copied, setCopied] = useState(false);
  const [activeTab, setActiveTab] = useState('text'); // 'text' | 'details'
  const textRef = useRef(null);

  const isPdf = fileType === 'pdf';

  const handleCopy = async () => {
    if (!text) return;
    await navigator.clipboard.writeText(text);
    setCopied(true);
    toast.success('Copied to clipboard!');
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    if (!text) return;
    const blob = new Blob([text], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    const baseName = imageFile
      ? imageFile.name.replace(/\.[^.]+$/, '')
      : `ocr-result-${Date.now()}`;
    a.download = `${baseName}-ocr.txt`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast.success('Downloaded!');
  };

  const isLoading = status === 'loading';
  const isError   = status === 'error';
  const isSuccess = status === 'success';

  return (
    <div className="animate-slide-up space-y-6">
      {/* Top bar */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <button
            id="btn-upload-again"
            onClick={onReset}
            className="btn-ghost text-[var(--color-text)]"
          >
            <ArrowLeft className="w-4 h-4" />
            Upload another
          </button>

          {imageFile && (
            <span className="hidden sm:inline-flex items-center gap-2 text-sm text-[var(--color-muted)] truncate max-w-xs">
              {isPdf
                ? <BookOpen className="w-4 h-4 shrink-0 text-red-500" />
                : <FileText className="w-4 h-4 shrink-0 text-primary-500" />
              }
              {imageFile.name}
            </span>
          )}
        </div>

        {isSuccess && (
          <div className="flex items-center gap-2">
            {/* Page count badge – only for PDFs */}
            {isPdf && pageCount > 0 && (
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-xs font-medium border border-red-200/50 dark:border-red-700/40">
                <BookOpen className="w-3 h-3" />
                {pageCount} {pageCount === 1 ? 'page' : 'pages'}
              </div>
            )}
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-50 dark:bg-primary-900/20 text-primary-700 dark:text-primary-300 text-xs font-medium border border-primary-200/50 dark:border-primary-700/40">
              <Hash className="w-3 h-3" />
              {wordCount} words · {results.length} blocks
            </div>
            <button id="btn-copy" onClick={handleCopy} className="btn-ghost text-[var(--color-text)]">
              {copied ? <Check className="w-4 h-4 text-emerald-500" /> : <Copy className="w-4 h-4" />}
              {copied ? 'Copied!' : 'Copy'}
            </button>
            <button id="btn-download" onClick={handleDownload} className="btn-primary">
              <Download className="w-4 h-4" />
              Download TXT
            </button>
          </div>
        )}
      </div>

      {/* Main panel */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 min-h-[520px]">
        {/* ── Left: Image / PDF Preview ────────────────────────────────── */}
        <div className="glass-card overflow-hidden flex flex-col">
          <div className="px-5 py-3 border-b border-[var(--color-border)] flex items-center gap-2">
            <Layers className="w-4 h-4 text-primary-500" />
            <span className="text-sm font-semibold text-[var(--color-text)]">
              {isPdf ? 'PDF Document' : 'Original Image'}
            </span>
            {isSuccess && (
              <span className="ml-auto text-xs text-emerald-500 font-medium flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                OCR complete
              </span>
            )}
          </div>

          <div className="flex-1 flex items-center justify-center p-4 min-h-[400px] bg-[repeating-conic-gradient(#e2e8f020_0%_25%,transparent_0%_50%)] dark:bg-[repeating-conic-gradient(#ffffff05_0%_25%,transparent_0%_50%)] bg-[length:20px_20px]">
            {isPdf ? (
              /* PDF placeholder */
              <div className="flex flex-col items-center justify-center gap-4 text-center px-6">
                <div className="w-20 h-20 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center shadow-sm">
                  <FileSearch className="w-10 h-10 text-red-500" />
                </div>
                <div className="space-y-1">
                  <p className="font-semibold text-[var(--color-text)]">{imageFile?.name}</p>
                  {isLoading && (
                    <p className="text-sm text-[var(--color-muted)] animate-pulse">
                      Converting pages and running OCR…
                    </p>
                  )}
                  {isSuccess && (
                    <p className="text-sm text-[var(--color-muted)]">
                      {pageCount} {pageCount === 1 ? 'page' : 'pages'} · {results.length} text blocks extracted
                    </p>
                  )}
                </div>
                {isLoading && <div className="spinner mt-2" />}
              </div>
            ) : imageUrl ? (
              <ImageCanvas
                src={imageUrl}
                results={isSuccess ? results : []}
                showBoxes={isSuccess}
              />
            ) : (
              <div className="text-[var(--color-muted)] text-sm">No preview</div>
            )}
          </div>
        </div>

        {/* ── Right: Results ─────────────────────────────────────── */}
        <div className="glass-card overflow-hidden flex flex-col">
          {/* Tabs */}
          <div className="px-5 py-3 border-b border-[var(--color-border)] flex items-center gap-4">
            {[
              { key: 'text',    label: 'Extracted Text' },
              { key: 'details', label: `Details (${results.length})` },
            ].map(tab => (
              <button
                key={tab.key}
                id={`tab-${tab.key}`}
                onClick={() => setActiveTab(tab.key)}
                className={`text-sm font-semibold pb-px border-b-2 transition-colors duration-150 ${
                  activeTab === tab.key
                    ? 'border-primary-500 text-primary-600 dark:text-primary-400'
                    : 'border-transparent text-[var(--color-muted)] hover:text-[var(--color-text)]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex-1 p-5 overflow-auto min-h-[400px]">
            {/* Loading */}
            {isLoading && (
              <div className="h-full flex flex-col items-center justify-center gap-4 text-[var(--color-muted)]">
                <div className="spinner" />
                <p className="text-sm font-medium animate-pulse">
                  {isPdf ? 'Processing PDF pages…' : 'Extracting text…'}
                </p>
              </div>
            )}

            {/* Error */}
            {isError && (
              <div className="h-full flex flex-col items-center justify-center gap-4 animate-fade-in">
                <div className="w-14 h-14 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center">
                  <AlertCircle className="w-7 h-7 text-red-500" />
                </div>
                <div className="text-center space-y-1">
                  <p className="font-semibold text-[var(--color-text)]">OCR Failed</p>
                  <p className="text-sm text-[var(--color-muted)] max-w-xs">{error}</p>
                </div>
              </div>
            )}

            {/* Success — Text tab */}
            {isSuccess && activeTab === 'text' && (
              <div className="h-full animate-fade-in flex flex-col gap-3">
                {text ? (
                  <textarea
                    ref={textRef}
                    id="extracted-text"
                    readOnly
                    value={text}
                    className="flex-1 w-full min-h-[350px] resize-none bg-surface-50 dark:bg-white/3 border border-[var(--color-border)] rounded-xl px-4 py-3 text-sm text-[var(--color-text)] font-mono leading-relaxed focus:outline-none focus:ring-2 focus:ring-primary-500/40"
                  />
                ) : (
                  <div className="h-full flex items-center justify-center text-[var(--color-muted)] text-sm">
                    No text detected in the {isPdf ? 'PDF' : 'image'}.
                  </div>
                )}
              </div>
            )}

            {/* Success — Details tab */}
            {isSuccess && activeTab === 'details' && (
              <div className="space-y-2 animate-fade-in">
                {results.length === 0 ? (
                  <p className="text-sm text-[var(--color-muted)]">No blocks detected.</p>
                ) : (
                  results.map((r, i) => (
                    <DetailRow key={i} index={i} result={r} showPage={isPdf} />
                  ))
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function confidenceClass(conf) {
  if (conf >= 0.85) return 'confidence-high';
  if (conf >= 0.6)  return 'confidence-medium';
  return 'confidence-low';
}

function DetailRow({ index, result, showPage }) {
  return (
    <div className="flex items-start gap-3 p-3 rounded-xl border border-[var(--color-border)] bg-surface-50 dark:bg-white/3 hover:bg-surface-100 dark:hover:bg-white/5 transition-colors duration-150">
      <span className="text-xs text-[var(--color-muted)] font-mono w-6 shrink-0 pt-0.5">{index + 1}</span>
      <p className="flex-1 text-sm text-[var(--color-text)] break-words">{result.text}</p>
      {showPage && result.page != null && (
        <span className="text-xs text-[var(--color-muted)] bg-surface-100 dark:bg-white/10 px-2 py-0.5 rounded-md shrink-0 font-medium">
          p.{result.page}
        </span>
      )}
      <span className={`confidence-badge ${confidenceClass(result.confidence)} shrink-0`}>
        {(result.confidence * 100).toFixed(1)}%
      </span>
    </div>
  );
}
