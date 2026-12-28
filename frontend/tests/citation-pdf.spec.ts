import { expect, test, type Page } from "@playwright/test";
import { signedIn } from "./session";

const id = "32022R2554_DE";
const version = "2022-12-14";
const citation = {
  document_id: id,
  version,
  article: "Artikel 26",
  page: 46,
  page_start: 46,
  page_end: 46,
  quote: "führen mindestens alle drei Jahre anhand von TLPT erweiterte Tests durch.",
};

/** Ask a question with simulated citations and open the first one. */
async function openCitation(page: Page, citations: (typeof citation)[]) {
  await page.route("**/ask", (route) => route.fulfill({ json: { answer: "TLPT [1]", citations } }));
  await page.route("**/documents/" + id, (route) => {
    expect(route.request().headers().authorization).toBe("Bearer test-token");
    return route.fulfill({
      json: { id, version_date: version, title: "DORA", attribution: "EUR-Lex", binding_note: "" },
    });
  });
  await page.route("**/documents/" + id + "/file", (route) => {
    expect(route.request().headers().authorization).toBe("Bearer test-token");
    return route.fulfill({
      path: "../docs/analysis/unlabled-pdfs/regulation/32022R2554_DE.pdf",
      contentType: "application/pdf",
    });
  });
  await signedIn(page);
  await page.goto("/search?lang=de");
  await page.locator("#question").fill("Wie oft?");
  await page.locator("#question").press("Enter");
  await page.locator(".cite").click();
}

test("return to the centered DORA quote after scrolling inside the PDF", async ({ page }) => {
  await openCitation(page, [citation, { ...citation, quote: "Unauffindbarer Wortlaut" }]);

  const pdf = page.getByRole("region", { name: "DORA" });
  const button = page.getByRole("button", { name: "Zurück zum Zitat" });
  const quote = pdf.getByText("von TLPT erweiterte", { exact: true });
  async function expectCentered() {
    await expect(quote).toBeVisible({ timeout: 10000 });
    const panel = await pdf.boundingBox();
    const line = await quote.boundingBox();
    expect(Math.abs(line!.y + line!.height / 2 - panel!.y - panel!.height / 2)).toBeLessThan(12);
    await expect(button).toBeHidden();
  }
  await expectCentered();
  for (const distance of [2000, -2000]) {
    await pdf.evaluate((element, delta) => element.scrollBy(0, delta), distance);
    await button.click({ timeout: 3000 });
    await expectCentered();
  }

  await page.locator(".pick-source").nth(1).click();
  const sheet = pdf.locator('[data-page-number="46"] canvas');
  await expect(sheet).toBeVisible();
  await pdf.evaluate((element) => element.scrollBy(0, 1000));
  await page.getByRole("button", { name: "Zur zitierten Seite" }).click();
  await expect(sheet).toBeVisible();
  const panel = await pdf.boundingBox();
  const canvas = await sheet.boundingBox();
  expect(Math.abs(canvas!.y + canvas!.height / 2 - panel!.y - panel!.height / 2)).toBeLessThan(3);
});

test("a quote on a later page of its passage opens on that page", async ({ page }) => {
  await openCitation(page, [{ ...citation, page: 45, page_start: 45 }]);

  const quote = page.getByRole("region", { name: "DORA" }).getByText("von TLPT erweiterte", { exact: true });
  await expect(quote).toBeInViewport({ timeout: 10000 });
  await expect(page.getByRole("link", { name: "PDF öffnen" })).toHaveAttribute("href", /^blob:.*#page=46$/);
});

test("the PDF link opens the loaded document in a new tab", async ({ page, context }) => {
  await openCitation(page, [citation]);
  const opened = context.waitForEvent("page");
  await page.getByRole("link", { name: "PDF öffnen" }).click();
  await expect(await opened).toHaveURL(/^blob:.*#page=46$/);
});

test("an expired session while opening a source asks for a new login", async ({ page }) => {
  await openCitation(page, [citation]);
  await expect(page.getByRole("link", { name: "PDF öffnen" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.route("**/documents/" + id, (route) => route.fulfill({ status: 401, json: {} }));
  await page.locator(".cite").click();
  await expect(page.getByText("Deine Sitzung ist abgelaufen")).toBeVisible();
  await expect(page.locator(".turn")).toHaveCount(0);
});
