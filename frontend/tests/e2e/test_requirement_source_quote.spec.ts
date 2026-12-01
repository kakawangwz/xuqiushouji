import { expect, test } from "@playwright/test";

// The requirement card shows the redacted source quote and can locate its message.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("requirement source quote", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("shows the quote and locates the source message", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E 需求原话");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士。");
    await page.getByRole("button", { name: /发\s*送/ }).click();

    const card = page.locator(".requirement-card").first();
    await expect(card).toBeVisible({ timeout: 90_000 });
    await expect(card.getByText(/至少 3 个护士/)).toBeVisible();
    await expect(card.getByRole("button", { name: "查看原话" })).toBeVisible();

    await card.getByRole("button", { name: "查看原话" }).click();

    await expect(page.locator(".message-bubble.user.selected").first()).toBeVisible();
    const rightPanel = page.locator('section[aria-label="本轮意图理解"]');
    await expect(rightPanel.getByText("最低覆盖人数")).toBeVisible({ timeout: 30_000 });
  });
});
