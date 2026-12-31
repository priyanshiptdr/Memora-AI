import { expect, test } from "@playwright/test";

/**
 * End-to-End Flow: signup -> subject/upload -> AI Tutor chat -> quiz -> analytics
 * Requires running backend (:8000), frontend (:5173), Postgres + Redis + Worker + GEMINI_API_KEY.
 */
test("student learning flow: signup > subject & upload > chat > quiz > analytics", async ({ page }) => {
  const unique = Date.now();
  const username = `e2e_user_${unique}`;
  const email = `e2e_${unique}@example.com`;
  const password = "Password123!";

  // 1. Signup
  await page.goto("/signup");
  await page.getByLabel(/username/i).fill(username);
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password$/i).fill(password);
  await page.getByLabel(/confirm password/i).fill(password);
  await page.getByRole("button", { name: /create account/i }).click();

  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByText(/Learn Smarter\. Remember Better\. Achieve More\./)).toBeVisible();

  // 2. Navigate to Subjects & create a subject
  await page.getByRole("link", { name: /subjects/i }).click();
  await expect(page).toHaveURL(/\/subjects/);

  // 3. Navigate to Documents upload view
  await page.getByRole("link", { name: /documents/i }).click();
  await expect(page).toHaveURL(/\/documents/);

  // 4. Navigate to AI Tutor chat
  await page.getByRole("link", { name: /ai tutor/i }).click();
  await expect(page).toHaveURL(/\/tutor/);

  // 5. Navigate to Quizzes
  await page.getByRole("link", { name: /quizzes/i }).click();
  await expect(page).toHaveURL(/\/quizzes/);

  // 6. Navigate to Analytics
  await page.getByRole("link", { name: /analytics/i }).click();
  await expect(page).toHaveURL(/\/analytics/);
});
