import { expect, test, type Page } from "@playwright/test";
import { signedIn } from "./session";

const saved = "11111111-1111-4111-8111-111111111111";
const citation = {
  document_id: "example",
  version: "2024-05-29",
  article: "AT 9",
  page: 30,
  page_start: 30,
  page_end: 30,
  quote: "innerhalb einer Institutsgruppe",
};
const turn = { question: "Alte Frage?", response: { answer: "Alte Antwort [1]", citations: [citation] } };

/** Simulate the API with one saved chat. Returns the bodies sent to POST /ask. */
async function openSearch(page: Page, chatSaved = "true") {
  const asked: { question: string; chat_id: string }[] = [];
  let chats = [{ id: saved, title: turn.question, updated_at: "2026-12-28T10:00:00Z" }];
  await signedIn(page);
  await page.route("**/chats", (route) => route.fulfill({ json: chats }));
  await page.route("**/chats/" + saved, (route) => {
    expect(route.request().headers().authorization).toBe("Bearer test-token");
    if (route.request().method() === "DELETE") {
      chats = [];
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: { id: saved, title: turn.question, turns: [turn] } });
  });
  await page.route("**/ask", (route) => {
    asked.push(route.request().postDataJSON());
    return route.fulfill({
      headers: { "X-Chat-Saved": chatSaved },
      json: { answer: "Neue Antwort", citations: [] },
    });
  });
  await page.route("**/documents/**", (route) => route.fulfill({ status: 404 }));
  await page.goto("/search?lang=de");
  return asked;
}

async function ask(page: Page, question: string) {
  await page.locator("#question").fill(question);
  await page.locator("#question").press("Enter");
}

test("a saved chat opens with its sources and continues under the same ID", async ({ page }) => {
  const asked = await openSearch(page);
  await page.getByRole("button", { name: "Alte Frage?", exact: true }).click();
  await page.getByRole("button", { name: "Quelle 1, AT 9" }).click();
  await expect(page.locator("#wording mark")).toHaveText(citation.quote);
  await page.keyboard.press("Escape");

  await ask(page, "Und jetzt?");
  await expect(page.locator(".turn")).toHaveCount(2);
  await expect(page.locator(".answer").last()).toHaveText("Neue Antwort");
  expect(asked).toEqual([{ question: "Und jetzt?", chat_id: saved }]);
  await expect(page.locator(".open-chat")).toHaveText(["Alte Frage?"]);
});

test("a new chat appears first and keeps one ID until the next new chat", async ({ page }) => {
  const asked = await openSearch(page);
  await ask(page, "Erste?");
  await expect(page.locator(".open-chat")).toHaveText(["Erste?", "Alte Frage?"]);
  await ask(page, "Zweite?");
  await expect(page.locator(".turn")).toHaveCount(2);
  await expect(page.locator(".open-chat")).toHaveText(["Erste?", "Alte Frage?"]);
  await page.locator("#sidebar").getByRole("button", { name: "Neuer Chat" }).click();
  await ask(page, "Dritte?");
  await expect(page.locator(".open-chat")).toHaveText(["Dritte?", "Erste?", "Alte Frage?"]);

  expect(asked[1].chat_id).toBe(asked[0].chat_id);
  expect(asked[2].chat_id).not.toBe(asked[0].chat_id);
});

test("deleting asks first and clears the open chat", async ({ page }) => {
  await openSearch(page);
  await page.getByRole("button", { name: "Alte Frage?", exact: true }).click();
  await expect(page.locator(".turn")).toHaveCount(1);
  const remove = page.getByRole("button", { name: "Chat löschen: Alte Frage?" });

  const dialog = page.getByRole("dialog", { name: "Chat löschen?" });

  await remove.click();
  await expect(dialog).toContainText("Alte Frage?");
  await dialog.getByRole("button", { name: "Abbrechen" }).click();
  await expect(dialog).toBeHidden();
  await remove.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await remove.click();
  await page.mouse.click(5, 5);
  await expect(dialog).toBeHidden();
  await expect(page.locator(".open-chat")).toHaveCount(1);
  await expect(page.locator(".turn")).toHaveCount(1);

  await remove.click();
  await dialog.getByRole("button", { name: "Löschen" }).click();
  await expect(page.getByText("Noch keine Chats")).toBeVisible();
  await expect(page.locator(".turn")).toHaveCount(0);
});

test("a slow deletion does not clear the chat started meanwhile", async ({ page }) => {
  await openSearch(page);
  await page.getByRole("button", { name: "Alte Frage?", exact: true }).click();
  await expect(page.locator(".turn")).toHaveCount(1);
  let finish = () => {};
  const waiting = new Promise<void>((resolve) => (finish = resolve));
  await page.route("**/chats/" + saved, async (route) => {
    await waiting;
    await route.fulfill({ status: 204 });
  });
  await page.getByRole("button", { name: "Chat löschen: Alte Frage?" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Löschen" }).click();
  await ask(page, "Neue Frage?");
  await expect(page.locator(".open-chat")).toHaveText(["Neue Frage?", "Alte Frage?"]);
  finish();
  await expect(page.locator(".open-chat")).toHaveText(["Neue Frage?"]);
  await expect(page.locator(".user-bubble")).toHaveText("Neue Frage?");
});

test("an answer that could not be saved stays visible with a notice", async ({ page }) => {
  await openSearch(page, "false");
  await ask(page, "Erste?");
  await expect(page.locator(".answer")).toHaveText("Neue Antwort");
  await expect(page.locator("#entry [role=alert]")).toContainText("nicht gespeichert");
  await expect(page.locator(".open-chat")).toHaveText(["Alte Frage?"]);
});

test("an expired session leaves nothing behind for the next user", async ({ page }) => {
  await openSearch(page);
  await page.getByRole("button", { name: "Alte Frage?", exact: true }).click();
  await expect(page.locator(".turn")).toHaveCount(1);
  await page.route("**/ask", (route) => route.fulfill({ status: 401, json: { detail: "Not authenticated." } }));
  await ask(page, "Geheim?");
  await expect(page.getByText("Deine Sitzung ist abgelaufen")).toBeVisible();

  await page.route("**/auth/login", (route) => route.fulfill({ json: { access_token: "other-token" } }));
  await page.route("**/chats", (route) => route.fulfill({ json: [] }));
  await page.getByLabel("Benutzername").fill("ben");
  await page.getByLabel("Passwort", { exact: true }).fill("secret");
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByText("Noch keine Chats")).toBeVisible();
  await expect(page.locator(".turn")).toHaveCount(0);
  await expect(page.locator("#question")).toHaveValue("");
});

test("the history opens as an overlay on small screens", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await openSearch(page);
  await expect(page.locator("#sidebar")).toBeHidden();
  await page.getByRole("button", { name: "Verlauf öffnen" }).click();
  await page.getByRole("button", { name: "Alte Frage?", exact: true }).click();
  await expect(page.locator("#sidebar")).toBeHidden();
  await expect(page.locator(".user-bubble")).toHaveText("Alte Frage?");
});
