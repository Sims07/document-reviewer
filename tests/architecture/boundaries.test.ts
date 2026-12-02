import { describe, expect, it } from "vitest";
import ts from "typescript";
import { readdirSync, readFileSync } from "node:fs";
import { join, relative, resolve } from "node:path";

function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    return entry.isDirectory()
      ? files(path)
      : /\.(?:cts|tsx?)$/.test(path)
        ? [path]
        : [];
  });
}
function imports(source: string): string[] {
  const result: string[] = [];
  const node = ts.createSourceFile(
    "source.ts",
    source,
    ts.ScriptTarget.Latest,
    true,
  );
  function visit(n: ts.Node) {
    if (
      (ts.isImportDeclaration(n) || ts.isExportDeclaration(n)) &&
      n.moduleSpecifier &&
      ts.isStringLiteral(n.moduleSpecifier)
    )
      result.push(n.moduleSpecifier.text);
    if (
      ts.isImportEqualsDeclaration(n) &&
      ts.isExternalModuleReference(n.moduleReference) &&
      n.moduleReference.expression &&
      ts.isStringLiteral(n.moduleReference.expression)
    )
      result.push(n.moduleReference.expression.text);
    if (
      ts.isCallExpression(n) &&
      (n.expression.kind === ts.SyntaxKind.ImportKeyword ||
        n.expression.getText(node) === "require")
    ) {
      const arg = n.arguments[0];
      result.push(arg && ts.isStringLiteral(arg) ? arg.text : "<dynamic>");
    }
    if (
      ts.isImportTypeNode(n) &&
      ts.isLiteralTypeNode(n.argument) &&
      ts.isStringLiteral(n.argument.literal)
    )
      result.push(n.argument.literal.text);
    ts.forEachChild(n, visit);
  }
  visit(node);
  return result;
}
function layer(file: string) {
  const path = file.replaceAll("\\", "/");
  if (path.includes("/review/domain/")) return "domain";
  if (path.includes("/review/ports/")) return "ports";
  if (path.includes("/review/adapters/")) return "adapters";
  if (path.includes("/review/ui/")) return "ui";
  if (path.includes("/shared/ui/")) return "design";
  return "shell";
}
function permitted(from: string, to: string) {
  const map: Record<string, string[]> = {
    domain: ["domain"],
    ports: ["domain", "ports"],
    adapters: ["domain", "ports", "adapters"],
    ui: ["domain", "ports", "ui", "design"],
    design: ["design"],
    shell: ["domain", "ports", "adapters", "ui", "design", "shell"],
  };
  return map[from]?.includes(to) ?? false;
}
describe("architecture", () => {
  it("detects prohibited dependencies and parses import forms", () => {
    expect(permitted("domain", "adapters")).toBe(false);
    expect(permitted("ui", "adapters")).toBe(false);
    expect(permitted("ports", "domain")).toBe(true);
    expect(
      imports(
        'import type {A} from "./a"; export * from "./b"; const c=import("./c"); type D=import("./d").D;',
      ),
    ).toEqual(["./a", "./b", "./c", "./d"]);
  });
  it("checks all source modules and cycles", () => {
    const source = files(resolve("src"));
    const graph = new Map<string, string[]>();
    const options: ts.CompilerOptions = {
      moduleResolution: ts.ModuleResolutionKind.Bundler,
      module: ts.ModuleKind.ESNext,
      allowImportingTsExtensions: true,
    };
    for (const file of source) {
      const edges: string[] = [];
      for (const specifier of imports(readFileSync(file, "utf8"))) {
        if (specifier === "<dynamic>")
          throw new Error("Non-literal import: " + relative(".", file));
        if (specifier.endsWith(".css")) {
          expect(layer(file)).not.toBe("domain");
          continue;
        }
        if (!specifier.startsWith(".")) {
          if (["domain", "ports"].includes(layer(file)))
            throw new Error("External dependency in pure layer: " + specifier);
          if (["ui", "design"].includes(layer(file)))
            expect(
              specifier.startsWith("node:") || specifier === "electron",
            ).toBe(false);
          continue;
        }
        const target = ts.resolveModuleName(specifier, file, options, ts.sys)
          .resolvedModule?.resolvedFileName;
        if (!target || !source.includes(resolve(target)))
          throw new Error("Unresolved module: " + specifier);
        expect(
          permitted(layer(file), layer(target)),
          relative(".", file) + " -> " + specifier,
        ).toBe(true);
        edges.push(resolve(target));
      }
      graph.set(file, edges);
    }
    const visiting = new Set<string>(),
      visited = new Set<string>();
    function visit(file: string) {
      if (visiting.has(file)) throw new Error("Cycle: " + file);
      if (visited.has(file)) return;
      visiting.add(file);
      for (const edge of graph.get(file) ?? []) visit(edge);
      visiting.delete(file);
      visited.add(file);
    }
    for (const file of source) visit(file);
    expect(graph.size).toBeGreaterThan(0);
  });
});
