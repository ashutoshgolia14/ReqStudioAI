import { expect, test } from "@playwright/test";

test("workspace shell loads and displays live platform data", async ({ page }) => {
  const response = await page.goto("/");
  expect(response?.ok()).toBeTruthy();
  await expect(page).toHaveTitle("ReqStudio");
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
  await expect(page.getByText("Responding", { exact: true })).toBeVisible();
  await expect(page.getByText("modular-monolith", { exact: true })).toBeVisible();
});

test("platform, readiness, protected identity and OIDC discovery endpoints work", async ({ request }) => {
  const platform = await request.get("/api/v1/platform/info");
  expect(platform.ok()).toBeTruthy();
  expect(await platform.json()).toMatchObject({ name: "ReqStudio", api_version: "v1", architecture: "modular-monolith" });

  const readiness = await request.get("/api/v1/health/ready");
  expect(readiness.ok()).toBeTruthy();
  expect(await readiness.json()).toMatchObject({ status: "ready", checks: { database: "ok", redis: "ok" } });

  const identity = await request.get("/api/v1/auth/me");
  expect(identity.status()).toBe(401);

  const discovery = await request.get("http://127.0.0.1:8081/realms/reqstudio/.well-known/openid-configuration");
  expect(discovery.ok()).toBeTruthy();
  expect(await discovery.json()).toMatchObject({ issuer: "http://localhost:8081/realms/reqstudio" });
});
