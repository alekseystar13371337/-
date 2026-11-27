import {chromium, firefox, webkit} from "playwright";
import fs from "node:fs";
import path from "node:path";

const BASE = "http://127.0.0.1:3000";
const OUT = path.resolve("../../results/pages.json");
const SHOTS = path.resolve("../../shots");
fs.mkdirSync(SHOTS, {recursive: true});
const VIEWPORTS = {
  desktop: {width: 1440, height: 900},
  tablet: {width: 820, height: 1180},
  phone: {width: 390, height: 844},
};
const ENGINES = {chromium, firefox, webkit};
const LAUNCH = {
  chromium: () => chromium.launch(),
  chrome: () => chromium.launch({channel: "chrome"}),
  firefox: () => firefox.launch(),
  webkit: () => webkit.launch(),
};
const USER = {username: "admin_a", password: "Acceptance2026!Pass"};

async function apiLogin(context) {
  const session = await context.request.get(BASE + "/api/session");
  const data = await session.json();
  const response = await context.request.post(BASE + "/api/login", {
    data: USER, headers: {"X-CSRFToken": data.csrf},
  });
  if (!response.ok()) throw new Error("login " + response.status());
}

async function metrics(page) {
  return page.evaluate(() => {
    const nav = performance.getEntriesByType("navigation")[0] || {};
    const resources = performance.getEntriesByType("resource");
    return {
      lcp: Math.round(window.__lcp || 0),
      dcl: Math.round(nav.domContentLoadedEventEnd || 0),
      load: Math.round(nav.loadEventEnd || 0),
      ttfb: Math.round(nav.responseStart || 0),
      transfer: Math.round((nav.transferSize || 0) + resources.reduce((s, r) => s + (r.transferSize || 0), 0)),
      requests: resources.length + 1,
    };
  });
}

async function measure(page) {
  return page.evaluate(() => {
    return new Promise(resolve => {
      requestAnimationFrame(() => requestAnimationFrame(() => {
        const nav = performance.getEntriesByType("navigation")[0] || {};
        const resources = performance.getEntriesByType("resource");
        resolve({
          lcp: Math.round(window.__lcp || 0),
          fcp: Math.round((performance.getEntriesByType("paint").find(e => e.name === "first-contentful-paint")?.startTime) || 0),
          dcl: Math.round(nav.domContentLoadedEventEnd || 0),
          load: Math.round(nav.loadEventEnd || 0),
          ttfb: Math.round(nav.responseStart || 0),
          transfer: Math.round((nav.transferSize || 0) + resources.reduce((s, r) => s + (r.transferSize || 0), 0)),
          requests: resources.length + 1,
        });
      }));
    });
  });
}

async function collect(browser, viewportName, engineName) {
  const viewport = VIEWPORTS[viewportName];
  const rows = [];
  const context = await browser.newContext({viewport});
  await context.addInitScript(() => {
    window.__lcp = 0;
    new PerformanceObserver(list => {
      for (const entry of list.getEntries()) window.__lcp = entry.startTime;
    }).observe({type: "largest-contentful-paint", buffered: true});
  });
  const page = await context.newPage();
  await page.goto(BASE + "/", {waitUntil: "load"});
  await page.waitForTimeout(1000);
  rows.push({page: "home", state: "cold", ...(await measure(page))});
  await page.screenshot({path: path.join(SHOTS, `home-${engineName}-${viewportName}.png`), fullPage: false});
  for (let index = 0; index < 4; index += 1) {
    await page.reload({waitUntil: "load"});
    await page.waitForTimeout(200);
    rows.push({page: "home", state: "warm", ...(await measure(page))});
  }
  await context.close();

  const cabinet = await browser.newContext({viewport});
  await cabinet.addInitScript(() => {
    window.__lcp = 0;
    new PerformanceObserver(list => {
      for (const entry of list.getEntries()) window.__lcp = entry.startTime;
    }).observe({type: "largest-contentful-paint", buffered: true});
  });
  await apiLogin(cabinet);
  const room = await cabinet.newPage();
  await room.goto(BASE + "/cabinet", {waitUntil: "load"});
  await room.waitForSelector('header.page-head h1', {state: "visible", timeout: 30000});
  await room.waitForSelector("article.metric", {state: "visible", timeout: 30000});
  const readyMs = await room.evaluate(() => Math.round(performance.now()));
  await room.waitForTimeout(500);
  rows.push({page: "cabinet", state: "cold", ready: readyMs, ...(await measure(room))});
  await room.screenshot({path: path.join(SHOTS, `cabinet-${engineName}-${viewportName}.png`), fullPage: false});
  for (let index = 0; index < 4; index += 1) {
    await room.reload({waitUntil: "load"});
    await room.waitForSelector('header.page-head h1', {state: "visible", timeout: 30000});
    await room.waitForSelector("article.metric", {state: "visible", timeout: 30000});
    const ready = await room.evaluate(() => Math.round(performance.now()));
    await room.waitForTimeout(200);
    rows.push({page: "cabinet", state: "warm", ready, ...(await measure(room))});
  }
  await cabinet.close();
  return rows;
}

(async () => {
  const output = [];
  const requested = (process.argv[2] || "chromium").split(",");
  for (const engineName of requested) {
    let browser;
    try {
      if (!LAUNCH[engineName]) throw new Error("unknown engine");
      browser = await LAUNCH[engineName]();
    } catch (error) {
      console.log(`SKIP ${engineName}: ${error.message.split("\n")[0]}`);
      output.push({engine: engineName, skipped: error.message.split("\n")[0]});
      continue;
    }
    for (const viewportName of Object.keys(VIEWPORTS)) {
      try {
        const rows = await collect(browser, viewportName, engineName);
        output.push({engine: engineName, viewport: viewportName, rows});
        const cold = rows.find(r => r.state === "cold");
        const metric = (row) => row.lcp || row.fcp;
        const warm = rows.filter(r => r.state === "warm").map(metric).sort((a, b) => a - b);
        const warmReady = rows.filter(r => r.state === "warm" && r.page === "cabinet").map(r => r.ready);
        console.log(`${engineName} ${viewportName}: LCP cold ${cold.lcp} ms, FCP ${cold.fcp} ms, warm median ${warm[2]} ms, DCL ${cold.dcl} ms, load ${cold.load} ms, cabinet ready cold ${cold.ready} ms`);
      } catch (error) {
        console.log(`FAIL ${engineName} ${viewportName}: ${error.message.split("\n")[0]}`);
        output.push({engine: engineName, viewport: viewportName, error: error.message.split("\n")[0]});
      }
    }
    await browser.close();
  }
  fs.writeFileSync(OUT, JSON.stringify(output, null, 2), "utf8");
  console.log("saved", OUT);
})().catch(error => { console.error(error); process.exit(1); });