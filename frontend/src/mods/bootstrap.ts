import type { ModManifest } from "../api/client.ts";
type Loader = (packages: ModManifest[]) => Promise<void>;
let loader: Loader | undefined;
export function registerInterfaceLoader(load: Loader) {
  loader = load;
}
export async function bootstrapInterfaces(packages: ModManifest[]) {
  await loader?.(packages);
}
