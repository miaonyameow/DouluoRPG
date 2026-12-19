// Author-only compilation. The browser supplies the same React instance as the host.
import { createRequire } from "node:module";
import { resolve, join } from "node:path";
import { mkdirSync, writeFileSync, existsSync, readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const require = createRequire(new URL("../frontend/package.json", import.meta.url));
const { build } = require("esbuild");
for (const path of process.argv.slice(2)) {
  const base = resolve(path),
    output = join(base, "frontend");
  mkdirSync(output, { recursive: true });
  const result = await build({
    entryPoints: [join(base, "src/index.tsx")],
    write: false,
    bundle: true,
    format: "iife",
    globalName: "bundle",
    target: "es2020",
    jsx: "transform",
    minify: true,
    plugins: [
      {
        name: "host",
        setup(b) {
          b.onResolve({ filter: /^(react|react-dom|@douluo\/sdk)$/ }, (args) => ({
            path: args.path,
            namespace: "host",
          }));
          b.onLoad({ filter: /.*/, namespace: "host" }, ({ path }) => ({
            contents:
              "module.exports=" +
              (path === "react"
                ? "host.React"
                : path === "react-dom"
                  ? "{createPortal:host.createPortal}"
                  : "host"),
          }));
        },
      },
    ],
  });
  const code =
    "export default function(host){const React=host.React;" +
    result.outputFiles[0].text +
    ";return bundle.default;}\n";
  writeFileSync(join(output, "index.js"), code);
  const css = join(base, "src/style.css");
  if (existsSync(css)) {
    const tailwind = require("tailwindcss");
    const config = (await import(new URL("../frontend/tailwind.config.js", import.meta.url))).default;
    const tw = tailwind({
      ...config,
      content: [join(base, "src/**/*.{tsx,ts}").replaceAll("\\", "/")],
      corePlugins: { preflight: false },
    });
    const processed = await require("postcss")([tw]).process(readFileSync(css, "utf8"), { from: css });
    writeFileSync(join(output, "style.css"), processed.css);
  }
  console.log("Built " + base);
}
