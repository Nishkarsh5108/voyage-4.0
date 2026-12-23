import { $, $$, api, n0, morph } from "./base.js";
import { searchPage } from "./search.js";
import { hotelPage } from "./hotel.js";
import { casesPage } from "./cases.js";
import { tryPage } from "./try.js";
import { scalePage } from "./scale.js";
import { closeWhy } from "./why.js";

const PAGES = { search: searchPage, check: casesPage, try: tryPage, scale: scalePage, hotel: hotelPage }, view = $("#view");
let leave = null, first = true;

function go() {
  const [, p = "search", a] = location.hash.split("/"), page = PAGES[p] ? p : "search";
  closeWhy();
  morph(() => {
    leave?.();
    document.body.dataset.page = page;
    for (const t of $$("[data-tab]")) { const on = t.dataset.tab === (page === "hotel" ? "search" : page); t.classList.toggle("on", on); on ? t.setAttribute("aria-current", "page") : t.removeAttribute("aria-current"); }
    view.replaceChildren();
    scrollTo({ top: 0, behavior: "instant" });
    leave = PAGES[page](view, a && decodeURIComponent(a)) || null;
    if (!first) view.focus({ preventScroll: true });
    first = false;
  });
}
addEventListener("hashchange", go);
api("/api/status").then(s => { $("#status").textContent = `${n0(s.hotels)} TBO codes (${n0(s.pinned)} with a map pin), ${n0(s.canonical)} hotels, ${n0(s.names)} room names`; }).catch(() => {});
go();
