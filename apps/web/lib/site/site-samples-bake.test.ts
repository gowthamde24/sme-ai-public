import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readdirSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { bake, checkBake } from "../../scripts/site-samples-bake.mjs";

const manifest = (files: string[], over: Record<string, unknown> = {}) => JSON.stringify({ version: 1, samples: files.map((file) => ({ id: file.replace(".mp3", ""), file, language: "te", seconds: 60 })), ...over });
function setup(files = ["clinic-te.mp3"], extra: Record<string, string> = {}) {
  const root = mkdtempSync(join(tmpdir(), "bake-"));
  const tree = join(root, "tree");
  const folder = join(root, "release-folder");
  mkdirSync(join(tree, "apps", "web", "public", "samples"), { recursive: true });
  writeFileSync(join(tree, "apps", "web", "public", "samples", ".gitignore"), "*.mp3\nmanifest.json\n");
  mkdirSync(folder);
  for (const f of files) writeFileSync(join(folder, f), "mp3-bytes");
  writeFileSync(join(folder, "manifest.json"), manifest(files));
  for (const [n, c] of Object.entries(extra)) writeFileSync(join(folder, n), c);
  return { root, tree, folder };
}

describe("baking the sample calls into a release build tree", () => {
  it("copies the manifest and the sound files it names into apps/web/public/samples of the tree, and removes the tree's own .gitignore there", () => {
    const { tree, folder } = setup(["a-te.mp3", "b-en.mp3"]);
    const out = bake(tree, folder);
    expect(out.ok).toBe(true);
    expect(readdirSync(join(tree, "apps", "web", "public", "samples")).sort()).toEqual(["a-te.mp3", "b-en.mp3", "manifest.json"]);
    expect(existsSync(join(folder, "a-te.mp3"))).toBe(true); // the source stays
  });
  it("refuses a working copy: a tree with a .git is never a build tree (nothing could be committed from it)", () => {
    const { tree, folder } = setup();
    mkdirSync(join(tree, ".git"));
    expect(bake(tree, folder)).toMatchObject({ ok: false, reason: expect.stringContaining(".git") });
    expect(readdirSync(join(tree, "apps", "web", "public", "samples"))).toEqual([".gitignore"]);
  });
  it("refuses a samples folder that is inside git, inside the tree, or missing", () => {
    const a = setup();
    mkdirSync(join(a.root, ".git"));
    expect(checkBake(a.tree, a.folder)).toMatchObject({ ok: false, reason: expect.stringContaining("inside a git working copy") });
    const b = setup();
    mkdirSync(join(b.tree, "inside"));
    writeFileSync(join(b.tree, "inside", "manifest.json"), manifest(["x.mp3"]));
    expect(checkBake(b.tree, join(b.tree, "inside"))).toMatchObject({ ok: false, reason: expect.stringContaining("separate") });
    expect(checkBake(b.tree, join(b.root, "nope"))).toMatchObject({ ok: false, reason: expect.stringContaining("does not exist") });
  });
  it("refuses anything but manifest.json and plain .mp3 files, a stray sound, a missing sound, and a do_not_publish mark", () => {
    expect(checkBake(...(Object.values(setup(["a.mp3"], { "notes.txt": "x" })).slice(1) as [string, string]))).toMatchObject({ ok: false, reason: expect.stringContaining("notes.txt") });
    const s = setup(["a.mp3"], { "b.mp3": "x" });
    expect(checkBake(s.tree, s.folder)).toMatchObject({ ok: false, reason: expect.stringContaining("not named by the manifest") });
    const m = setup(["a.mp3"]);
    writeFileSync(join(m.folder, "manifest.json"), manifest(["a.mp3", "ghost.mp3"]));
    expect(checkBake(m.tree, m.folder)).toMatchObject({ ok: false, reason: expect.stringContaining("ghost.mp3") });
    const d = setup(["a.mp3"]);
    writeFileSync(join(d.folder, "manifest.json"), manifest(["a.mp3"], { note: "do_not_publish_until_lifted_per_file_by_planner" }));
    expect(checkBake(d.tree, d.folder)).toMatchObject({ ok: false, reason: expect.stringContaining("do_not_publish") });
  });
  it("refuses a manifest that is not version 1 with samples, and an empty file", () => {
    const a = setup(["a.mp3"]);
    writeFileSync(join(a.folder, "manifest.json"), JSON.stringify({ version: 2, samples: [] }));
    expect(checkBake(a.tree, a.folder)).toMatchObject({ ok: false });
    const b = setup(["a.mp3"]);
    writeFileSync(join(b.folder, "a.mp3"), "");
    expect(checkBake(b.tree, b.folder)).toMatchObject({ ok: false, reason: expect.stringContaining("empty") });
  });
});

describe("the command line (the way the release runs it)", () => {
  it("bakes and says so when run from a temp tree whose path is a symlink on macOS (/var -> /private/var): it once did NOTHING and printed nothing", () => {
    const { tree, folder } = setup(["a-te.mp3"]);
    mkdirSync(join(tree, "apps", "web", "scripts"), { recursive: true });
    const script = join(tree, "apps", "web", "scripts", "site-samples-bake.mjs");
    copyFileSync(join(process.cwd(), "scripts", "site-samples-bake.mjs"), script);
    const run = spawnSync(process.execPath, [script, tree, folder], { encoding: "utf8" });
    expect(run.status, run.stderr).toBe(0);
    expect(run.stdout).toMatch(/Baked 1 sound files and manifest\.json/);
    expect(readdirSync(join(tree, "apps", "web", "public", "samples")).sort()).toEqual(["a-te.mp3", "manifest.json"]);
  });
  it("a refusal prints STOP and exits 1 (never silent)", () => {
    const { tree, folder } = setup(["a-te.mp3"], { "notes.txt": "x" });
    mkdirSync(join(tree, "apps", "web", "scripts"), { recursive: true });
    const script = join(tree, "apps", "web", "scripts", "site-samples-bake.mjs");
    copyFileSync(join(process.cwd(), "scripts", "site-samples-bake.mjs"), script);
    const run = spawnSync(process.execPath, [script, tree, folder], { encoding: "utf8" });
    expect(run.status).toBe(1);
    expect(run.stderr).toMatch(/^STOP: /);
  });
});
