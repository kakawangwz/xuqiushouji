import { expect, test } from "@playwright/test";

// T161: labels, keyboard navigation and focus order for the core desktop flows.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";
const SEEDED_SESSION_ID =
  process.env.E2E_SEEDED_SESSION_ID ?? process.env.E2E_CONFLICT_SESSION_ID;

test.describe("accessibility", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("login form has labels and a sane keyboard focus order", async ({ page }) => {
    await page.goto("/login");
    const subject = page.getByLabel("账号");
    const password = page.getByLabel("密码");
    await expect(subject).toBeVisible();
    await expect(password).toBeVisible();

    await subject.fill(USERNAME);
    await password.fill(PASSWORD);
    await password.focus();
    await page.keyboard.press("Tab");
    const loginButton = page.getByRole("button", { name: /登\s*录/ });
    await expect(loginButton).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByText("我的需求收集会话")).toBeVisible();
  });

  test("requirement card is keyboard operable and composer focus order works", async ({
    page,
  }) => {
    test.skip(
      !SEEDED_SESSION_ID,
      "Set E2E_SEEDED_SESSION_ID (from tests/e2e/seed_us5_conflict.py)",
    );
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.goto(`/sessions/${SEEDED_SESSION_ID}`);
    await expect(page.getByLabel("需求清单")).toBeVisible();
    const card = page.locator(".requirement-card").first();
    await expect(card).toBeVisible({ timeout: 30_000 });
    await card.focus();
    await expect(card).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("tab", { name: "证据链" })).toBeVisible();
    await page.keyboard.press("Escape");

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("键盘测试");
    await composer.focus();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: /发\s*送/ })).toBeFocused();
  });
});
