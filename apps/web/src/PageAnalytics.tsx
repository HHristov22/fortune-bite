import { Analytics, type BeforeSendEvent } from "@vercel/analytics/react";
import { useLocation } from "react-router-dom";

const site = "https://fortune-bite.vercel.app";
const pages = new Set([
  "/",
  "/login",
  "/register",
  "/groups",
  "/groups/new",
  "/groups/join",
  "/invitations",
  "/profile",
  "/history",
]);
const uuid = "[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}";
const group = new RegExp("^/groups/" + uuid + "(/manage|/events/new)?$");
const occasion = new RegExp("^/events/" + uuid + "(/manage)?$");

export function pageName(path: string) {
  if (pages.has(path)) return path;
  const g = group.exec(path);
  if (g) return "/groups/:groupId" + (g[1] ?? "");
  const e = occasion.exec(path);
  return e ? "/events/:eventId" + (e[1] ?? "") : null;
}

export function onlyPageViews(event: BeforeSendEvent) {
  if (event.type !== "pageview") return null;
  try {
    const url = new URL(event.url);
    const page = pageName(url.pathname);
    if (!page || url.origin !== site) return null;
    return { type: event.type, url: url.origin + page };
  } catch {
    return null;
  }
}

// The SDK adds the referring page separately from beforeSend's URL.
export function safeReferrer(value: string) {
  if (!value) return true;
  try {
    const source = new URL(value);
    return source.origin === site || value === source.origin + "/";
  } catch {
    return false;
  }
}

export function PageAnalytics() {
  const { pathname } = useLocation();
  const route = pageName(pathname);
  if (
    !import.meta.env.PROD ||
    location.origin !== site ||
    !safeReferrer(document.referrer)
  )
    return null;
  return (
    <Analytics
      route={route}
      path={route ? pathname : null}
      beforeSend={onlyPageViews}
    />
  );
}
