import { expect, test } from "@playwright/test";

test("workspace shell loads and displays live platform data", async ({ page }) => {
  const response = await page.goto("/");
  expect(response?.ok()).toBeTruthy();
  await expect(page).toHaveTitle("ReqStudio");
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
  await expect(page.getByText("Responding", { exact: true })).toBeVisible();
  await expect(page.getByText("modular-monolith", { exact: true })).toBeVisible();
});

test("frontend reverse proxy exposes platform, readiness and protected identity APIs", async ({ request }) => {
  const platform = await request.get("/api/v1/platform/info");
  expect(platform.ok()).toBeTruthy();
  expect(await platform.json()).toMatchObject({
    name: "ReqStudio",
    api_version: "v1",
    architecture: "modular-monolith",
  });

  const readiness = await request.get("/api/v1/health/ready");
  expect(readiness.ok()).toBeTruthy();
  expect(await readiness.json()).toMatchObject({
    status: "ready",
    checks: { database: "ok", redis: "ok" },
  });

  const identity = await request.get("/api/v1/auth/me");
  expect(identity.status()).toBe(401);
});
