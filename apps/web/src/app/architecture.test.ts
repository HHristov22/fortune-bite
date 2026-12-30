import { posix } from "node:path";
import { expect, test } from "vitest";

// Inspect source instead of bundling the UI. Type-only imports, re-exports
// and lazy imports are part of the dependency graph as well.
const files = import.meta.glob<string>(
  ["../**/*.{ts,tsx}", "!../**/*.test.{ts,tsx}", "!../api/generated/**"],
  { eager: true, query: "?raw", import: "default" },
);
const modules = new Map(
  Object.entries(files).map(([file, source]) => [
    posix.join("app", file).replace(/\.tsx?$/, ""),
    source,
  ]),
);

function dependencies(file: string, source: string) {
  const relative = /(?:\bfrom\s+|\bimport\s*(?:\(\s*)?)["'](\.[^"']+)["']/g;
  return Array.from(source.matchAll(relative), ([, specifier]) =>
    posix.join(posix.dirname(file), specifier.replace(/\.tsx?$/, "")),
  );
}

test("shared code is independent and only the application composes routes", () => {
  for (const module of ["app/App", "features/groups/api", "shared/api/http"])
    expect(modules.has(module), module).toBe(true);
  for (const [file, source] of modules) {
    for (const dependency of dependencies(file, source)) {
      const edge = file + " -> " + dependency;
      if (file.startsWith("shared/"))
        expect(dependency, edge).not.toMatch(/^(features|app|main)\b/);
      if (file.startsWith("features/"))
        expect(dependency, edge).not.toMatch(/^(app|main)\b/);
      if (dependency === "shared/api/endpoints")
        expect(file, edge).toMatch(/^features\/[^/]+\/api$|^shared\/api\//);
      if (dependency === "shared/api/http")
        expect(file, edge).toMatch(/^shared\/api\//);
    }
    if (file !== "main")
      expect(source, file).not.toMatch(/\bnew\s+QueryClient\s*\(/);
    if (file !== "shared/api/http")
      expect(source, file).not.toMatch(/\bfetch\s*\(/);
  }
});

test("modules and features have no circular dependencies", () => {
  const graph = new Map<string, Set<string>>();
  function connect(from: string, to: string) {
    if (!graph.has(from)) graph.set(from, new Set());
    graph.get(from)!.add(to);
  }
  for (const [file, source] of modules) {
    for (const dependency of dependencies(file, source)) {
      if (!modules.has(dependency)) continue;
      connect(file, dependency);
      const feature = file.match(/^features\/[^/]+/)?.[0];
      const other = dependency.match(/^features\/[^/]+/)?.[0];
      if (feature && other && feature !== other) connect(feature, other);
    }
  }
  const done = new Set<string>();
  function visit(file: string, trail: string[]) {
    if (done.has(file)) return;
    if (trail.includes(file)) throw new Error([...trail, file].join(" -> "));
    for (const dep of graph.get(file) ?? []) visit(dep, [...trail, file]);
    done.add(file);
  }
  for (const file of graph.keys()) visit(file, []);
});

test("only the entry point creates the query client and shared transport is route agnostic", () => {
  for (const [file, source] of modules) {
    if (file !== "main")
      expect(source, file).not.toMatch(/\bnew\s+QueryClient\s*\(/);
    if (file.startsWith("shared/api/"))
      expect(source, file).not.toMatch(
        /["'`]\/(?:auth|me|events|groups|history|invitations|voices|feedback)\b/,
      );
  }
});
