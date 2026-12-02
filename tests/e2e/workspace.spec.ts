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
