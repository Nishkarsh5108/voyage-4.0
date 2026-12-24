import { $, $$, api, APP, HOSTED, n0, morph } from "./base.js";
import { S, searchPage } from "./search.js";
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
    document.body.dataset.page = page === "scale" && APP.open ? "figures" : page;
    for (const t of $$("[data-tab]")) { const on = t.dataset.tab === (page === "hotel" ? "search" : page); t.classList.toggle("on", on); on ? t.setAttribute("aria-current", "page") : t.removeAttribute("aria-current"); if (on) $(".top").scrollLeft = t.offsetLeft - innerWidth / 3; }
    view.replaceChildren();
    scrollTo({ top: 0, behavior: "instant" });
    leave = PAGES[page](view, a && decodeURIComponent(a)) || null;
    if (!first) view.focus({ preventScroll: true });
    first = false;
  });
}
addEventListener("hashchange", go);
if (HOSTED) { $(".wordmark").href = "../"; import("./browser.js").then(m => m.starting(t => { $("#status").textContent = t; })); }      // the website's front page is one level up
const status = api("/api/status").then(s => {
  APP.open = !!s.open;
  $("#status").textContent = s.open ? `${n0(s.hotels)} real hotels, ${n0(s.names)} invented room names` : `${n0(s.hotels)} TBO codes (${n0(s.pinned)} with a map pin), ${n0(s.canonical)} hotels, ${n0(s.names)} room names`;
}).catch(() => { $("#status").textContent = ""; });
if (!HOSTED) await status;                                                        // the pages say which data they show; on the website that is known before Python is there
if (APP.open) { document.body.classList.add("open"); S.form.suppliers = 12; }
go();
