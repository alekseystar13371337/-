import {chromium} from "playwright";
import fs from "node:fs";
import path from "node:path";

const BASE = "http://127.0.0.1:3000";
const SHOTS = path.resolve("../../shots");
const OUT = path.resolve("../../results/ui.json");
fs.mkdirSync(SHOTS, {recursive: true});
const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAIAAADYYG7QAAAAFElEQVR4nO3BAQ0AAADCoPdPbQ43oAAAAAAAAHwGQAAB4J3l0AAAAABJRU5ErkJggg==", "base64");
if (!fs.existsSync(path.resolve("../../results/ui-upload.png"))) fs.writeFileSync(path.resolve("../../results/ui-upload.png"), png);
const RESULT = {runs: [], defects: []};
const stamp = Date.now().toString().slice(-6);

function defect(engine, viewport, action, actual) {
  RESULT.defects.push({engine, viewport, action, actual});
  console.log(`DEFECT ${engine}/${viewport}: ${action} -> ${actual}`);
}

async function shot(page, engine, viewport, name) {
  await page.screenshot({path: path.join(SHOTS, `ui-${engine}-${viewport}-${name}.png`), fullPage: false});
}

async function overflow(page) {
  return page.evaluate(() => ({scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth}));
}

async function run(engine, viewport) {
  const browser = await chromium.launch({channel: "chrome"});
  const context = await browser.newContext({viewport});
  const page = await context.newPage();
  const log = {engine, viewport: viewport.width + "x" + viewport.height, steps: []};
  const step = (name, ok, note = "") => { log.steps.push({name, ok, note}); console.log(`${ok ? "OK" : "FAIL"} ${engine} ${log.viewport} ${name} ${note}`); };

  await page.goto(BASE + "/", {waitUntil: "load"});
  await page.waitForTimeout(600);
  const size = await overflow(page);
  step("главная открыта", (await page.title()).length > 0, await page.title());
  if (size.scroll > size.client + 1) defect(engine, log.viewport, "главная: горизонтальная прокрутка", `${size.scroll} > ${size.client}`);
  await shot(page, engine, log.viewport, "home");
  const menu = page.getByRole("button", {name: /меню/i}).first();
  if (await menu.count()) {
    await menu.click();
    await page.waitForTimeout(300);
    const dialog = await page.locator("dialog[open]").count();
    step("меню открывается", dialog > 0, "dialog=" + dialog);
    await page.keyboard.press("Escape");
  } else step("меню на главной", true, "кнопка меню не требуется");

  await page.goto(BASE + "/register", {waitUntil: "load"});
  await page.waitForTimeout(800);
  const closed = await page.getByText("Самостоятельная регистрация закрыта").count();
  if (closed) {
    log.steps.push({name: "регистрация", ok: false, note: "форма закрыта настройкой"});
    defect(engine, log.viewport, "регистрация нового пользователя", "форма закрыта, доступен только вход");
  } else {
    await page.getByRole("radio", {name: /Импульс/}).first().check();
    await page.getByRole("button", {name: "Продолжить"}).click();
    await page.locator('input[name="name"]').fill("Тестовый Родитель");
    await page.locator('input[name="username"]').fill("ui_parent_" + stamp + "_" + viewport.width);
    await page.locator('input[name="password"]').fill("UiAcceptance2026!Pass");
    await page.locator('input[name="confirmation"]').fill("UiAcceptance2026!Pass");
    await page.locator('input[name="consent"]').check();
    await shot(page, engine, log.viewport, "register");
    await page.getByRole("button", {name: "Зарегистрироваться"}).click();
    await page.waitForTimeout(2500);
    step("регистрация", page.url().includes("/cabinet"), page.url());
  }
  await context.close();

  const client = await browser.newContext({viewport});
  const parent = await client.newPage();
  await parent.goto(BASE + "/login", {waitUntil: "load"});
  await parent.locator('input[name="username"]').fill("parent_a");
  await parent.locator('input[name="password"]').fill("Acceptance2026!Pass");
  await parent.getByRole("button", {name: "Войти"}).click();
  await parent.waitForURL(/cabinet/, {timeout: 20000});
  await parent.waitForTimeout(1500);
  await shot(parent, engine, log.viewport, "bookings");
  const select = parent.locator('select').first();
  if (await select.count()) {
    const values = await select.locator("option").evaluateAll(options => options.map(option => option.value));
    if (values.length > 1) {
      await select.selectOption(values[1]);
      await parent.waitForTimeout(1200);
      step("переключение ребёнка", true, "вариантов " + values.length);
    }
  }
  const book = parent.getByRole("button", {name: "Записаться"}).first();
  if (await book.count()) {
    await book.click();
    await parent.waitForTimeout(1500);
    const notice = await parent.locator(".notice").allTextContents();
    step("запись на тренировку", notice.some(text => /записан/i.test(text)), notice.join(" | ").slice(0, 80));
    const cancel = parent.getByRole("button", {name: "Отменить запись"}).first();
    if (await cancel.count()) {
      await cancel.click();
      await parent.waitForTimeout(1500);
      step("отмена записи", true, "");
    }
  } else step("запись на тренировку", false, "нет доступных кнопок");
  const small = await overflow(parent);
  if (small.scroll > small.client + 1) defect(engine, log.viewport, "кабинет клиента: горизонтальная прокрутка", `${small.scroll} > ${small.client}`);
  await client.close();

  const admin = await browser.newContext({viewport});
  const room = await admin.newPage();
  await room.goto(BASE + "/login", {waitUntil: "load"});
  await room.locator('input[name="username"]').fill("admin_a");
  await room.locator('input[name="password"]').fill("Acceptance2026!Pass");
  await room.getByRole("button", {name: "Войти"}).click();
  await room.waitForURL(/cabinet/, {timeout: 20000});
  await room.waitForTimeout(1200);
  await shot(room, engine, log.viewport, "cabinet");
  const athletesLink = room.getByRole("link", {name: "Спортсмены"}).first();
  if (!(await athletesLink.isVisible().catch(() => false))) { await room.getByRole("button", {name: "Открыть меню"}).click(); await room.waitForTimeout(400); }
  await athletesLink.click();
  await room.waitForURL(/athletes/, {timeout: 20000}).catch(() => {});
  await room.waitForTimeout(1500);
  const rows = await room.locator("table tbody tr").count();
  step("таблица спортсменов", rows > 0, "строк " + rows);
  await shot(room, engine, log.viewport, "athletes");

  await room.goto(BASE + "/cabinet/documents", {waitUntil: "load"});
  await room.waitForTimeout(1500);
  const upload = room.getByRole("button", {name: /Загрузить документ/}).first();
  if (await upload.count()) {
    await upload.click();
    await room.waitForTimeout(400);
    await room.locator('input[type="file"]').setInputFiles(path.resolve("../../results/ui-upload.png"));
    await room.locator('input[name="title"]').fill("UI-проверка " + stamp);
    await room.locator('select[name="athlete"]').selectOption({index: 1});
    await room.locator('dialog[open] button[type="submit"], dialog[open] .button.primary').first().click();
    await room.waitForTimeout(1800);
    const messages = await room.locator(".notice").allTextContents();
    step("загрузка документа", messages.some(text => /сохранён/.test(text)), messages.join(" | ").slice(0, 90));
    await shot(room, engine, log.viewport, "documents");
  } else step("загрузка документа", false, "кнопка недоступна");
  await admin.close();
  await browser.close();
  RESULT.runs.push(log);
}

(async () => {
  const viewports = {desktop: {width: 1440, height: 900}, tablet: {width: 820, height: 1180}, phone: {width: 390, height: 844}};
  const only = process.env.ONLY;
  for (const [name, viewport] of Object.entries(viewports)) {
    if (only && name !== only) continue;
    try { await run("chrome", viewport); } catch (error) { console.log("FAIL", name, error.message.split("\n")[0]); RESULT.defects.push({engine: "chrome", viewport: name, action: "сценарий", actual: error.message.split("\n")[0]}); }
  }
  fs.writeFileSync(OUT, JSON.stringify(RESULT, null, 2), "utf8");
  console.log("saved", OUT, "defects", RESULT.defects.length);
})().catch(error => { console.error(error); process.exit(1); });