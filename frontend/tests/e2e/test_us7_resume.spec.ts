import { expect, test } from "@playwright/test";

// US7: scenario parameters, reload and history resume keep messages/requirements.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US7 scenario and resume", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("local optimization session survives reload and history resume", async ({ page }) => {
    const title = `E2E US7 恢复 ${Date.now()}`;
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill(title);
    await page.getByRole("radio", { name: /局部优化/ }).click();
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士，从 2 个改成 3 个；每月排班一次。");
    await page.getByRole("button", { name: /发\s*送/ }).click();
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 90_000 });

    // Reload: messages and requirements are rebuilt from REST snapshots.
    await page.reload();
    await expect(page.getByText(title).first()).toBeVisible({ timeout: 20_000 });
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByText("普通病区夜班至少 3 个护士", { exact: false }).first(),
    ).toBeVisible();

    // Resume from the history list.
    await page.getByRole("button", { name: "返回会话列表" }).click();
    const row = page.locator(".ant-list-item").filter({ hasText: title }).first();
    await expect(row).toBeVisible({ timeout: 15_000 });
    await row.getByRole("button", { name: /打\s*开/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 30_000 });
  });
});
