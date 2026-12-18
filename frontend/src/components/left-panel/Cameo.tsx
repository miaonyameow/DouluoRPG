import type { AvatarConfig } from "../../api/client";
import { DEFAULT_AVATAR_CONFIG } from "./avatar";

import { PixelCameo } from "../pixel/wardrobe/Portrait";

// Profile medallion uses the save's palette.
export function Cameo({config}: {config?:AvatarConfig}) {
  if (config?.pixel && config.pixel.enabled !== false) return <PixelCameo config={config}/>;
  const c = {...DEFAULT_AVATAR_CONFIG,...config};
  const hair = c.hair_color;
  const long = c.body_type==="feminine" || /long|ponytail|长/.test(c.hair_style);
  return <svg viewBox="0 0 120 120" aria-hidden="true" strokeLinejoin="round">
    <path fill="#fcf3d8" d="M0 0H120V120H0z"/>
    <circle cx="60" cy="60" r="52" fill="#d6dfcd" stroke="#b3a87b" strokeWidth=".8"/>
    <path d="M13 82Q31 45 23 23M23 59Q6 52 14 36ZM25 46Q39 38 36 27ZM98 96Q88 70 108 52M99 73Q89 63 97 52ZM97 86Q112 78 112 67Z" fill="#859177" stroke="#93a083"/>
    {!long && c.body_type==="neutral" && <path d="M25 42Q16 68 23 83L43 73L42 55Z" fill={hair}/>}
    {long && <path d="M36 40C14 50 46 78 12 100Q45 92 52 55L74 92Q79 60 66 44Z" fill={hair}/>}
    <path d="M42 57Q48 80 32 84L61 99Q65 79 70 72L72 52Z" fill={c.skin_tone}/>
    <path d="M45 62L64 85L74 64Z" fill="#835742" opacity=".39"/>
    <path d="M77 27Q93 33 85 50L91 58L86 60Q86 65 83 66L82 71Q82 79 71 75Q55 69 53 61Q43 63 41 50Q43 42 52 46L57 24Z" fill={c.skin_tone} stroke="#815e49" strokeWidth=".8"/>
    <path d="M72 49L82 48Q81 55 76 54Z" fill="#fff7e7"/>
    <path d="M78 49L82 48L80 54L78 53Z" fill={c.eye_color}/>
    <path d="M71 43L84 42L77 42ZM70 47L83 48L74 50ZM79 65L85 64L82 66Z" fill="#563c33"/>
    <path d="M29 35L20 39L36 21L29 22Q43 7 64 13L57 8Q73 6 83 19L86 13L87 22Q101 31 95 43L87 34L83 44L80 31Q74 43 61 46L67 38Q58 43 56 60L52 49Q39 41 46 56L51 59L47 74L41 67L35 76L30 64L23 65L28 53L21 57Z" fill={hair} stroke="#362e32" strokeWidth=".6"/>
    <path d="M27 37Q42 17 62 16L47 23L72 15L54 29L56 24ZM40 48L50 30L33 42L43 32Z" fill="#fff3e0" opacity=".21"/>
    <path d="M-4 120Q9 91 42 83L49 75L67 87L78 77L83 92Q103 97 116 125Z" fill="#384b49" stroke="#253636"/>
    <path d="M15 102L46 84L73 108L49 89L34 65Q53 76 73 83L84 73L75 92L83 114L68 96Q53 103 15 102Z" fill={c.outfit_secondary}/>
    <path d="M9 103L47 83L34 65L73 84L83 76L76 99L63 94L72 102L46 88Z" fill="#343932" opacity=".55"/>
    <path d="M12 108L57 93L39 104L44 100Z M78 91L93 113L82 103Z" fill="#c5a467"/>
    <path d="M69 87L75 96L70 105L64 96Z" fill={c.outfit_primary} stroke="#ffdf99" strokeWidth="1.2"/>
  </svg>;
}
