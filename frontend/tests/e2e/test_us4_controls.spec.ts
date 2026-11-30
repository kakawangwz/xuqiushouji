import { expect, test } from "@playwright/test";

// US4: listening/pause/resume and deferring a planned question.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US4 dialogue controls", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("listen, pause, resume and defer a question", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E US4 对话控制");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士，从 2 个改成 3 个；每月排班一次。");
    await page.getByRole("button", { name: /发\s*送/ }).click();
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 90_000 });

    // LISTENING: still parsed, but no automatic follow-up.
    await page.getByRole("button", { name: "静默倾听" }).click();
    await expect(
      page.getByText("静默倾听中：消息仍会被解析，但不会自动追问。"),
    ).toBeVisible();

    // PAUSED then RESUME.
    await page.getByRole("button", { name: /暂\s*停/ }).click();
    await expect(
      page.getByText("会话已暂停：只接受恢复或结束命令。"),
    ).toBeVisible();
    await page.getByRole("button", { name: /恢\s*复/ }).click();
    await expect(
      page.getByText("会话已暂停：只接受恢复或结束命令。"),
    ).toBeHidden();

    // Defer the first eligible question; the node status becomes deferred.
    await page.getByRole("tab", { name: "问题计划与控制" }).click();
    await expect(
      page.getByText("动态问题计划（每轮只问一个主要问题）"),
    ).toBeVisible();
    await expect(page.getByText("下一问：")).toBeVisible();
    await page.locator("button:enabled").filter({ hasText: /延\s*后/ }).first().click();
    await expect(page.getByText("已延后").first()).toBeVisible({ timeout: 15_000 });
  });
});
