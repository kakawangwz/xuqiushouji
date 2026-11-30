import { expect, test } from "@playwright/test";

// US2: confirm keeps authority TO_VERIFY; withdraw keeps the version chain.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US2 confirm and withdraw", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("confirm then withdraw with version history", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E US2 确认与撤回");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士，从 2 个改成 3 个；每月排班一次。");
    await page.getByRole("button", { name: /发\s*送/ }).click();

    const card = page.locator(".requirement-card").first();
    await expect(card).toBeVisible({ timeout: 90_000 });
    await card.click();

    // Edit creates a new appended version before confirmation.
    await page.getByRole("button", { name: /编\s*辑/ }).click();
    await page.getByLabel("标题").fill("E2E 修改后的需求");
    await page.getByRole("button", { name: /提\s*交/ }).click();
    await expect(page.getByText(/当前版本 V2/)).toBeVisible({ timeout: 15_000 });

    const confirmButton = page.getByRole("button", { name: "确认该版本" });
    await expect(confirmButton).toBeEnabled({ timeout: 15_000 });
    await confirmButton.click();
    await page.getByLabel("确认备注").fill("E2E 确认");
    await page.getByRole("button", { name: /提\s*交/ }).click();

    await expect(page.getByText("已确认", { exact: true }).first()).toBeVisible({
      timeout: 15_000,
    });
    // Confirmation must not upgrade the authority status.
    await expect(page.getByText("待核验", { exact: true }).first()).toBeVisible();

    await page.getByRole("button", { name: /撤\s*回/ }).click();
    await page.getByLabel("撤回原因").fill("E2E 撤回");
    await page.getByRole("button", { name: /提\s*交/ }).click();
    await expect(page.getByText("已撤回", { exact: true }).first()).toBeVisible({
      timeout: 15_000,
    });

    await page.getByRole("tab", { name: "版本历史" }).click();
    await expect(page.getByText(/V2\s*·/).first()).toBeVisible();
    await expect(page.getByText(/V1\s*·/).first()).toBeVisible();
  });
});
