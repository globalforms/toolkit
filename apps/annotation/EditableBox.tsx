// Adapted from Form2Agent web/src/research/ResearchBox.tsx at c44edb8.
import { useRef, useState } from 'react';
type BBox = { x: number; y: number; width: number; height: number };
type PageSize = { width: number; height: number };
type Region = { label: string; bbox: BBox };
export function EditableBox({ region, page, rotation, active, status, select, change }: {
  region: Region; page: PageSize; rotation: number; active: boolean; status: string; select: () => void; change: (box: BBox) => void;
}) {
  const drag = useRef<{ x: number; y: number; box: BBox; resize: boolean; w: number; h: number } | null>(null);
  const [preview, setPreview] = useState<BBox | null>(null);
  const box = preview || region.bbox;
  function next(e: React.PointerEvent<HTMLDivElement>) {
    const d = drag.current!;
    const u = (e.clientX-d.x)/d.w, v = (e.clientY-d.y)/d.h;
    const [nx, ny] = rotation === 90 ? [v, -u] : rotation === 180 ? [-u, -v] : rotation === 270 ? [-v, u] : [u, v];
    const dx = nx*page.width, dy = ny*page.height;
    return d.resize ? { ...d.box, width: Math.max(1, Math.min(page.width-d.box.x, d.box.width+dx)),
      height: Math.max(1, Math.min(page.height-d.box.y, d.box.height+dy)) }
      : { ...d.box, x: Math.max(0, Math.min(page.width-d.box.width, d.box.x+dx)),
        y: Math.max(0, Math.min(page.height-d.box.height, d.box.y+dy)) };
  }
  return <div role="button" tabIndex={0} aria-label={`Select region ${region.label || 'Unlabelled'}`}
    className={`research-box ${status} ${active ? 'selected' : ''}`}
    style={{ left: `${box.x/page.width*100}%`, top: `${box.y/page.height*100}%`, width: `${box.width/page.width*100}%`, height: `${box.height/page.height*100}%` }}
    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(); } }}
    onPointerDown={e => {
      if (e.button !== 0) return;
      e.stopPropagation(); select();
      if (!active) return;
      e.preventDefault();
      const frame = e.currentTarget.parentElement!.getBoundingClientRect();
      drag.current = { x: e.clientX, y: e.clientY, box: region.bbox,
        resize: (e.target as HTMLElement).dataset.resize === 'true', w: frame.width, h: frame.height };
      e.currentTarget.setPointerCapture(e.pointerId);
    }}
    onPointerMove={e => { if (drag.current) setPreview(next(e)); }}
    onPointerCancel={() => { drag.current = null; setPreview(null); }}
    onPointerUp={e => { if (drag.current) { const b = next(e); drag.current = null; setPreview(null);
      if (JSON.stringify(b) !== JSON.stringify(region.bbox)) change(b); } }}>
    {active && <><span className="research-box-label">{region.label || 'New region'}</span><span className="research-resize" data-resize="true" aria-hidden="true"/></>}
  </div>;
}
