// Where the interface gets its data. Normally that is the local server. In the browser edition (web/) the same
// requests go to an engine that runs inside the page, so pictures cannot be loaded by address and are fetched here.
import React, { useEffect, useRef, useState } from 'react';

const bridge = (typeof window !== 'undefined' && window.__NV_BRIDGE__) || null;

export const send = (u, o) => (bridge ? bridge.fetch(u, o) : fetch(u, o));
export const picture = u => (bridge ? bridge.picture(u) : Promise.resolve(u));   // an address an image element can load
// A picture kept in a result is embedded in it. Anything else is not shown, so that a project file from somebody else
// can never make the page fetch from an address of its author's choosing.
export const embedded = v => (typeof v === 'string' && v.startsWith('data:image/') ? v : undefined);

function usePicture(u, lazy) {
  const [got, set] = useState(null), [turn, next] = useState(0), [seen, see] = useState(!lazy), at = useRef(null);
  useEffect(() => bridge.watch(() => next(n => n + 1)), []);                     // files changed: ask again
  useEffect(() => {
    if (seen || !at.current || typeof IntersectionObserver === 'undefined') { see(true); return; }
    const o = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { see(true); o.disconnect(); } }, { rootMargin: '200px' });
    o.observe(at.current); return () => o.disconnect();
  }, []);
  useEffect(() => {
    if (!u || !seen) return; let live = true;
    bridge.picture(u).then(x => { if (live) set({ u, x }); }, () => { if (live) set({ u, x: undefined }); });
    return () => { live = false; };
  }, [u, turn, seen]);
  return [got && got.u === u ? got.x : undefined, at];                           // never the previous file's picture under a new name
}

function BridgedImg({ src, loading, ...p }) { const [x, at] = usePicture(src, loading === 'lazy'); return <img {...p} ref={at} src={x} />; }
function BridgedImage({ href, ...p }) { const [x] = usePicture(href, false); return <image {...p} href={x} />; }

export const Pic = bridge ? BridgedImg : p => <img {...p} />;
export const SvgPic = bridge ? BridgedImage : p => <image {...p} />;
