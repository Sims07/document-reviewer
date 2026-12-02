import { test, expect } from "@playwright/test";
import { syntheticDocx } from "../fixtures/synthetic-docx";

test("rejects unsafe URLs and requests isolated windows only on user action", async ({
  page,
}) => {
  await page.goto("./");
  await expect(
    page.getByRole("heading", { name: "Document Reviewer" }),
  ).toBeVisible();
  await page.evaluate(() => {
    window.open = (url, target, features) => {
      document.body.dataset.opened = [url, target, features].join("|");
      return null;
    };
  });
  const mega = page.getByRole("region", { name: "MegaOPEX" });
  await mega.getByLabel("URL de la source").fill("file:///example.invalid");
  await mega.getByRole("button", { name: "Ouvrir en haut à droite" }).click();
  await expect(mega.getByRole("status")).toContainText("URL HTTPS externe");
  expect(await page.locator("body").getAttribute("data-opened")).toBeNull();
  await expect(page.locator("iframe")).toHaveCount(0);
  await mega
    .getByLabel("URL de la source")
    .fill("https://mega.example.invalid/");
  await mega.getByRole("button", { name: "Ouvrir en haut à droite" }).click();
  await expect(page.locator("body")).toHaveAttribute(
    "data-opened",
    /https:\/\/mega\.example\.invalid\/\|_blank\|noopener,noreferrer,popup,left=-?\d+,top=-?\d+,width=\d+,height=\d+/,
  );
  await expect(mega.getByRole("status")).toContainText("Ouverture demandée");
  await mega.getByRole("button", { name: "Ouvrir dans le navigateur" }).click();
  await expect(page.locator("body")).toHaveAttribute(
    "data-opened",
    "https://mega.example.invalid/|_blank|noopener,noreferrer",
  );
});

test("requests separate positions and retains the native browser fallback", async ({
  page,
}) => {
  await page.goto("./");
  await page.evaluate(() => {
    Object.defineProperties(window.screen, {
      availLeft: { value: 0 },
      availTop: { value: 0 },
      availWidth: { value: 1200 },
      availHeight: { value: 800 },
    });
    window.open = (url, target, features) => {
      document.body.dataset.opened = [url, target, features].join("|");
      return null;
    };
    window.moveTo = (x, y) => {
      document.body.dataset.position = [x, y].join(",");
    };
    window.resizeTo = (w, h) => {
      document.body.dataset.size = [w, h].join(",");
    };
  });
  await page.getByRole("slider", { name: /Largeur du DAL/ }).fill("60");
  await page.getByRole("button", { name: "Placer le DAL à gauche" }).click();
  await expect(page.locator("body")).toHaveAttribute("data-position", "0,0");
  await expect(page.locator("body")).toHaveAttribute("data-size", "720,800");
  for (const [label, url, position, top] of [
    ["MegaOPEX", "https://mega.example.invalid/", "haut", 0],
    ["Confluence", "https://wiki.example.invalid/", "bas", 400],
  ] as const) {
    const panel = page.getByRole("region", { name: label });
    await panel.getByLabel("URL de la source").fill(url);
    await panel
      .getByRole("button", { name: "Ouvrir en " + position + " à droite" })
      .click();
    await expect(page.locator("body")).toHaveAttribute(
      "data-opened",
      url +
        "|_blank|noopener,noreferrer,popup,left=720,top=" +
        top +
        ",width=480,height=400",
    );
    await expect(
      panel.getByRole("button", { name: "Ouvrir dans le navigateur" }),
    ).toBeEnabled();
  }
  await expect(page.locator("iframe")).toHaveCount(0);
});

test("opens a synthetic protected site as a top-level page", async ({
  page,
  context,
}) => {
  await context.route("https://mega.example.invalid/**", (route) =>
    route.fulfill({
      contentType: "text/html",
      headers: { "X-Frame-Options": "SAMEORIGIN" },
      body: "<h1>Source fictive</h1>",
    }),
  );
  await page.goto("./");
  const mega = page.getByRole("region", { name: "MegaOPEX" });
  await mega
    .getByLabel("URL de la source")
    .fill("https://mega.example.invalid/");
  const opened = context.waitForEvent("page");
  await mega.getByRole("button", { name: "Ouvrir en haut à droite" }).click();
  const source = await opened;
  await expect(
    source.getByRole("heading", { name: "Source fictive" }),
  ).toBeVisible();
  expect(await source.evaluate(() => window.opener === null)).toBe(true);
  expect(await source.evaluate(() => document.referrer)).toBe("");
  await expect(page.locator("iframe")).toHaveCount(0);
  await source.close();
});

test("renders a synthetic DOCX locally in an isolated scriptless frame", async ({
  page,
}) => {
  const externalRequests: string[] = [];
  page.on("request", (request) => {
    if (
      !request.url().startsWith("http://127.0.0.1:4173/") &&
      /^https?:/.test(request.url())
    )
      externalRequests.push(request.url());
  });
  await page.goto("./");
  await page.getByLabel("Fichier DOCX").setInputFiles({
    name: "fictif.docx",
    mimeType:
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: syntheticDocx(),
  });
  const preview = page.locator('iframe[title="Aperçu du DAL"]');
  await expect(preview).toHaveAttribute("sandbox", "");
  await expect(
    page
      .frameLocator('iframe[title="Aperçu du DAL"]')
      .getByText("DAL fictif - ADR-001"),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "DAL Word" }).getByRole("status"),
  ).toContainText("Aperçu local");
  expect(externalRequests).toEqual([]);
  await page.getByRole("button", { name: "Retirer le document" }).click();
  await expect(preview).toHaveCount(0);
});

test("caches only the app shell and reopens offline", async ({
  page,
  context,
}) => {
  await page.goto("./");
  await page.evaluate(() =>
    navigator.serviceWorker.ready.then(() => undefined),
  );
  await page.reload();
  await expect
    .poll(() =>
      page.evaluate(() => Boolean(navigator.serviceWorker.controller)),
    )
    .toBe(true);
  const keys = await page.evaluate(async () => {
    const names = await caches.keys();
    const own = names.filter((name) =>
      name.startsWith("document-reviewer-pwa-"),
    );
    return (
      await Promise.all(
        own.map(async (name) =>
          (await (await caches.open(name)).keys()).map(
            (request) => request.url,
          ),
        ),
      )
    ).flat();
  });
  expect(keys.length).toBeGreaterThan(3);
  expect(
    keys.every(
      (url) =>
        url.startsWith("http://127.0.0.1:4173/document-reviewer/") &&
        !url.includes("?"),
    ),
  ).toBe(true);
  await context.setOffline(true);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Document Reviewer" }),
  ).toBeVisible();
  await context.setOffline(false);
});
