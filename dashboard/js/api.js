import {store} from "./store.js";
export async function api(path, {method = "GET", body} = {}) {
  const headers = {Authorization: `Bearer ${store.token}`};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const r = await fetch(path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body)});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
