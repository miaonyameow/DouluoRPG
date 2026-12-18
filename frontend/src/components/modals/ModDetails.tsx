import type { ModManifest } from "../../api/client";

export function ModDetails({mod}: {mod:ModManifest}) {
  const fullName=mod.short_name && mod.name!==mod.short_name ? mod.name : "";
  if (!fullName && !mod.version && !mod.description && !mod.features.length) return null;
  return <details className="mt-1 text-xs text-px-muted leading-relaxed">
    <summary className="cursor-pointer w-fit">详情</summary>
    <div className="pt-1">
      {fullName && <b>{fullName} </b>}
      {mod.version && <small>v{mod.version}</small>}
      {mod.description && <p>{mod.description}</p>}
      {mod.features.length>0 && <ul className="list-disc ml-5">
        {mod.features.map((feature,i)=><li key={i}>{feature}</li>)}
      </ul>}
    </div>
  </details>;
}
