import { test, expect } from "@playwright/test";
import { syntheticDocx } from "../fixtures/synthetic-docx";

test("rejects unsafe URLs and opens external sources only on request", async ({
  page,
}) => {
  await page.goto("./");
  await expect(
    page.getByRole("heading", { name: "Document Reviewer" }),
  ).toBeVisible();
  const mega = page.getByRole("region", { name: "MegaOPEX" });
  await mega.getByLabel("URL de la source").fill("file:///example.invalid");
  await mega.getByRole("button", { name: "Essayer dans le panneau" }).click();
  await expect(mega.getByRole("status")).toContainText("URL HTTPS externe");
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.evaluate(() => {
    window.open = (url, target, features) => {
      document.body.dataset.opened = [url, target, features].join("|");
      return null;
    };
  });
  await mega
    .getByLabel("URL de la source")
    .fill("https://mega.example.invalid/");
  await mega.getByRole("button", { name: "Ouvrir dans le navigateur" }).click();
  await expect(page.locator("body")).toHaveAttribute(
    "data-opened",
    /https:\/\/mega\.example\.invalid\/\|_blank\|noopener,noreferrer,popup/,
  );
  await expect(mega.getByRole("status")).toContainText("Ouverture demandée");
});

test("uses separate sandboxed source frames with an always available fallback", async ({
  page,
}) => {
  await page.route("https://**.example.invalid/**", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<h1>Source fictive</h1>",
    }),
  );
  await page.goto("./");
  for (const [label, url] of [
    ["MegaOPEX", "https://mega.example.invalid/"],
    ["Confluence", "https://wiki.example.invalid/"],
  ] as const) {
    const panel = page.getByRole("region", { name: label });
    await panel.getByLabel("URL de la source").fill(url);
    await panel
      .getByRole("button", { name: "Essayer dans le panneau" })
      .click();
    const frame = page.locator('iframe[title="Vue ' + label + '"]');
    await expect(frame).toHaveAttribute("sandbox", "allow-scripts allow-forms");
    await expect(frame).toHaveAttribute("referrerpolicy", "no-referrer");
    await expect(
      frame.contentFrame().getByRole("heading", { name: "Source fictive" }),
    ).toBeVisible();
    await expect(
      panel.getByRole("button", { name: "Ouvrir dans le navigateur" }),
    ).toBeEnabled();
  }
  await expect(page.locator("iframe")).toHaveCount(2);
  await page
    .getByRole("region", { name: "MegaOPEX" })
    .getByRole("button", { name: "Fermer" })
    .click();
  await expect(page.locator("iframe")).toHaveCount(1);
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
