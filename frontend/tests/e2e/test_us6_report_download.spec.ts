import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

// US6: download a generated STAGE report as a Markdown file.
const USERNAME = process.env.E2E_USERNAME ?? "wang.nurse";
const PASSWORD = process.env.E2E_PASSWORD ?? "Pilot-Ward-2026!";

test.describe("US6 report download", () => {
  test.skip(!process.env.E2E_RUN, "Set E2E_RUN=1 with a running backend to execute");

  test("downloads the fixed snapshot as a .md file", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("账号").fill(USERNAME);
    await page.getByLabel("密码").fill(PASSWORD);
    await page.getByRole("button", { name: /登\s*录/ }).click();
    await expect(page.getByText("我的需求收集会话")).toBeVisible();

    await page.getByRole("button", { name: "新建会话" }).click();
    await page.getByLabel("会话标题").fill("E2E US6 报告下载");
    await page.getByRole("button", { name: /创\s*建/ }).click();
    await expect(page.getByLabel("需求清单")).toBeVisible();

    const composer = page.getByLabel("输入排班需求描述");
    await composer.fill("普通病区夜班至少 3 个护士。");
    await page.getByRole("button", { name: /发\s*送/ }).click();
    await expect(page.locator(".requirement-card").first()).toBeVisible({ timeout: 90_000 });

    await page.getByRole("tab", { name: "报告" }).click();
    await page.getByRole("button", { name: "阶段报告" }).click();
    await expect(page.getByText(/STAGE\s*V1/).first()).toBeVisible({ timeout: 30_000 });

    await page.getByRole("button", { name: "预览 Markdown" }).click();
    await expect(page.getByText(/STAGE 报告/).first()).toBeVisible({ timeout: 15_000 });

    const downloadPromise = page.waitForEvent("download");
    await page
      .getByRole("button", { name: "下载 阶段报告 V1 Markdown" })
      .click();
    const download = await downloadPromise;

    const filename = download.suggestedFilename();
    expect(filename.endsWith(".md")).toBe(true);
    expect(filename).toContain("阶段报告");
    expect(filename).toContain("V1");
    expect(filename).toContain("E2E US6 报告下载");

    const path = await download.path();
    expect(path).not.toBeNull();
    const content = await readFile(path as string, "utf-8");
    expect(content).toContain("STAGE 报告");
    expect(content).toContain("V1");
  });
});
