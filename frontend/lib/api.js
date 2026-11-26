export async function api(path, method = "GET", data = undefined) {
  const headers = {};
  let body;
  if (method !== "GET") {
    const session = await fetch("/api/session", {cache: "no-store"});
    if (!session.ok) throw new Error("Сервис временно недоступен.");
    headers["X-CSRFToken"] = (await session.json()).csrf;
    if (data instanceof FormData) body = data;
    else {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(data ?? {});
    }
  }
  try {
    const response = await fetch("/api/" + path, {method, headers, body, cache: "no-store"});
    const payload = response.headers.get("content-type")?.includes("application/json") ? await response.json() : {};
    if (!response.ok) {
      const error = new Error(payload.error || "Сервис временно недоступен.");
      error.status = response.status;
      throw error;
    }
    return payload;
  } catch (error) {
    if (error instanceof TypeError) throw new Error("Нет связи с сервером.");
    throw error;
  }
}

export const format = (value, digits = 0, suffix = "") => value == null ? "—" :
  new Intl.NumberFormat("ru-RU", {maximumFractionDigits: digits}).format(value) + suffix;

export const dateLabel = (value, time = false) => {
  if (!value) return "—";
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow", day: "numeric", month: "short",
    ...(time ? {hour: "2-digit", minute: "2-digit"} : {}),
  }).format(new Date(value.length === 10 ? value + "T12:00:00+03:00" : value));
};

export function dateValue(value = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {timeZone: "Europe/Moscow", year: "numeric", month: "2-digit", day: "2-digit"}).format(value);
}

export function timeValue(value) {
  const date = new Date(value);
  const hhmm = new Intl.DateTimeFormat("en-GB", {hour: "2-digit", minute: "2-digit", timeZone: "Europe/Moscow"}).format(date);
  return dateValue(date) + "T" + hhmm;
}
