import { expect, test } from "@playwright/test";

// US1: create a session, send a multi-dimension message, see a traceable
// requirement card on the left. Requires a running backend + seeded tenant.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US1 requirement capture", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("create session and capture requirements with evidence", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    // Ant Design inserts a space between two Chinese characters ("登 录").
    await page.getByRole("button", { name: /登\s*录/ }).click();

    await expect(page.getByText("我的需求收集会话")).toBeVisible();
    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E 住院病区护理排班需求");
    await page.getByRole("button", { name: /创\s*建/ }).click();

    await expect(page.getByLabel("需求清单")).toBeVisible();
    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士，从 2 个改成 3 个；每月排班一次。");
    await page.getByRole("button", { name: /发\s*送/ }).click();

    // Real model calls can take 10–20s; allow a generous window.
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 90_000 });
    const card = page.locator(".requirement-card").first();
    await expect(card.getByText("处理状态").or(card.locator(".ant-tag").first())).toBeVisible();
    await card.getByRole("button", { name: "查看详情与版本链" }).click();
    await expect(page.getByText("证据链")).toBeVisible();
  });
});
