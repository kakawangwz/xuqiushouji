import { expect, test } from "@playwright/test";

// US3: the right panel shows intent/fields; evidence links back to the source.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US3 analysis panel and linking", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("right panel shows understanding and links to source message", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E US3 理解面板");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士，从 2 个改成 3 个；每月排班一次。");
    await page.getByRole("button", { name: /发\s*送/ }).click();

    const card = page.locator(".requirement-card").first();
    await expect(card).toBeVisible({ timeout: 90_000 });

    // Right column: this turn's understanding.
    await expect(page.getByText("本轮意图理解", { exact: true })).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText("主意图")).toBeVisible();
    await expect(page.getByText("涉及维度")).toBeVisible();
    await expect(page.getByText("抽取字段候选")).toBeVisible();
    await expect(page.getByText("最低覆盖人数").first()).toBeVisible();

    // Left -> middle -> right linkage through the evidence chain.
    await card.click();
    await page.getByRole("tab", { name: "证据链" }).click();
    await page.getByRole("button", { name: "定位来源消息" }).first().click();
    await page.keyboard.press("Escape");
    await expect(page.locator(".message-bubble.user.selected").first()).toBeVisible();
    await expect(page.getByText("本轮意图理解", { exact: true })).toBeVisible();
  });
});
