// The console's build (Amendment 14; run/specs/UI-0.md, E2): `node build.mjs [out]`, out defaulting to
// ../frontend/app. Deterministic: the same lockfile and source give the same bytes in any folder, so the committed
// build is checked by rebuilding it (tests/test_ui0_app.py, A6). It writes the page, its assets, the lockfile's SBOM
// and the licences of what is bundled, and it removes only what it writes.
import * as esbuild from "esbuild";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const out = resolve(process.argv[2] ?? join(here, "..", "frontend", "app"));
const ASSETS = "assets";
const WRITTEN = ["index.html", "sbom.cdx.json", "THIRD_PARTY_LICENSES.txt"];
const PREFIX = "node_modules/";

const pkg = JSON.parse(readFileSync(join(here, "package.json"), "utf8"));
const lockText = readFileSync(join(here, "package-lock.json"), "utf8").replace(/\r\n/g, "\n");
const lock = JSON.parse(lockText);

rmSync(join(out, ASSETS), { recursive: true, force: true });
for (const name of WRITTEN) rmSync(join(out, name), { force: true });
mkdirSync(join(out, ASSETS), { recursive: true });

const result = await esbuild.build({
  absWorkingDir: here,
  entryPoints: ["src/main.tsx", "src/app.css"],
  bundle: true,
  minify: true,
  format: "esm",
  target: ["es2020"],
  jsx: "automatic",
  jsxImportSource: "preact",
  outdir: join(out, ASSETS),
  entryNames: "[name]-[hash]",
  legalComments: "none",
  sourcemap: false,
  charset: "utf8",
  write: false,
  logLevel: "warning",
});

const assets = {};
for (const file of result.outputFiles) {
  const name = file.path.slice(join(out, ASSETS).length + 1);
  writeFileSync(file.path, file.contents);
  assets[name.endsWith(".css") ? "css" : "js"] = name;
}

writeFileSync(join(out, "index.html"), `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NEXUS console</title>
<link rel="icon" type="image/png" href="/favicon.ico">
<link rel="stylesheet" href="/app/${ASSETS}/${assets.css}">
<script type="module" src="/app/${ASSETS}/${assets.js}"></script>
</head>
<body>
<div id="app"></div>
</body>
</html>
`);

// The SBOM (CycloneDX 1.6): every package of the lockfile, `required` if it ships in the bundle and `excluded` if it
// is a build tool. No timestamp, and a serial number derived from the lockfile, so every build writes the same bytes.
const purl = (name, version) => `pkg:npm/${name.startsWith("@") ? "%40" + name.slice(1) : name}@${version}`;
const components = Object.entries(lock.packages)
  .filter(([key]) => key !== "")
  .map(([key, entry]) => {
    const name = key.slice(key.lastIndexOf(PREFIX) + PREFIX.length);
    const ref = purl(name, entry.version);
    return {
      type: "library",
      "bom-ref": ref,
      name,
      version: entry.version,
      scope: entry.dev ? "excluded" : "required",
      hashes: [{ alg: "SHA-512", content: Buffer.from(entry.integrity.split("-")[1], "base64").toString("hex") }],
      licenses: entry.license ? [{ license: { id: entry.license } }] : [],
      purl: ref,
    };
  })
  .sort((a, b) => (a.purl < b.purl ? -1 : a.purl > b.purl ? 1 : 0));
// The serial is an RFC 4122 UUID (CycloneDX's schema holds the version and variant digits): the lockfile's sha256,
// its version digit set to 5 (name-based) and its variant to 10xx.
const serial = createHash("sha256").update(lockText).digest("hex").slice(0, 32).split("");
serial[12] = "5";
serial[16] = ((parseInt(serial[16], 16) & 0x3) | 0x8).toString(16);
const hex = serial.join("");
const uuid = [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20, 32)];
writeFileSync(join(out, "sbom.cdx.json"), JSON.stringify({
  bomFormat: "CycloneDX",
  specVersion: "1.6",
  serialNumber: `urn:uuid:${uuid.join("-")}`,
  version: 1,
  metadata: { component: { type: "application", "bom-ref": pkg.name, name: pkg.name, version: pkg.version } },
  components,
}, null, 1) + "\n");

// The licences of what ships: each `required` package's own licence file, as the package carries it.
const notices = components
  .filter((c) => c.scope === "required")
  .map((c) => {
    const folder = join(here, "node_modules", c.name);
    const file = ["LICENSE", "LICENSE.md", "LICENSE.txt", "license"].map((n) => join(folder, n)).find(existsSync);
    if (!file) throw new Error(`${c.name}: no licence file in its package`);
    const text = readFileSync(file, "utf8").replace(/\r\n/g, "\n").trimEnd();
    return `${c.name} ${c.version} (${c.licenses.map((l) => l.license.id).join(", ")})\n\n${text}\n`;
  });
writeFileSync(join(out, "THIRD_PARTY_LICENSES.txt"),
  "The packages bundled into the NEXUS console, each under its own licence.\n\n" + notices.join("\n"));
