import { expect, test } from "@playwright/test";

// US5: resolve a seeded conflict; requirements return to TO_CONFIRM, not CONFIRMED.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";
const SESSION_ID = process.env.E2E_CONFLICT_SESSION_ID;

test.describe("US5 conflict resolution", () => {
  test.skip(
    !process.env.E2E_RUN || !SESSION_ID,
    "Set E2E_RUN=1 and E2E_CONFLICT_SESSION_ID (from tests/e2e/seed_us5_conflict.py)",
  );

  test("resolve a high-impact conflict", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.goto(`/sessions/${SESSION_ID}`);
    await expect(page.getByLabel("需求清单")).toBeVisible();

    await page.getByRole("tab", { name: "冲突 / 跟进" }).click();
    await expect(page.getByText("高影响").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("VALUE_CONFLICT").first()).toBeVisible();
    await expect(page.getByText("OPEN").first()).toBeVisible();

    await page.getByRole("button", { name: "记录解决结论" }).first().click();
    await page.getByLabel("解决结论（必填）").fill("E2E 冲突解决结论");
    await page.getByRole("button", { name: "保存结论" }).click();

    await expect(page.getByText("RESOLVED").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("E2E 冲突解决结论")).toBeVisible();
    // Resolved requirements must be re-opened for confirmation, never CONFIRMED.
    await expect(page.getByText("待确认").first()).toBeVisible({ timeout: 15_000 });
  });
});
