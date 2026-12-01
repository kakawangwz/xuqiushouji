import { expect, test } from "@playwright/test";

// The right panel follows the latest user message unless a historical message
// is pinned; sending clears the pin, and switching sessions resets it.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("intent panel follows latest", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("pins history, returns to latest, and resets across sessions", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E 意图面板跟随最新");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    const rightPanel = page.locator('section[aria-label="本轮意图理解"]');

    const send = async (text: string) => {
      await composer.fill(text);
      await page.getByRole("button", { name: /发\s*送/ }).click();
      await expect(page.locator(".message-bubble.user", { hasText: text })).toBeVisible({
        timeout: 30_000,
      });
    };

    await send("普通病区夜班至少 2 个护士。");
    await expect(rightPanel.getByText("最低覆盖人数")).toBeVisible({ timeout: 90_000 });
    await expect(
      rightPanel.locator("tr", { hasText: "最低覆盖人数" }).getByText(/2/, { exact: false }),
    ).toBeVisible();

    await send("普通病区夜班至少 3 个护士。");
    await expect(
      rightPanel.locator("tr", { hasText: "最低覆盖人数" }).getByText(/3/, { exact: false }),
    ).toBeVisible({ timeout: 90_000 });

    // Pin the first message and verify the panel stays on it.
    const firstUserMessage = page.locator(".message-bubble.user", {
      hasText: "普通病区夜班至少 2 个护士。",
    });
    await firstUserMessage.click();
    await expect(rightPanel.getByText("正在查看历史解析")).toBeVisible();
    await expect(
      rightPanel.locator("tr", { hasText: "最低覆盖人数" }).getByText(/2/, { exact: false }),
    ).toBeVisible();

    // Sending a message clears the historical pin and follows the new message.
    await send("普通病区夜班至少 4 个护士。");
    await expect(rightPanel.getByText("正在查看历史解析")).toHaveCount(0);
    await expect(
      rightPanel.locator("tr", { hasText: "最低覆盖人数" }).getByText(/4/, { exact: false }),
    ).toBeVisible({ timeout: 90_000 });

    // Pin A again, then use the explicit "回到最新" action.
    await firstUserMessage.click();
    await expect(rightPanel.getByText("正在查看历史解析")).toBeVisible();
    await expect(
      rightPanel.locator("tr", { hasText: "最低覆盖人数" }).getByText(/2/, { exact: false }),
    ).toBeVisible();

    await rightPanel.getByRole("button", { name: "回到最新" }).click();
    await expect(rightPanel.getByText("正在查看历史解析")).toHaveCount(0);
    await expect(
      rightPanel.locator("tr", { hasText: "最低覆盖人数" }).getByText(/4/, { exact: false }),
    ).toBeVisible({ timeout: 90_000 });

    // Pin again, then switch to a brand-new session: the old message must not leak.
    await firstUserMessage.click();
    await expect(rightPanel.getByText("正在查看历史解析")).toBeVisible();

    await page.getByLabel("返回会话列表").click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();
    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E 意图面板会话切换");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    await expect(page.getByText("正在查看历史解析")).toHaveCount(0);
    await expect(page.getByText("有新解析，回到最新")).toHaveCount(0);
  });
});
