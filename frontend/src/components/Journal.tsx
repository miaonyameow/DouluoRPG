import { useState } from "react";


export function usePreference(key: string) {
  const [value, setValue] = useState(() => {
    try { return localStorage.getItem(key) ?? ""; } catch { return ""; }
  });
  return [value, (next: string) => {
    setValue(next);
    try { localStorage.setItem(key, next); } catch { /* session only */ }
  }] as const;
}

export function Crest({icon}:{icon?:string}) {
  return <svg viewBox="0 0 44 44" className="crest" aria-hidden="true">
    <circle cx="22" cy="22" r="20" strokeDasharray="1 3"/>
    {icon==="orbit" ? <>
      <ellipse cx="22" cy="22" rx="8" ry="17" transform="rotate(43 22 22)"/>
      <ellipse cx="22" cy="22" rx="8" ry="17" transform="rotate(-43 22 22)"/>
      <path d="m22 13 2 7 6 2-6 2-2 7-2-7-6-2 6-2Z" fill="currentColor"/>
    </> : icon==="moon" ? <>
      <path d="M28 8A15 15 0 1 0 36 27Q17 32 28 8Z" fill="currentColor" opacity=".75"/>
      <path d="M32 11v11m-5-5h10"/>
    </> : icon==="snow" ? Array.from({length:6},(_,i)=><path key={i} d="M22 22V5m-5 5 5 5 5-5" transform={"rotate("+i*60+" 22 22)"}/>)
    : icon==="enso" ? <path fill="currentColor" d="M34 29C22 51-5 22 16 10Q25 5 36 17C25-3 1 8 7 28C10 41 34 42 34 29ZM35 29Q40 13 23 12Q36 18 35 29Z"/>
    : <path d="m22 5 5 12 12 5-12 5-5 12-5-12-12-5 12-5Z"/>}
  </svg>;
}
