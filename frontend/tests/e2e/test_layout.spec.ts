import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

// T160: desktop layout at 1440/1024, empty state and error state.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

async function login(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("账号").fill(USERNAME);
  await page.getByLabel("密码").fill(PASSWORD);
  await page.getByRole("button", { name: /登\s*录/ }).click();
  await expect(page.getByText("我的需求收集会话")).toBeVisible();
}

async function columnCount(page: Page): Promise<number> {
  return page
    .locator(".workspace-root")
    .evaluate((element) => getComputedStyle(element).gridTemplateColumns.split(" ").filter(Boolean).length);
}

test.describe("desktop layout", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("three columns at 1440 collapse to one at 1024, empty state shown", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await login(page);

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E 布局审计");
    await page.getByRole("button", { name: /创\s*建/ }).click();

    await expect(page.getByLabel("需求清单")).toBeVisible();
    await expect(
      page.getByText("还没有需求事项，在中间对话区描述排班诉求后会生成需求卡"),
    ).toBeVisible();
    expect(await columnCount(page)).toBe(3);

    await page.setViewportSize({ width: 1024, height: 900 });
    expect(await columnCount(page)).toBe(1);
  });

  test("unknown session shows the error state with a way back", async ({ page }) => {
    await login(page);
    await page.goto(`/sessions/${crypto.randomUUID()}`);
    await expect(page.getByText("加载失败")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: "返回会话列表" })).toBeVisible();
  });
});
