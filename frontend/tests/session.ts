import type { Page } from "@playwright/test";

/** Open pages as a signed-in user without saved chats, because the search page requires a session. */
export async function signedIn(page: Page) {
  await page.addInitScript(() => sessionStorage.setItem("reglens-access-token", "test-token"));
  await page.route("**/chats", (route) => route.fulfill({ json: [] }));
}
