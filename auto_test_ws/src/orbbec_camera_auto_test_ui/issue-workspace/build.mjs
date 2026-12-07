import { build } from "esbuild";
import { readFile, readdir, writeFile } from "node:fs/promises";
import { join } from "node:path";

const buildResult = await build({
  entryPoints: ["workspace.jsx"],
  outfile: "../orbbec_camera_auto_test_ui/static/issue-workspace.js",
  bundle: true,
  format: "esm",
  target: "es2020",
  minify: true,
  legalComments: "eof",
  metafile: true,
  write: false,
});

// Keep the upstream notices with the assets shipped to machines without npm.
const packageDirs = new Set();
for (const source of Object.keys(buildResult.metafile.inputs)) {
  const dependency = source.match(/.*node_modules\/(?:@[^/]+\/)?[^/]+/);
  if (dependency) packageDirs.add(dependency[0]);
}
const notices = [];
for (const dir of [...packageDirs].sort()) {
  const { name, version } = JSON.parse(await readFile(join(dir, "package.json"), "utf8"));
  const license = (await readdir(dir)).find((file) => /^(license|copying)(\.|$)/i.test(file));
  if (!license) throw new Error(`Missing license for ${name}`);
  notices.push(`${name} ${version}\n${await readFile(join(dir, license), "utf8")}`);
}
for (const asset of buildResult.outputFiles) {
  const copyright = asset.path.endsWith(".js") ? `\n/*!\n${notices.join("\n").replaceAll("*/", "* /")}\n*/\n` : "";
  await writeFile(asset.path, asset.text + copyright);
}
