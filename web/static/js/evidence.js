// 05 · Proof. Every value is read from numbers.json (copied from reports/models/*.json); every number says what it was measured against.
import { $, esc, fmt, tag } from "./util.js";

export function initEvidence(N) {
  speedChart(N.world);
  const { quality: Q, second: X, rooms: R, judges: J, tbo: T, search: S } = N;
  const bar = (label, v, cls = "", txt) => `<div class="hb"><span>${esc(label)}</span><span class="t"><i class="${cls}" style="width:${(v * 100).toFixed(1)}%"></i></span><b class="num">${txt ?? fmt.pct0(v)}</b></div>`;
  const row = (label, v) => `<div class="hb"><span>${esc(label)}</span><span></span><b class="num">${v}</b></div>`;
  const of = x => `${x.right} of ${x.judged}`, range = x => `${fmt.pct0(x.low)} to ${fmt.pct0(x.high)}`;
  const typical = S.rows.at(-1);
  const cells = [
    { t: tag("keys"), h: "Hotels: true matches found", stat: `${fmt.pct1(X.both)}<small>when 95% of the joins must be right</small>`,
      body: bar("Canon", X.both, "", fmt.pct1(X.both)) + bar("checks only", X.checks, "alt", fmt.pct1(X.checks)) + bar("first model", X.first, "alt", fmt.pct1(X.first)) +
        Q.rows.slice(1).map(r => bar(r.name, r.recall, "alt", fmt.pct1(r.recall))).join(""),
      p: `${fmt.int(X.test_pairs)} pairs from parts of the world no model had seen. Truth: a phone number or website that ties two records together; Canon is never shown either. "Checks only" is the second look without our language model, which adds ${(100 * X.model_adds).toFixed(1)} points. The last three are the usual text methods with the same distance rule.` },
    { t: tag("keys"), h: "Rooms: telling one room from another", stat: `${fmt.dec2(R.rows[0].ap)}<small>average precision, 1 is perfect</small>`,
      body: R.rows.map((r, i) => bar(r.name, r.ap, i ? "alt" : "", fmt.dec2(r.ap))).join(""),
      p: `${fmt.int(R.test_pairs)} pairs from hotels the model never saw. Truth: shared rare photos and stated sizes, not the names. The last row is a well-known language model as anyone can download it.` },
    { t: tag("keys"), h: "Rooms: do photos and sizes object?", stat: `${R.contradicted} of ${R.checkable}<small>merges that can be checked are contradicted</small>`,
      body: bar("Canon's merges", R.contradicted_share, "", fmt.pct1(R.contradicted_share)) + bar("names that are alike", R.noise, "alt", fmt.pct1(R.noise)),
      p: `Merges of different wording in hotels kept aside for the test. Even names that say the same words state two sizes ${fmt.pct1(R.noise)} of the time, because suppliers mistype, so this is as low as the check can see.` },
    { t: tag("judge"), h: "Hotels: an independent check", stat: `${of(J.hotels_after)}<small>joins confirmed · ${of(J.hotels_before)} before the last fixes</small>`,
      body: bar("now", J.hotels_after.right / J.hotels_after.judged, "", of(J.hotels_after)) + bar("before", J.hotels_before.right / J.hotels_before.judged, "alt", of(J.hotels_before)),
      p: `${J.judges} AI models from three companies judged ${J.pairs} new decisions on TBO's catalogue, each alone, without seeing ours. The majority counts. They only check; Canon itself calls none of them.` },
    { t: tag("judge"), h: "Rooms: the same check", stat: `${fmt.pct0(J.rooms_after.share)}<small>of room joins confirmed, range ${range(J.rooms_after)}</small>`,
      body: bar("now", J.rooms_after.share, "", fmt.pct1(J.rooms_after.share)) + bar("before", J.rooms_before.share, "alt", fmt.pct1(J.rooms_before.share)),
      p: `No change beyond chance. The stricter rules avoid some wrong joins and give up some right ones: a room shown twice is the cheaper mistake. Any two judges agree with each other on ${fmt.pct0(J.agree_low)} to ${fmt.pct0(J.agree_high)} of the pairs.` },
    { t: tag("count"), h: "TBO's own test catalogue", stat: `${fmt.int(T.extra)}<small>codes that repeat a hotel already listed, in Dubai and Delhi</small>`,
      body: row("hotel codes", fmt.int(T.codes)) + row("hotels behind them", fmt.int(T.hotels)) + row("look-alikes kept apart by rule", fmt.int(T.held)),
      p: `A model trained only on open data, at its strictest setting. A few address and chain-label rules were then written from TBO's lists.` },
  ];
  $("#evGrid").innerHTML = cells.map(c => `<div class="ev-cell">${c.t}<h4>${c.h}</h4><div class="stat num">${c.stat}</div><div class="hbar">${c.body}</div><p>${c.p}</p></div>`).join("");
  $("#cannotList").innerHTML = [
    [tag("sim"), `TBO's test API returns one merged stream and does not name suppliers. Searches with ${S.rows[1].suppliers} to ${typical.suppliers} suppliers use real hotels and room names, but who sells what is invented.`],
    [tag("judge"), "AI judges are not hotel experts, and they read text only. One person from the team judged 117 room pairs as well; the report keeps the two apart."],
    [tag("keys"), "The automatic truth has errors of its own: suppliers mistype sizes, reuse photos and share phone numbers."],
    [tag("keys"), "The second look is in use for hotels only. For rooms the same idea did not pass the rule we had written down before the test."],
    [tag("count"), `In TBO's own list the second look joins nothing by itself. It finds ${X.tbo_possible} more pairs likely; they stay two hotels until better evidence arrives.`],
    [tag("real"), "TBO's catalogue was open to us for Dubai and Delhi. The worldwide test runs on open data."],
  ].map(([t, s]) => `<li>${t}<br>${esc(s)}</li>`).join("");
}

// seconds against records: real records filled, records of simulated suppliers hollow
function speedChart(W) {
  const svg = $("#speedChart"), small = svg.clientWidth < 520, w = small ? 400 : 720, h = small ? 280 : 340, l = small ? 46 : 64, r = small ? 62 : 96, t = 34, b = 46;
  const mx = W.most * 1.04, my = Math.ceil(W.most_seconds / 250) * 250;
  const x = v => l + v / mx * (w - l - r), y = v => h - b - v / my * (h - t - b);
  const short = v => (v / 1e6).toFixed(v < 1e6 || v % 1e6 ? 1 : 0) + " M";
  let s = `<g class="ax">`;
  for (let v = 0; v <= my; v += 250) s += `<line x1="${l}" y1="${y(v)}" x2="${w - r}" y2="${y(v)}"/><text x="${l - 10}" y="${y(v) + 4}" text-anchor="end">${fmt.int(v)}</text>`;
  for (let v = 0; v <= W.most; v += small ? 4e6 : 2e6) s += `<text x="${x(v)}" y="${h - b + 20}" text-anchor="middle">${v / 1e6} M</text>`;
  s += `<text x="${l - 10}" y="${t - 16}" text-anchor="end">seconds</text><text x="${w - r}" y="${h - 8}" text-anchor="end">hotel records matched from nothing</text></g>`;
  const pt = W.speed.map(p => [x(p.records), y(p.seconds)]);
  const cut = W.speed.findIndex(p => !p.real);
  const path = a => "M" + a.map(q => q.map(v => v.toFixed(1)).join(" ")).join("L");
  s += `<path d="${path(pt.slice(0, cut))}" class="ln"/><path d="${path(pt.slice(cut - 1))}" class="ln sim"/>`;
  W.speed.forEach((p, i) => {
    const main = p.records === W.records, last = i === W.speed.length - 1;
    s += `<circle cx="${pt[i][0]}" cy="${pt[i][1]}" r="${main ? 7 : 4.5}" class="${main ? "hot" : p.real ? "" : "hollow"}"><title>${fmt.int(p.records)} records: ${fmt.sec1(p.seconds)}</title></circle>`;
    if (main) s += `<text class="lb hot" text-anchor="end" x="${pt[i][0] - 6}" y="${pt[i][1] - 34}">${short(p.records)} real records</text><text class="lb hot" text-anchor="end" x="${pt[i][0] - 6}" y="${pt[i][1] - 17}">${fmt.sec0(p.seconds)}</text>`;
    if (last) s += `<text class="lb" x="${pt[i][0] + 12}" y="${pt[i][1] + 1}">${short(p.records)}</text><text class="lb" x="${pt[i][0] + 12}" y="${pt[i][1] + 17}">${fmt.sec0(p.seconds)}</text>`;
  });
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`); svg.innerHTML = s;
}
