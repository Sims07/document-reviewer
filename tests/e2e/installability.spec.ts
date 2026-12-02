import { test, expect } from "@playwright/test";

test("declares a unique installable app on the Pages subpath", async ({
  page,
  request,
  context,
  browserName,
}) => {
  await page.goto("./");
  const link = page.locator('link[rel="manifest"]');
  const href = await link.getAttribute("href");
  expect(href).toBeTruthy();
  const url = new URL(href ?? "", page.url());
  const response = await request.get(url.href);
  expect(response.ok()).toBe(true);
  const manifest = await response.json();
  expect(manifest.name).toBe("Document Reviewer");
  expect(manifest.id).toBe("/document-reviewer/");
  const start = new URL(manifest.start_url, url);
  expect(start.href).toBe(page.url());
  expect(new URL(manifest.id, start.origin).href).toBe(start.href);
  expect(new URL(manifest.scope, url).href).toBe(start.href);
  expect(manifest.display).toBe("standalone");
  expect(manifest.icons).toEqual(
    expect.arrayContaining([
      expect.objectContaining({ sizes: "192x192", type: "image/png" }),
      expect.objectContaining({ sizes: "512x512", type: "image/png" }),
    ]),
  );
  for (const size of [192, 512]) {
    const icon = await request.get(new URL("icon-" + size + ".png", url).href);
    expect(icon.ok()).toBe(true);
    const bytes = await icon.body();
    expect(bytes.readUInt32BE(16)).toBe(size);
    expect(bytes.readUInt32BE(20)).toBe(size);
  }

  if (browserName === "chromium") {
    await page.evaluate(() =>
      navigator.serviceWorker.ready.then(() => undefined),
    );
    await page.reload();
    await expect
      .poll(() =>
        page.evaluate(() => Boolean(navigator.serviceWorker.controller)),
      )
      .toBe(true);
    const session = await context.newCDPSession(page);
    try {
      await expect
        .poll(async () => {
          const result = await session.send("Page.getInstallabilityErrors");
          return result.installabilityErrors;
        })
        .toEqual([]);
    } finally {
      await session.detach();
    }
  }
});
