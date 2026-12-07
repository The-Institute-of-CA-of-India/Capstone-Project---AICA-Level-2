import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

/**
 * Scroll container for the daily capture feed: shows about three bills, then
 * scrolls. Draws its own rail on the right edge so the scroll position is
 * always visible, even on devices where the native scrollbar is an
 * auto-hiding overlay.
 */
export function ScrollFeed({
  children,
  maxHeight = 330,
  contentClass = "space-y-5",
}: {
  children: ReactNode;
  maxHeight?: number;
  contentClass?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState({ top: 0, height: 1 });
  const [showRail, setShowRail] = useState(false);

  const measure = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const max = el.scrollHeight - el.clientHeight;
    if (max <= 0) {
      setShowRail(false);
      return;
    }
    const height = Math.max(0.18, el.clientHeight / el.scrollHeight);
    setThumb({ top: (el.scrollTop / max) * (1 - height), height });
    // A native scrollbar that takes up layout space is already visible.
    setShowRail(el.offsetWidth - el.clientWidth <= 0);
  }, []);

  useEffect(() => {
    measure();
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    const mo = new MutationObserver(measure);
    mo.observe(el, { childList: true, subtree: true });
    return () => {
      ro.disconnect();
      mo.disconnect();
    };
  }, [measure]);

  return (
    <div className="relative">
      <div
        ref={ref}
        onScroll={measure}
        style={{ maxHeight }}
        className={`feed-scroll ${contentClass} overflow-y-auto overscroll-contain pr-4`}
      >
        {children}
      </div>
      {showRail && (
        <div
          aria-hidden
          className="pointer-events-none absolute top-0 right-0 h-full w-1.5 rounded-full bg-success/15"
        >
          <div
            className="absolute w-1.5 rounded-full bg-success"
            style={{ top: `${thumb.top * 100}%`, height: `${thumb.height * 100}%` }}
          />
        </div>
      )}
    </div>
  );
}
