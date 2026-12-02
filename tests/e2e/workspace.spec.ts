import { test, expect, _electron as electron } from "@playwright/test";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { syntheticDocx } from "../fixtures/synthetic-docx";

function launch() {
  return process.env.REVIEWER_PACKAGED === "1"
    ? electron.launch({
        executablePath: resolve(
          "release/Document-Reviewer/Document Reviewer.exe",
        ),
        args: [],
      })
    : electron.launch({ args: ["."] });
}

test("desktop workspace starts and rejects unsafe source URLs", async () => {
  const app = await launch();
  try {
    const page = await app.firstWindow();
    await expect(
      page.getByRole("heading", { name: "Document Reviewer" }),
    ).toBeVisible();
    await expect(page.getByRole("region", { name: "DAL Word" })).toBeVisible();
    const mega = page.getByRole("region", { name: "MegaOPEX" });
    await mega.getByLabel("URL de la source").fill("file:///example.invalid");
    await mega.getByRole("button", { name: "Ouvrir", exact: true }).click();
    await expect(mega.getByRole("status")).toHaveText(
      "URL HTTPS ou origines SSO invalides.",
    );
    await expect(
      page.getByRole("region", { name: "Confluence" }).getByRole("status"),
    ).toHaveText("Saisir une URL HTTPS.");
    expect(
      await page.evaluate(() => [
        typeof window.reviewer,
        typeof (window as unknown as Record<string, unknown>).require,
        typeof (window as unknown as Record<string, unknown>).process,
      ]),
    ).toEqual(["object", "undefined", "undefined"]);
  } finally {
    await app.close();
  }
});

test("loads two independent synthetic sources with no privileged bridge", async () => {
  const app = await launch();
  try {
    const page = await app.firstWindow();
    await app.evaluate(({ app }) => {
      app.on("session-created", (profile) => {
        profile.protocol.handle("https", (request) => {
          const host = new URL(request.url).hostname;
          const body =
            '<html><body><h1>Source fictive</h1><a id="offsite" href="https://unauthorized.invalid/">Lien externe</a></body></html>';
          return new Response(body, {
            headers: { "content-type": "text/html", "x-synthetic-host": host },
          });
        });
      });
    });
    for (const [label, url] of [
      ["MegaOPEX", "https://mega.example.invalid/"],
      ["Confluence", "https://wiki.example.invalid/"],
    ] as const) {
      const panel = page.getByRole("region", { name: label });
      await panel.getByLabel("URL de la source").fill(url);
      await panel.getByRole("button", { name: "Ouvrir", exact: true }).click();
      await expect(panel.getByRole("status")).toHaveText("Source chargée.");
    }
    const result = await app.evaluate(async ({ webContents }) => {
      const views = webContents
        .getAllWebContents()
        .filter((wc) => wc.getURL().includes(".example.invalid/"));
      return {
        count: views.length,
        separate: views.length === 2 && views[0]?.session !== views[1]?.session,
        checks: await Promise.all(
          views.map(async (wc) => {
            const bridge: unknown = await wc.executeJavaScript(
              "typeof window.reviewer + ':' + typeof require + ':' + typeof process",
            );
            return bridge;
          }),
        ),
      };
    });
    expect(result.count).toBe(2);
    expect(result.separate).toBe(true);
    for (const check of result.checks)
      expect(check).toBe("undefined:undefined:undefined");
    await app.evaluate(async ({ webContents }) => {
      const mega = webContents
        .getAllWebContents()
        .find((wc) => wc.getURL().startsWith("https://mega.example.invalid/"));
      if (!mega) throw new Error("Missing synthetic view");
      await mega.executeJavaScript(
        "document.getElementById('offsite').click()",
      );
    });
    await expect(
      page.getByRole("region", { name: "MegaOPEX" }).getByRole("status"),
    ).toContainText("Navigation bloquée");
    await page
      .getByRole("region", { name: "MegaOPEX" })
      .getByRole("button", { name: "Fermer" })
      .click();
    await expect(
      page.getByRole("region", { name: "MegaOPEX" }).getByRole("status"),
    ).toHaveText("Vue fermée.");
    await expect(
      page.getByRole("region", { name: "Confluence" }).getByRole("status"),
    ).toHaveText("Source chargée.");
  } finally {
    await app.close();
  }
});

test("renders a local synthetic Word document without modifying it", async () => {
  const folder = await mkdtemp(join(tmpdir(), "reviewer-test-"));
  const path = join(folder, "synthetic.docx");
  const original = syntheticDocx();
  await writeFile(path, original);
  const app = await launch();
  try {
    await app.evaluate(({ dialog }, filePath) => {
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [filePath],
      });
    }, path);
    const page = await app.firstWindow();
    await page.getByRole("button", { name: "Choisir un DOCX" }).click();
    await expect(page.getByText("DAL fictif - ADR-001")).toBeVisible();
    await expect(
      page.getByRole("region", { name: "DAL Word" }).getByRole("status"),
    ).toContainText("Aperçu local");
    await expect(
      page.getByRole("button", { name: "Ouvrir dans Word" }),
    ).toBeEnabled();
  } finally {
    await app.close();
    const { readFile } = await import("node:fs/promises");
    expect(await readFile(path)).toEqual(original);
    await rm(folder, { recursive: true, force: true });
  }
});
