import { expect, test } from "@playwright/test";
import { gotoApp } from "./auth";

// T161: labels, keyboard navigation and focus order for the core desktop flows.
const SEEDED_SESSION_ID =
  process.env.E2E_SEEDED_SESSION_ID ?? process.env.E2E_CONFLICT_SESSION_ID;

test.describe("accessibility", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("direct link enters the harness and the switch-user control is keyboard operable", async ({
    page,
  }) => {
    await gotoApp(page);

    const switcher = page.getByRole("combobox", { name: "切换用户" });
    await expect(switcher).toBeVisible();
    await switcher.focus();
    await expect(switcher).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByText("赵制度核验人（zhao.policy）")).toBeVisible();
    await page.keyboard.press("Escape");
  });

  test("requirement card is keyboard operable and composer focus order works", async ({
    page,
  }) => {
    test.skip(
      !SEEDED_SESSION_ID,
      "Set E2E_SEEDED_SESSION_ID (from tests/e2e/seed_us5_conflict.py)",
    );
    await gotoApp(page);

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
