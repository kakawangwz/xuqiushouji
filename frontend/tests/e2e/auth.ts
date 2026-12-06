import { expect } from "@playwright/test";
import type { Page } from "@playwright/test";

export const DEFAULT_SUBJECT = process.env.E2E_SUBJECT ?? "wang.nurse";

/** Open the local harness directly; no login form or password. */
export async function gotoApp(page: Page, subject?: string): Promise<void> {
  const query = subject ? `?as=${encodeURIComponent(subject)}` : "";
  await page.goto(`/sessions${query}`);
  await expect(page.getByText("我的需求收集会话")).toBeVisible({ timeout: 30_000 });
}
