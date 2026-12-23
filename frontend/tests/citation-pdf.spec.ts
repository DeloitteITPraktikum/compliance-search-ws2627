import { expect, test } from "@playwright/test";
import { signedIn } from "./session";

test("return to the centered DORA quote after scrolling inside the PDF", async ({ page }) => {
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
  await page.route("**/ask", (route) =>
    route.fulfill({
      json: { answer: "TLPT [1]", citations: [citation, { ...citation, quote: "Unauffindbarer Wortlaut" }] },
    }),
  );
  await page.route("**/documents/" + id, (route) =>
    route.fulfill({
      json: { id, version_date: version, title: "DORA", attribution: "EUR-Lex", binding_note: "" },
    }),
  );
  await page.route("**/documents/" + id + "/file", (route) =>
    route.fulfill({
      path: "../docs/analysis/unlabled-pdfs/regulation/32022R2554_DE.pdf",
      contentType: "application/pdf",
    }),
  );
  await signedIn(page);
  await page.goto("/search?lang=de");
  await page.locator("#question").fill("Wie oft?");
  await page.locator("#question").press("Enter");
  await page.locator(".cite").click();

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
