import { useLayoutEffect, useRef, useState } from "react";
import { jumpDirection, turnStart } from "./turnReading";

export function useTurnReading(saveId: number | null, lastId: number | undefined, streaming: boolean) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [direction, setDirection] = useState<ReturnType<typeof jumpDirection>>(null);
  const [showEnd, setShowEnd] = useState(false);
  const following = useRef(true);
  const manual = useRef(false);
  const bookmark = useRef<{ element:Element; offset:number; width:number } | null>(null);
  const streamOffset = useRef<number | null>(null);

  function measure() {
    const page = scrollRef.current;
    const title = page?.querySelector<HTMLElement>("[data-turn-start]");
    if (!page || !title) return;
    const top = title.getBoundingClientRect().top - page.getBoundingClientRect().top;
    return { page, title, top };
  }

  function alignStart() {
    const view = measure();
    if (!view) return;
    const {page, top} = view;
    const target = turnStart(page.scrollTop + top, page.scrollHeight - page.clientHeight);
    if (Math.abs(page.scrollTop - target) > 0.5) page.scrollTop = target;
    manual.current = false;
    bookmark.current = null;
    setDirection(null);
  }

  // The browser can clamp scrollTop when controls or streamed nodes change size.
  // Only an actual reading gesture should stop following the new heading.
  function noteGesture() {
    manual.current = true;
  }

  function remember(page:HTMLElement) {
    const edge = page.getBoundingClientRect().top;
    const visible = (el:Element) => el.getBoundingClientRect().bottom > edge + 1;
    // History may contain hundreds of rows. Find the first visible one in log time.
    let start=0, end=page.children.length;
    while (start<end) {
      const mid=(start+end)>>>1;
      if (visible(page.children[mid])) end=mid;
      else start=mid+1;
    }
    const row=page.children[start];
    if (!row) return;
    const element = Array.from(row.querySelectorAll(".turn-bar,.story-text p")).find(visible) ?? row;
    bookmark.current = {element,offset:element.getBoundingClientRect().top-edge,width:page.clientWidth};
  }

  function onScroll() {
    const view = measure();
    if (!view) return;
    const {page, title, top} = view;
    if (manual.current) following.current = false;
    if (!following.current && (!bookmark.current || bookmark.current.width===page.clientWidth)) remember(page);
    if (streaming && !following.current) streamOffset.current = top;
    const jump = jumpDirection(top, title.offsetHeight, page.clientHeight);
    setDirection(jump);
    setShowEnd(jump !== null && page.scrollHeight - page.scrollTop - page.clientHeight > 48);
  }

  useLayoutEffect(() => {
    streamOffset.current = null;
    bookmark.current = null;
    setDirection(null);
  }, [saveId]);

  useLayoutEffect(() => {
    const view = measure();
    if (!view) return;
    const {page, title, top} = view;
    // Replacing the stream can change message IDs and remove history on a rewrite.
    // Preserve the reader's distance from the heading, not an absolute scrollTop.
    if (!streaming && streamOffset.current !== null) {
      page.scrollTop += top - streamOffset.current;
      streamOffset.current = null;
      onScroll();
    } else {
      following.current = true;
      alignStart();
    }

    // Grow into the available space only until the turn heading reaches the top.
    // This also accounts for the choice list appearing after settlement.
    const resize = new ResizeObserver(() => {
      if (following.current) alignStart();
      else {
        const mark=bookmark.current;
        if (mark && mark.width!==page.clientWidth && page.contains(mark.element)) {
          page.scrollTop+=mark.element.getBoundingClientRect().top-page.getBoundingClientRect().top-mark.offset;
        }
        if (mark && mark.width!==page.clientWidth) bookmark.current=null;
        onScroll();
      }
    });
    resize.observe(page);
    if (streaming && title.parentElement) resize.observe(title.parentElement);
    return () => resize.disconnect();
  }, [saveId, lastId, streaming]);

  function jumpToStart() {
    following.current = true;
    streamOffset.current = null;
    alignStart();
  }

  return {scrollRef, following, direction, showEnd, onScroll, jumpToStart, noteGesture};
}
