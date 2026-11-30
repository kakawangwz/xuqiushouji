import { expect, test } from "@playwright/test";

test.use({ permissions: ["clipboard-read", "clipboard-write"] });

// US6: generate a STAGE report, preview and copy its Markdown, then see the version.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US6 report snapshot", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("generate, preview, copy and list a STAGE report", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E US6 报告");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士，从 2 个改成 3 个；每月排班一次。");
    await page.getByRole("button", { name: /发\s*送/ }).click();
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 90_000 });

    await page.getByRole("tab", { name: "报告" }).click();
    await page.getByRole("button", { name: "阶段报告" }).click();
    await expect(page.getByText(/STAGE\s*V1/).first()).toBeVisible({ timeout: 30_000 });

    await page.getByRole("button", { name: "预览 Markdown" }).click();
    await expect(page.getByText(/STAGE 报告/).first()).toBeVisible({ timeout: 15_000 });

    await page.getByRole("button", { name: "复制 Markdown" }).click();
    const clipboard = await page.evaluate(() => navigator.clipboard.readText());
    expect(clipboard).toContain("报告");

    await page.keyboard.press("Escape");
    await expect(page.getByText(/STAGE\s*V1/).first()).toBeVisible();
  });
});
