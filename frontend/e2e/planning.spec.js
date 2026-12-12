import { test, expect } from "@playwright/test";

for (const width of [1280, 390]) {
  test("cross-role workflow at width " + width, async ({page}) => {
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.setViewportSize({width, height: 850});
    await page.goto("/");
    await page.getByRole("link", {name:"Staffing"}).click();
    await page.getByText("Start as planner").click();
    const submit = page.getByRole("button", {name:"Submit for review"});
    await page.getByText("S$500", {exact:true}).click();
    await expect(page.getByRole("status")).toContainText("Short by $40.00");
    await expect(submit).toBeDisabled();
    await page.getByText("S$580", {exact:true}).click();
    await expect(page.getByText("Over budget")).toBeVisible();
    await page.getByText("S$650", {exact:true}).click();
    await page.getByLabel("Objective").selectOption("reserve");
    await page.getByText("Explain choice").click();
    await expect(page.getByText(/Both options fit/)).toBeVisible();
    await submit.click();
    await expect(page.getByText("Decision log · v1")).toBeVisible();
    const actor = page.getByLabel("Demo identity");
    await actor.selectOption("demo-other");
    await expect(page.getByRole("alert")).toContainText("unavailable");
    await expect(page.getByText(/Decision log/)).toHaveCount(0);
    await actor.selectOption("demo-reviewer");
    await page.getByRole("button", {name:"Approve"}).click();
    await expect(page.getByText("approved", {exact:true}).first()).toBeVisible();
    await actor.selectOption("demo-executor");
    await page.getByText("Simulate once").click();
    await expect(page.getByText(/Simulation receipt/)).toBeVisible();
    await expect(page.getByText(/Budget · SGD/)).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect(errors).toEqual([]);
  });
}
