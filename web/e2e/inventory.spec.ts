import { expect, test } from "@playwright/test";

const H = { "X-Lastseen": "1", "Content-Type": "application/json" };

test.describe("Home Inventory & AI Agent E2E", () => {
  test("Containers, Stock, Reminders, Storage compaction, and Assistant MCP preview/apply", async ({ page, request }) => {
    // 1. Seed a clean room, container, and low-stock consumable via API
    const roomRes = await request.post("/api/locations", { headers: H, data: { name: "Garage", kind: "room" } });
    expect(roomRes.status()).toBe(201);
    const room = await roomRes.json();

    const shelfRes = await request.post("/api/locations", {
      headers: H,
      data: { name: "Rack A", kind: "zone", parent: room.id },
    });
    expect(shelfRes.status()).toBe(201);
    const shelf = await shelfRes.json();

    const boxRes = await request.post("/api/items", {
      headers: H,
      data: { name: "Red Toolbox", location: shelf.id, is_container: true },
    });
    expect(boxRes.status()).toBe(201);
    const box = await boxRes.json();

    const batteriesRes = await request.post("/api/items", {
      headers: H,
      data: {
        name: "AA Batteries",
        location: shelf.id,
        inventory: { quantity: 1, min_quantity: 4, unit: "pcs" },
      },
    });
    expect(batteriesRes.status()).toBe(201);
    const batteries = await batteriesRes.json();

    // Pack AA Batteries into Red Toolbox
    const packRes = await request.post(`/api/containers/${box.id}/items`, {
      headers: H,
      data: { action: "put", items: [batteries.id] },
    });
    expect(packRes.ok()).toBeTruthy();

    // 2. Verify Containers & Stock in the live UI
    await page.goto("/#/items");
    await expect(page.getByRole("link", { name: "Red Toolbox" })).toBeVisible();
    await expect(page.getByRole("link", { name: "AA Batteries" })).toBeVisible();
    await expect(page.getByText("in Red Toolbox")).toBeVisible();

    // Open Red Toolbox item page and confirm it lists AA Batteries inside
    await page.getByRole("link", { name: "Red Toolbox" }).click();
    await expect(page.getByRole("heading", { name: "Red Toolbox" })).toBeVisible();
    await expect(page.getByRole("link", { name: "AA Batteries" })).toBeVisible();

    // 3. Verify Reminders on Organise page, restock +1, and Snooze 7d button
    await page.goto("/#/organise");
    await expect(page.getByRole("heading", { name: "Organise" })).toBeVisible();
    await expect(page.getByText(/AA Batteries is running low/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /\+1 Restock/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /Snooze AA Batteries reminder for 7 days/i })).toBeVisible();

    // 4. Verify Settings page sections, new controls & Storage compaction
    await page.goto("/#/settings");
    await expect(page.getByRole("heading", { name: /Settings, Data & Backup/i })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Storage & Cache/i })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Private Backup Sync/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /Download encrypted bundle/i })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Proactive Reminders/i })).toBeVisible();
    await expect(page.getByRole("group", { name: /Included reminder kinds/i })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Calendar & Timeline Integrations/i })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Remote Access & Household Actor/i })).toBeVisible();
    await page.getByRole("button", { name: /Compact git logs/i }).click();
    await expect(page.getByText(/Commit-graph index: enabled/i)).toBeVisible({ timeout: 15_000 });

    // 5. Verify Assistant page still exposes MCP config
    await page.goto("/#/assistant");
    await expect(page.getByRole("heading", { name: "Personal AI Agents", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Connect Personal AI Agents/i })).toBeVisible();

    // 6. Verify Agent MCP two-step preview -> apply flow via /api/agent/call
    const previewRes = await request.post("/api/agent/call", {
      headers: H,
      data: {
        tool: "preview_inventory_action",
        arguments: { action: "set_stock", item: batteries.id, quantity: 10 },
      },
    });
    expect(previewRes.ok()).toBeTruthy();
    const preview = await previewRes.json();
    expect(preview.token).toBeTruthy();

    const applyRes = await request.post("/api/agent/call", {
      headers: H,
      data: {
        tool: "apply_inventory_action",
        arguments: { token: preview.token, client_name: "playwright-e2e" },
      },
    });
    expect(applyRes.ok()).toBeTruthy();
    const applied = await applyRes.json();
    expect(applied.commit).toBeTruthy();

    // Reload Organise: AA Batteries is now at 10 (above min 4), so low-stock reminder is gone!
    await page.goto("/#/organise");
    await expect(page.getByText(/AA Batteries is running low/i)).toHaveCount(0);

    // 7. Verify History source filter finds the agent-attributed commit
    await page.goto("/#/history?via=agent");
    await expect(page.getByRole("heading", { name: "History" })).toBeVisible();
    await expect(page.getByText(/from AI agent/i)).toBeVisible();
  });
});
