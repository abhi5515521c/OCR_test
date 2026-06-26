import { useCallback, useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { Upload, ImagePlus, FileImage, FileText, Loader2, AlertCircle } from 'lucide-react';
import toast from 'react-hot-toast';
import axios from 'axios';

const API_URL = 'http://localhost:8000';

const ACCEPT = {
  'image/png':       ['.png'],
  'image/jpeg':      ['.jpg', '.jpeg'],
  'image/webp':      ['.webp'],
  'application/pdf': ['.pdf'],
};

const IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/jpg', 'image/webp']);

export default function UploadSection({ onOcrStateChange }) {
  const [localError, setLocalError] = useState(null);

  const processFile = useCallback(async (file) => {
    setLocalError(null);

    const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');

    // For images, create a preview URL; for PDFs no inline preview
    const imageUrl = isPdf ? null : URL.createObjectURL(file);

    onOcrStateChange(prev => ({
      ...prev,
      status:    'loading',
      imageFile: file,
      imageUrl,
      fileType:  isPdf ? 'pdf' : 'image',
      text:      '',
      results:   [],
      pageCount: 1,
      error:     null,
    }));

    const formData = new FormData();
    formData.append('file', file);

    const endpoint = isPdf ? `${API_URL}/extract-pdf` : `${API_URL}/extract-text`;

    try {
      const { data } = await axios.post(endpoint, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 300_000, // 5 min for large PDFs
      });

      onOcrStateChange(prev => ({
        ...prev,
        status:    'success',
        text:      data.text      || '',
        results:   data.results   || [],
        wordCount: data.word_count || 0,
        pageCount: data.page_count || 1,
      }));

      const pages = data.page_count > 1 ? ` (${data.page_count} pages)` : '';
      toast.success(`Text extracted successfully!${pages}`);
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        err.message ||
        'Failed to extract text. Please try again.';
      onOcrStateChange(prev => ({ ...prev, status: 'error', error: message }));
      toast.error(message);
    }
  }, [onOcrStateChange]);

  const onDrop = useCallback((acceptedFiles, rejectedFiles) => {
    if (rejectedFiles.length > 0) {
      const msg = 'Only PNG, JPG, JPEG, WEBP images and PDF files are supported.';
      setLocalError(msg);
      toast.error(msg);
      return;
    }
    if (acceptedFiles.length === 0) return;
    processFile(acceptedFiles[0]);
  }, [processFile]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept:   ACCEPT,
    multiple: false,
    maxSize:  50 * 1024 * 1024, // 50 MB
  });

  return (
    <section className="animate-fade-in flex flex-col items-center gap-10">
      {/* Hero text */}
      <div className="text-center space-y-3 max-w-xl">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary-50 dark:bg-primary-900/30 text-primary-700 dark:text-primary-300 text-xs font-medium mb-2 border border-primary-200/50 dark:border-primary-700/40">
          <span className="w-1.5 h-1.5 rounded-full bg-primary-500 animate-pulse" />
          AI-Powered OCR
        </div>
        <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-[var(--color-text)]">
          OCR Text&nbsp;
          <span className="bg-gradient-to-r from-primary-500 to-indigo-500 bg-clip-text text-transparent">
            Extractor
          </span>
        </h1>
        <p className="text-base text-[var(--color-muted)]">
          Upload an image or PDF and extract text instantly with PaddleOCR.
          Supports handwritten, printed, and mixed content.
        </p>
      </div>

      {/* Drop zone */}
      <div
        {...getRootProps()}
        className={`dropzone-ring w-full max-w-2xl cursor-pointer group ${isDragActive ? 'active' : ''}`}
        id="upload-dropzone"
      >
        <input {...getInputProps()} id="file-input" />
        <div className="flex flex-col items-center justify-center gap-4 py-14 px-6 text-center">
          <div className={`w-16 h-16 rounded-2xl flex items-center justify-center transition-all duration-200
            ${isDragActive
              ? 'bg-primary-500 text-white scale-110 shadow-glow'
              : 'bg-primary-50 dark:bg-primary-900/20 text-primary-500 group-hover:scale-105'
            }`}
          >
            {isDragActive ? <Upload className="w-8 h-8" /> : <ImagePlus className="w-8 h-8" />}
          </div>

          <div>
            <p className="text-base font-semibold text-[var(--color-text)]">
              {isDragActive ? 'Drop your file here' : 'Drag & drop your file'}
            </p>
            <p className="text-sm text-[var(--color-muted)] mt-1">
              or <span className="text-primary-600 dark:text-primary-400 font-medium underline underline-offset-2">click to browse</span>
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap justify-center">
            {['PNG', 'JPG', 'JPEG', 'WEBP'].map(ext => (
              <span key={ext} className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-surface-100 dark:bg-white/5 rounded-lg text-xs font-medium text-[var(--color-muted)] border border-[var(--color-border)]">
                <FileImage className="w-3 h-3" /> {ext}
              </span>
            ))}
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-red-50 dark:bg-red-900/20 rounded-lg text-xs font-medium text-red-600 dark:text-red-400 border border-red-200 dark:border-red-800">
              <FileText className="w-3 h-3" /> PDF
            </span>
            <span className="text-xs text-[var(--color-muted)]">· Max 50 MB</span>
          </div>
        </div>
      </div>

      {/* Local validation error */}
      {localError && (
        <div className="flex items-center gap-3 px-4 py-3 rounded-xl bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 text-red-700 dark:text-red-400 text-sm max-w-2xl w-full animate-fade-in">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {localError}
        </div>
      )}

      {/* Feature pills */}
      <div className="flex flex-wrap items-center justify-center gap-3 text-xs text-[var(--color-muted)]">
        {['Multi-language support', 'PDF multi-page', 'Confidence scores', 'Copy & Download'].map(f => (
          <span key={f} className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-surface-100 dark:bg-white/5 border border-[var(--color-border)]">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            {f}
          </span>
        ))}
      </div>
    </section>
  );
}
