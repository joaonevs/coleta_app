import chromium from "@sparticuz/chromium";
import puppeteer from "puppeteer-core";
export const BASE = process.env.BASE || "http://localhost:8801";
export async function launch(w = 1360, h = 900) {
  const browser = await puppeteer.launch({ args: [...chromium.args, "--no-sandbox"], executablePath: await chromium.executablePath(), headless: "shell" });
  const page = await browser.newPage();
  await page.setViewport({ width: w, height: h });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
  return { browser, page, errors };
}
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export async function clickText(page, selector, text) {
  const ok = await page.evaluate((sel, t) => {
    const el = [...document.querySelectorAll(sel)].find((e) => e.textContent.trim().includes(t));
    if (!el) return false; el.click(); return true;
  }, selector, text);
  if (!ok) throw new Error(`não achei ${selector} com texto "${text}"`);
}
