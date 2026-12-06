import { expect, test } from "@playwright/test";
import { gotoApp } from "./auth";

test.describe("local passwordless login", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("opens the harness directly and switches users without a login page", async ({ page }) => {
    await gotoApp(page);

    const switcher = page.getByRole("combobox", { name: "切换用户" });
    await expect(switcher).toBeVisible();
    await switcher.focus();
    await page.keyboard.press("Enter");
    await page.getByText("租户管理员（admin.tenant）").click();

    await expect(
      page.getByRole("button", { name: "受控删除" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(page).toHaveURL(/\/sessions$/);
  });

  test("role-specific subjects work through ?as=", async ({ page }) => {
    await gotoApp(page, "zhao.policy");
    await expect(page.getByRole("combobox", { name: "切换用户" })).toBeVisible();
    await expect(page.getByRole("button", { name: "受控删除" })).toHaveCount(0);
  });
});
