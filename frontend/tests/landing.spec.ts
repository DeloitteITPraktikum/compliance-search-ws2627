import { expect, test, type Page } from "@playwright/test";
import { signedIn } from "./session";

async function afterLayout(page: Page) {
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      }),
  );
}

async function landing(page: Page, url = "/") {
  await page.goto(url);
  await page.waitForFunction(() => document.querySelector<HTMLElement>(".rl-plate")?.style.opacity);
  await page.evaluate(() => document.fonts.ready);
  await afterLayout(page);
}

// Use the measured scroll distance so the same checks work on phones and desktops.
async function storyFrame(page: Page, progress: number, offset = 0) {
  await page.locator("#rl-journey").evaluate(
    (story: HTMLElement, { progress, offset }) => {
      const distance = story.offsetHeight - story.querySelector<HTMLElement>(".rl-stage")!.offsetHeight;
      const start = scrollY + story.getBoundingClientRect().top;
      scrollTo({ top: start + (progress / 4.2) * distance + offset, behavior: "instant" });
    },
    { progress, offset },
  );
  await afterLayout(page);
}

async function navigation(page: Page, pinned: boolean) {
  // Opacity alone cannot tell whether an invisible header still intercepts clicks.
  await page.waitForFunction((pinned) => {
    function clickable(selector: string) {
      const el = document.querySelector(selector)!;
      const rect = el.getBoundingClientRect();
      return (
        rect.width > 0 &&
        el.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2))
      );
    }
    return (
      document.querySelector<HTMLElement>("#masthead")?.inert === pinned &&
      clickable(".rl-top") === pinned &&
      clickable("#masthead .brand") !== pinned &&
      clickable(".open-search") !== pinned
    );
  }, pinned);
}

test("all six examples have a quotation and an editable draft link", async ({ page }) => {
  await landing(page);
  const drawn = await page.locator("#streams").evaluate((canvas: HTMLCanvasElement) => {
    const { width, height } = canvas;
    const pixels = canvas.getContext("2d")!.getImageData(0, 0, width, height).data;
    return pixels.some((value) => value !== 0);
  });
  expect(drawn).toBe(true);
  const topics = page.locator("#documents [data-source]");
  const keys = await topics.evaluateAll((items) => items.map((item) => item.getAttribute("data-source")));
  expect(keys.sort()).toEqual(["ai", "crr", "dora", "eba", "marisk", "mica"]);
  for (const key of keys) {
    await page.locator(`[data-source="${key}"]`).click();
    await expect(page.locator("#example mark")).toBeVisible();
    await expect(page.locator(".open-search")).toHaveAttribute("href", `/search?example=${key}&lang=en`);
    await page.locator("#example .back").click();
  }
  await expect(page.locator(".open-search")).toHaveAttribute("href", "/search");
  await expect(page.locator("#rl-journey :is(a,button,input,[role=button])")).toHaveCount(1);
  await expect(page.locator(".lb-library :is(a,button,input,[role=button])")).toHaveCount(0);
  await expect(page.locator(".lb-book")).toHaveCount(3);
  await expect(page.locator(".lb-sources dd span")).toHaveCount(11);
  await expect(page.locator(".rl-transcript")).toContainText(
    /MaRisk.*30.*Institutsgruppe.*EBA.*37.*reference number/,
  );
});

test("German story cites the German EBA passage and shows its original page", async ({ page }) => {
  await landing(page, "/?lang=de");
  const field = page.locator("#rl-field");
  await field.evaluate((canvas: HTMLCanvasElement) => {
    const context = canvas.getContext("2d")!;
    const draw = context.fillText.bind(context);
    context.fillText = (text, ...args) => {
      if (text.includes("Referenznummer")) canvas.dataset.drawnQuote = text;
      draw(text, ...args);
    };
  });
  await storyFrame(page, 1.9);
  await expect(field).toHaveAttribute("data-drawn-quote", /eine Referenznummer/);
  const transcript = page.locator(".rl-transcript");
  await expect(transcript).toContainText(/EBA.*Tz. 54 a.*S. 23/);
  await expect(transcript.locator("blockquote").last()).toHaveAttribute("lang", "de");
  await expect(transcript.locator("mark").last()).toHaveText("eine Referenznummer");
  await expect(page.locator('.rl-library-page[data-doc="eba"]')).toHaveAttribute("src", "/landing/eba-de.png");
});

test("navigation hands off exactly at the pinned story and returns for the flying page", async ({ page }) => {
  await landing(page);
  await storyFrame(page, 0, -1);
  await navigation(page, false);
  await storyFrame(page, 0);
  await navigation(page, true);
  await expect(page.locator(".rl-query h2")).toContainText("intragroup outsourcing");
  await storyFrame(page, 4.2);
  await navigation(page, true);
  await expect(page.locator(".rv-screen")).toBeVisible();
  await expect(page.locator(".rv-answer .rv-cite")).toHaveCount(2);
  await storyFrame(page, 4.2, 1);
  await navigation(page, false);
  await storyFrame(page, 4.2, 425);
  await expect(page.locator(".rl-bridge")).toBeVisible();
  await storyFrame(page, 1.04);
  await navigation(page, true);
  await page.locator(".rl-top").click();
  await expect.poll(() => page.evaluate(() => scrollY)).toBe(0);
  await navigation(page, false);
});

for (const mobile of [false, true]) {
  test(`the press overlaps the folding text on ${mobile ? "mobile" : "desktop"}`, async ({ page }) => {
    if (mobile) await page.setViewportSize({ width: 390, height: 844 });
    await landing(page, mobile ? "/?lang=de" : "/");
    async function frame(progress: number) {
      await storyFrame(page, progress);
      return page.locator(".rl-query").evaluate((query) => {
        const text = query.querySelector(".rl-phrase")!.getBoundingClientRect();
        const button = query.querySelector(".rl-send")!.getBoundingClientRect();
        const flat = [query.parentElement!, query, ...query.children].every((node) => {
          const transform = getComputedStyle(node).transform;
          return transform === "none" || new DOMMatrixReadOnly(transform).is2D;
        });
        return {
          flat,
          width: text.width,
          size: button.width,
          x: button.left + button.width / 2,
          y: button.top + button.height / 2,
        };
      });
    }
    const start = await frame(0),
      fold = await frame(0.165),
      press = await frame(0.245);
    const closed = await frame(0.285),
      released = await frame(0.318);
    expect([start, fold, press, closed, released].every((f) => f.flat)).toBe(true);
    expect(fold.width).toBeLessThan(start.width);
    expect(press.width).toBeGreaterThan(0);
    expect(press.width).toBeLessThan(fold.width);
    expect(press.size).toBeLessThan(0.95 * released.size);
    expect(press.y).toBeGreaterThan(released.y);
    expect(closed.width).toBeLessThan(1);
    expect(closed.size).toBeGreaterThan(press.size);
    expect(closed.size).toBeLessThan(released.size);
    await storyFrame(page, 0.324);
    await expect(page.locator(".rl-send")).toBeHidden();
    // The canvas takes over at the exact position of the green button.
    const [r, g, b] = await page
      .locator("canvas#rl-field")
      .evaluate((canvas: HTMLCanvasElement, { x, y, size }) => {
        const rect = canvas.getBoundingClientRect();
        return Array.from(
          canvas
            .getContext("2d")!
            .getImageData(
              ((x + size / 4 - rect.left) * canvas.width) / rect.width,
              ((y - rect.top) * canvas.height) / rect.height,
              1,
              1,
            ).data,
        );
      }, released);
    expect(g > r && r > b && g - b > 110).toBe(true);
    expect(await frame(0.245)).toEqual(press);
  });
}

test("source stacks react to hover and the bilingual example cycles automatically", async ({ page }) => {
  await landing(page);
  await page.locator('#nav a[href="#rl-below"]').click();
  await page.waitForFunction(
    () =>
      Math.abs(
        document.querySelector("#rl-below")!.getBoundingClientRect().top -
          document.querySelector<HTMLElement>("#masthead")!.offsetHeight,
      ) < 2,
  );
  await navigation(page, false);
  await page.locator('.lb-book[data-slot="1"] .lb-sheet').hover();
  await expect(page.locator(".lb-sources [data-front]")).toHaveText("Outsourcing arrangements");
  await page.mouse.move(10, 10);
  await expect(page.locator(".lb-book[data-front] .lb-tab")).toHaveText("MaRisk");
  const slider = page.locator(".lb-example");
  await slider.evaluate((el) => el.scrollIntoView({ block: "center", behavior: "instant" }));
  await expect(slider).toHaveAttribute("data-language", "de");
  await slider.hover();
  await page.waitForTimeout(3300); // Keep the pointer here for more than a full language change.
  await expect(slider).toHaveAttribute("data-language", "de");
  await page.mouse.move(10, 10);
  await expect(slider).toHaveAttribute("data-language", "en");
});

test("the mobile menu and anchor survive a language change, reload and rotation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await landing(page);
  await page.locator("#hamburger").click();
  await page.locator("#nav [data-lang=de]").click();
  await expect(page.locator("#hamburger")).toBeFocused();
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await page.locator("#hamburger").click();
  await page.locator('#nav a[href="#rl-faq"]').click();
  const atFaq = async () =>
    expect
      .poll(() =>
        page.evaluate(() =>
          Math.abs(
            document.querySelector("#rl-faq")!.getBoundingClientRect().top -
              document.querySelector<HTMLElement>("#masthead")!.offsetHeight,
          ),
        ),
      )
      .toBeLessThan(2);
  await atFaq();
  await page.setViewportSize({ width: 844, height: 390 });
  await atFaq();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await atFaq();
  await expect(page.locator(".rl-stage")).toHaveCSS("position", "relative");
  await navigation(page, false);
  await page.locator(".lb-questions summary").first().click();
  await expect(page.locator(".lb-questions details[open] p")).toBeVisible();
});

test("reduced motion presents the complete story and both languages without pinning", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signedIn(page);
  await landing(page);
  await expect(page.locator(".rl-stage")).toHaveCSS("position", "relative");
  await expect(page.locator(".rl-plate:visible")).toHaveCount(4);
  await expect(page.locator(".lb-answer").last()).toHaveCSS("clip-path", "none");
  await page.locator(".rv-screen").scrollIntoViewIfNeeded();
  await navigation(page, false);
  await page.locator(".lb-search-link").click();
  await expect(page.locator("#question")).toHaveValue("");
});

test("the selected German example survives sign-in and citations work after submission", async ({
  page,
}) => {
  const questions: string[] = [];
  const source = {
    document_id: "example",
    version: "2024-05-29",
    article: "AT 9",
    page: 30,
    page_start: 30,
    page_end: 30,
    quote: "innerhalb einer Institutsgruppe",
  };
  await page.route("**/auth/login", (route) => route.fulfill({ json: { access_token: "test-token" } }));
  await page.route("**/chats", (route) => route.fulfill({ json: [] }));
  await page.route("**/ask", (route) => {
    expect(route.request().headers().authorization).toBe("Bearer test-token");
    questions.push(route.request().postDataJSON().question);
    return route.fulfill({ json: { answer: "Beispielantwort [1]", citations: [source] } });
  });
  await page.route("**/documents/example", (route) =>
    route.fulfill({
      json: {
        id: source.document_id,
        version_date: source.version,
        title: "MaRisk",
        attribution: "BaFin",
        binding_note: "Beispiel",
      },
    }),
  );
  await page.route("**/documents/example/file", (route) =>
    route.fulfill({ contentType: "text/plain", body: "PDF fixture" }),
  );

  await landing(page);
  await page.locator("[data-menu=language]").click();
  await page.locator("#language [data-lang=de]").click();
  await page.locator("[data-source=marisk]").click();
  const original = await page.locator("#example h1").innerText();
  await page.locator(".open-search").click();
  await page.getByLabel("Benutzername").fill("test-user");
  await page.getByLabel("Passwort", { exact: true }).fill("secret");
  await page.getByRole("button", { name: "Anmelden" }).click();
  const input = page.locator("#question");
  await expect(input).toHaveValue(original);
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  expect(questions).toEqual([]);
  await input.fill("Gilt das auch für unsere Gruppe?");
  await page.locator("#send").click();
  await page.getByRole("button", { name: "Quelle 1, AT 9" }).click();
  expect(questions).toEqual(["Gilt das auch für unsere Gruppe?"]);
  await expect(page.locator("#wording mark")).toHaveText(source.quote);
  await expect(page.locator("#evidence-panel .pdf")).toHaveAttribute(
    "href",
    "/documents/example/file#page=30",
  );
  await page.keyboard.press("Escape");
  await page.getByRole("link", { name: "Übersicht" }).click();
  await expect(page.locator("#reglens:visible")).toHaveCount(1);
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await storyFrame(page, 1.04);
  await navigation(page, true);
  await expect(page.locator("#rl-search h2")).toHaveText("Die Bedeutung zählt.");
});
