import { useEffect, useState, type RefObject } from "react";

/** The element's content size in CSS pixels, so charts can draw text at its real size. */
export function useSize(ref: RefObject<Element | null>, w: number, h: number): { w: number; h: number } {
  const [size, setSize] = useState({ w, h });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => {
      const next = { w: Math.round(e.contentRect.width), h: Math.round(e.contentRect.height) };
      if (next.w > 0) setSize((old) => (old.w === next.w && old.h === next.h ? old : next));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return size;
}

export const useWidth = (ref: RefObject<Element | null>, initial: number): number => useSize(ref, initial, 0).w;

/** True while the element's content is wider than it is, so only then does it need a tab stop. */
export function useOverflow(ref: RefObject<HTMLElement | null>): boolean {
  const [over, setOver] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setOver(el.scrollWidth > el.clientWidth + 1));
    ro.observe(el);
    if (el.firstElementChild) ro.observe(el.firstElementChild);
    return () => ro.disconnect();
  }, [ref]);
  return over;
}

/** An animation the reader can stop. It starts paused for anyone who asks for reduced motion. */
export function useAnimation(): [running: boolean, toggle: () => void] {
  const still = useReducedMotion();
  const [choice, setChoice] = useState<boolean | null>(null);
  const running = choice ?? !still;
  return [running, () => setChoice(!running)];
}

/** Script-driven and SMIL animation ignore the CSS media query, so they ask here. */
export function useReducedMotion(): boolean {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => matchMedia(query).matches);
  useEffect(() => {
    const m = matchMedia(query);
    const on = () => setReduced(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return reduced;
}

/** True once web fonts have loaded: canvas text drawn earlier would keep the fallback face. */
export function useFontsReady(): boolean {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let alive = true;
    document.fonts.ready.then(() => alive && setReady(true));
    return () => {
      alive = false;
    };
  }, []);
  return ready;
}
