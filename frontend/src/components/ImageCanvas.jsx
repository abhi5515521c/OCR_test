import { useEffect, useRef } from 'react';

/**
 * Renders the uploaded image and, when showBoxes=true, overlays
 * semi-transparent bounding boxes for each OCR result.
 */
export default function ImageCanvas({ src, results, showBoxes }) {
  const canvasRef = useRef(null);
  const imgRef    = useRef(null);

  useEffect(() => {
    const img = new Image();
    img.src = src;
    img.onload = () => {
      imgRef.current = img;
      drawCanvas();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src]);

  useEffect(() => {
    if (imgRef.current) drawCanvas();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [results, showBoxes]);

  function drawCanvas() {
    const canvas = canvasRef.current;
    if (!canvas || !imgRef.current) return;

    const img      = imgRef.current;
    const maxW     = canvas.parentElement.clientWidth  - 32;
    const maxH     = canvas.parentElement.clientHeight - 32;
    const scale    = Math.min(maxW / img.naturalWidth, maxH / img.naturalHeight, 1);
    canvas.width   = img.naturalWidth  * scale;
    canvas.height  = img.naturalHeight * scale;

    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

    if (!showBoxes || !results?.length) return;

    results.forEach(({ bbox, confidence }) => {
      if (!bbox || bbox.length < 4) return;
      const color = confidence >= 0.85
        ? 'rgba(52,211,153,0.9)'   // emerald
        : confidence >= 0.6
          ? 'rgba(251,191,36,0.9)' // amber
          : 'rgba(248,113,113,0.9)'; // red

      // Draw polygon
      ctx.beginPath();
      ctx.moveTo(bbox[0][0] * scale, bbox[0][1] * scale);
      for (let i = 1; i < bbox.length; i++) {
        ctx.lineTo(bbox[i][0] * scale, bbox[i][1] * scale);
      }
      ctx.closePath();
      ctx.strokeStyle = color;
      ctx.lineWidth   = 2;
      ctx.stroke();

      // Fill with low opacity
      ctx.fillStyle = color.replace('0.9)', '0.08)');
      ctx.fill();
    });
  }

  return (
    <canvas
      ref={canvasRef}
      className="max-w-full max-h-full object-contain rounded-lg shadow-sm"
      style={{ display: 'block' }}
    />
  );
}
