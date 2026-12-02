import { test, expect, _electron as electron } from "@playwright/test";

test("desktop workspace starts and rejects unsafe source URLs", async () => {
  const app = await electron.launch({ args: ["."] });
  try {
    const page = await app.firstWindow();
    await expect(page.getByRole("heading", { name: "Document Reviewer" })).toBeVisible();
    await expect(page.getByRole("region", { name: "DAL Word" })).toBeVisible();
    const mega = page.getByRole("region", { name: "MegaOPEX" });
    await mega.getByLabel("URL de la source").fill("file:///example.invalid");
    await mega.getByRole("button", { name: "Ouvrir", exact: true }).click();
    await expect(mega.getByRole("status")).toHaveText("URL HTTPS ou origines SSO invalides.");
    await expect(page.getByRole("region", { name: "Confluence" }).getByRole("status")).toHaveText("Saisir une URL HTTPS.");
    const preferences = await app.evaluate(({ BrowserWindow }) => {
      const win = BrowserWindow.getAllWindows()[0];
      if (!win) throw new Error("missing window");
      const prefs = win.webContents.getLastWebPreferences();
      return { sandbox: prefs.sandbox, contextIsolation: prefs.contextIsolation, nodeIntegration: prefs.nodeIntegration, webSecurity: prefs.webSecurity };
    });
    expect(preferences).toEqual({ sandbox: true, contextIsolation: true, nodeIntegration: false, webSecurity: true });
  } finally { await app.close(); }
});

test("loads two independent synthetic sources with no privileged bridge", async () => {
  const app = await electron.launch({ args: ["."] });
  try {
    const page = await app.firstWindow();
    await app.evaluate(({ app }) => {
      app.on("session-created", (profile) => {
        profile.protocol.handle("https", (request) => {
          const host = new URL(request.url).hostname;
          const body = '<html><body><h1>Source fictive</h1><a id="offsite" href="https://unauthorized.invalid/">Lien externe</a></body></html>';
          return new Response(body, { headers: { "content-type": "text/html", "x-synthetic-host": host } });
        });
      });
    });
    for (const [label, url] of [["MegaOPEX", "https://mega.example.invalid/"], ["Confluence", "https://wiki.example.invalid/"]] as const) {
      const panel = page.getByRole("region", { name: label });
      await panel.getByLabel("URL de la source").fill(url);
      await panel.getByRole("button", { name: "Ouvrir", exact: true }).click();
      await expect(panel.getByRole("status")).toHaveText("Source chargée.");
    }
    const result = await app.evaluate(async ({ webContents }) => {
      const views = webContents.getAllWebContents().filter((wc) => wc.getURL().includes(".example.invalid/"));
      return {
        count: views.length,
        separate: views.length === 2 && views[0]?.session !== views[1]?.session,
        checks: await Promise.all(views.map(async (wc) => {
          const p = wc.getLastWebPreferences();
          const bridge: unknown = await wc.executeJavaScript("typeof window.reviewer + ':' + typeof require");
          return { sandbox: p.sandbox, contextIsolation: p.contextIsolation, nodeIntegration: p.nodeIntegration, webSecurity: p.webSecurity, bridge };
        })),
      };
    });
    expect(result.count).toBe(2);
    expect(result.separate).toBe(true);
    for (const check of result.checks) expect(check).toEqual({ sandbox: true, contextIsolation: true, nodeIntegration: false, webSecurity: true, bridge: "undefined:undefined" });
    await app.evaluate(async ({ webContents }) => {
      const mega = webContents.getAllWebContents().find((wc) => wc.getURL().startsWith("https://mega.example.invalid/"));
      if (!mega) throw new Error("Missing synthetic view");
      await mega.executeJavaScript("document.getElementById('offsite').click()");
    });
    await expect(page.getByRole("region", { name: "MegaOPEX" }).getByRole("status")).toContainText("Navigation bloquée");
    await page.getByRole("region", { name: "MegaOPEX" }).getByRole("button", { name: "Fermer" }).click();
    await expect(page.getByRole("region", { name: "MegaOPEX" }).getByRole("status")).toHaveText("Vue fermée.");
    await expect(page.getByRole("region", { name: "Confluence" }).getByRole("status")).toHaveText("Source chargée.");
  } finally { await app.close(); }
});
