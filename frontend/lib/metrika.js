import {BRAND} from "../components/brand";

let counterLoaded = false;
let tagInstalled = false;

export function startMetrika(id) {
  if (!/^\d{1,16}$/.test(id) || counterLoaded || window.location.pathname !== "/") return;
  const counter = Number(id);
  if (!Number.isSafeInteger(counter)) return;
  const cleaned = new URL(window.location.origin + "/");
  const params = new URLSearchParams(window.location.search);
  const clickId = params.get("yclid") || "";
  if (/^\d{1,40}$/.test(clickId)) cleaned.searchParams.set("yclid", clickId);
  window.history.replaceState(window.history.state, "", cleaned.pathname + cleaned.search + (window.location.hash === "#connection" ? "#connection" : ""));
  if (!tagInstalled) {
    window.ym = window.ym || function () {(window.ym.a = window.ym.a || []).push(arguments);};
    window.ym.l = Date.now();
    const tag = document.createElement("script");
    tag.async = true;
    tag.src = "https://mc.yandex.ru/metrika/tag.js";
    tag.referrerPolicy = "no-referrer";
    document.head.append(tag);
    tagInstalled = true;
  }
  window.ym(counter, "init", {defer: true, webvisor: false, clickmap: false, trackLinks: false, ecommerce: false, disableYtm: true});
  window.ym(counter, "hit", cleaned.href, {title: BRAND, referer: ""});
  counterLoaded = true;
}

export function metrikaGoal(id, name) {
  if (counterLoaded && ["connect_click", "lead_success"].includes(name)) window.ym(Number(id), "reachGoal", name);
}

export function stopMetrika(id) {
  if (counterLoaded && window.ym) window.ym(Number(id), "destruct");
  counterLoaded = false;
}
