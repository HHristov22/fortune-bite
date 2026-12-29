import { api } from "../api";
import type { paths } from "./generated/types";

type Add = paths["/api/v1/events/{e}/fortunes"]["post"];
type Edit = paths["/api/v1/events/{e}/fortunes/{f}"]["patch"];
type Fill = paths["/api/v1/events/{e}/fill-builtin"]["post"];
type Draw = paths["/api/v1/events/{e}/draw"]["post"];
type Json<T> = T extends { content: { "application/json": infer Data } }
  ? Data
  : never;

// Legacy API clients may omit the intent. Every new submission from the web
// interface must include it, even when the expected decision is direct entry.
type Intent = { expected_approval: boolean };

export function addFortune(
  base: string,
  data: Json<Add["requestBody"]> & Intent,
) {
  return api<Json<Add["responses"][201]>>(base + "/fortunes", "POST", data);
}

export function editFortune(
  base: string,
  id: string,
  data: Json<Edit["requestBody"]>,
) {
  return api<Json<Edit["responses"][200]>>(
    base + "/fortunes/" + id,
    "PATCH",
    data,
  );
}

export function fillFromCatalog(
  base: string,
  data: Json<Fill["requestBody"]> & Intent,
) {
  return api<Json<Fill["responses"][200]>>(
    base + "/fill-builtin",
    "POST",
    data,
  );
}

export function drawFortune(base: string, data: Json<Draw["requestBody"]>) {
  return api<Json<Draw["responses"][200 | 201]>>(base + "/draw", "POST", data);
}
