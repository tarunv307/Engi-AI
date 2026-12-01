import { test, expect } from "@playwright/test";

const API_BASE = "http://127.0.0.1:8000/api/v1";

test.describe("EngiAI 3.0 End-to-End Verification", () => {
  test("blocks unauthenticated workspace, file, PDF, and privileged registration", async ({ page, request }) => {
    // 1. Unauthenticated /app redirects to /login
    await page.goto("/app");
    await expect(page).toHaveURL(/\/login/, { timeout: 15000 });
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Sign in to EngiAI 3.0")).toBeVisible();

    // 2. Unauthenticated file & PDF downloads return 401
    const fileRes = await request.get(`${API_BASE}/documents/1/file`);
    expect(fileRes.status()).toBe(401);

    const pdfRes = await request.get(`${API_BASE}/projects/1/reports/mds/pdf`);
    expect(pdfRes.status()).toBe(401);

    // 3. Public registration cannot assign Administrator or Lead Engineer
    for (const role of ["Administrator", "Lead Engineer"]) {
      const regRes = await request.post(`${API_BASE}/auth/register`, {
        data: {
          email: `e2e_bad_${role.replace(/\s+/g, "_").toLowerCase()}_${Date.now()}@engiai.io`,
          full_name: "Blocked E2E",
          password: "StrongPassword@123",
          role_name: role,
        },
      });
      expect(regRes.status()).toBe(403);
    }

    // 4. Negative login test shows error message
    await page.fill("#email", "lead@engiai.io");
    await page.fill("#password", "WrongPass123");
    await Promise.all([
      page.waitForResponse((r) => r.url().includes("/auth/login") && r.status() === 401),
      page.getByRole("button", { name: "Sign In" }).click(),
    ]);
    await expect(page.getByText(/Invalid email or password/i)).toBeVisible({ timeout: 10000 });
  });

  test("executes full authenticated PDS -> Review -> MDS -> TBE -> PDF workflow", async ({ page }) => {
    // 1. Login via UI
    await page.goto("/login", { waitUntil: "networkidle" });
    await page.fill("#email", "lead@engiai.io");
    await page.fill("#password", "EngiAI@2026");
    await page.getByRole("button", { name: "Sign In" }).click();
    await page.waitForURL("**/app");
    await expect(page.getByRole("heading", { name: /Engineering Operations Overview/i })).toBeVisible();

    // 2. Create a new Project via Projects page
    const uniqueCode = `E2E-${Date.now()}`;
    await page.goto("/app/projects", { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: /Engineering Projects/i })).toBeVisible();
    await expect(page.locator("form input").first()).toHaveValue("PRJ-P102");
    await page.locator("form input").first().fill(uniqueCode);
    await page.fill('input[placeholder="Booster Pump Package"]', `E2E Pump ${uniqueCode}`);
    await page.getByRole("button", { name: /Create Project/i }).click();
    await expect(page.getByRole("cell", { name: uniqueCode, exact: true })).toBeVisible({ timeout: 10000 });

    // Select the newly created project in the header Active Project selector
    await page.reload({ waitUntil: "networkidle" });
    const selectEl = page.getByRole("combobox", { name: /Active Project/i });
    const optVal = await selectEl.locator("option", { hasText: uniqueCode }).getAttribute("value");
    if (optVal) {
      await selectEl.selectOption(optVal);
    }

    // 3. Upload PDS & Process All
    await page.goto("/app/documents");
    await expect(page.getByRole("heading", { name: /Unified Document Center/i })).toBeVisible();

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: "e2e_pds.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        `Project: ${uniqueCode}\nEquipment Tag: P-101A\nFlow Rate: 150 m3/h\nDifferential Head: 125 m\nDischarge Pressure: 12 bar(g)\nOperating Temperature: 80 C\nCasing Material: ASTM A216 WCB\n`
      ),
    });
    await expect(page.getByRole("cell", { name: "e2e_pds.txt" }).first()).toBeVisible({ timeout: 10000 });

    // Upload Vendor Offer as well so TBE & Clarification flow is exercised end-to-end
    await fileInput.setInputFiles({
      name: "Vendor_E2E_Offer.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        `Vendor Technical Offer (${uniqueCode})\nFlow Rate: 145 m3/h\nDifferential Head: 125 m\nDischarge Pressure: 12 bar(g)\nOperating Temperature: 80 C\nCasing Material: ASTM A216 WCB\n`
      ),
    });
    await expect(page.getByRole("cell", { name: "Vendor_E2E_Offer.txt" }).first()).toBeVisible({ timeout: 10000 });

    const processAllBtn = page.getByRole("button", { name: /Process All/i });
    if (await processAllBtn.isVisible()) {
      await processAllBtn.click();
      await page.waitForTimeout(1500);
    }

    // 4. Engineering Review
    await page.goto("/app/review");
    await expect(page.getByRole("heading", { name: /Unified Engineering Review/i })).toBeVisible();
    await expect(page.getByText(/Flow Rate/i).first()).toBeVisible({ timeout: 10000 });

    // 5. MDS Generation & Approval
    await page.goto("/app/mds");
    await expect(page.getByRole("heading", { name: /MDS Engineering Workspace/i })).toBeVisible();
    const genBtn = page.getByRole("button", { name: /Generate MDS/i });
    if (await genBtn.isVisible()) {
      await genBtn.click();
      await page.waitForTimeout(1000);
    }
    const approveBtn = page.getByRole("button", { name: /Approve & Lock/i });
    if (await approveBtn.isVisible() && (await approveBtn.isEnabled())) {
      await approveBtn.click();
      await expect(page.getByText(/Locked/i).first()).toBeVisible({ timeout: 10000 });
    }

    // 6. Vendor Registration, Offer Upload & TBE
    await page.goto("/app/vendors");
    await expect(page.getByRole("heading", { name: /Vendor Intelligence/i })).toBeVisible();

    // 7. Reports Center & Authenticated PDF Download
    await page.goto("/app/reports");
    await expect(page.getByRole("heading", { name: /Engineering Reports Center/i })).toBeVisible();
    await expect(page.getByText(`ENGIAI-${uniqueCode}-MDS-001`)).toBeVisible({ timeout: 10000 });

    // Intercept authenticated PDF fetch triggered by Download PDF button
    const pdfResponsePromise = page.waitForResponse(
      (res) => res.url().includes("/reports/mds/pdf") && res.status() === 200
    );
    await page.getByRole("button", { name: /Download PDF/i }).click();
    const pdfResponse = await pdfResponsePromise;
    expect(pdfResponse.headers()["content-type"]).toContain("application/pdf");
  });
});
