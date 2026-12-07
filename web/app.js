"use strict";

const BLUES = ["#eef4f9", "#c3d8ea", "#89b4d6", "#4a87ba", "#1f5f8b"];
const ORANGES = ["#fdf1e4", "#f8cfa1", "#f0a15e", "#d96b2b", "#a33f12"];
const GREY = "#c9cdd1";

// Fixed class breaks (lower bounds of classes 2..5), chosen around the zone distribution.
const METRICS = {
  b13: {
    label: "Children within 1.3 km walk",
    note: "Under 1.3 km the odds of walking or cycling to school are highest (Ikeda et al. 2018). Darker is better.",
    breaks: [0.4, 0.6, 0.8, 0.9], colors: BLUES,
  },
  b32: {
    label: "Children 2.3–3.2 km away",
    note: "Walking or cycling is rare beyond 2.3 km, yet these homes are under the 3.2 km distance in the Ministry's school transport rule. Darker means more children in this band.",
    breaks: [0.01, 0.05, 0.1, 0.2], colors: ORANGES,
  },
  other: {
    label: "Nearest school is another zone",
    note: "Children whose nearest state primary school by walking is one whose zone does not include them.",
    breaks: [0.1, 0.2, 0.3, 0.4], colors: ORANGES,
  },
  cross: {
    label: "Route crosses a busy road unprotected",
    note: "Children whose shortest walk crosses a busy road at least once where no marked crossing, signals or school patrol is mapped (OpenStreetMap, Auckland Transport). A busy road is an arterial, tertiary roads included, at 50 km/h or more, or any other public road at 70 km/h or more. Where zones overlap, each child counts in the zone of the nearer school.",
    breaks: [0.02, 0.1, 0.25, 0.5], colors: ORANGES,
  },
};

const pct = (v) => (v == null ? "–" : `${Math.round(v * 100)}%`);
const km = (m) => (m == null ? "–" : `${(m / 1000).toFixed(1)} km`);
const num = (n) => (n == null ? "–" : esc(Number(n).toLocaleString("en-NZ")));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function fillExpr(key) {
  const m = METRICS[key];
  const step = ["step", ["coalesce", ["get", key], 0], m.colors[0]];
  m.breaks.forEach((b, i) => step.push(b, m.colors[i + 1]));
  return ["case", ["!", ["get", "ranked"]], GREY, step];
}

function renderLegend(key) {
  const m = METRICS[key];
  const edges = [0, ...m.breaks];
  const items = m.colors.map((c, i) => {
    const lab = i === 0 ? `<${pct(edges[1])}`
      : i < m.breaks.length ? `${Math.round(edges[i] * 100)}–${pct(edges[i + 1])}` : `≥${pct(edges[i])}`;
    return `<span class="sw"><i style="background:${c}"></i>${lab}</span>`;
  });
  items.push(`<span class="grey"><i></i>Too few children (under 20)</span>`);
  document.getElementById("legend").innerHTML = items.join("");
  document.getElementById("metric-note").textContent = m.note;
}

function zoneHtml(p) {
  const rows = [
    ["Estimated children", num(p.kids)],
    ["Median walk to school", km(p.walk_m)],
    ["Within 1.3 km", pct(p.b13)],
    ["1.3–2.3 km", pct(p.b23)],
    ["2.3–3.2 km (squeeze band)", pct(p.b32)],
    ["Over 3.2 km", pct(p.bfar)],
    ["Nearest school is another zone", pct(p.other)],
    ["Crosses a busy road unprotected", pct(p.cross)],
  ];
  const caveat = p.ranked ? "" : `<p class="caveat">Too few children for reliable shares.</p>`;
  return `<div class="pop"><h3>${esc(p.name)}</h3><table>${rows
    .map(([a, b]) => `<tr><td>${a}</td><td>${b}</td></tr>`).join("")}</table>${caveat}</div>`;
}

// What the desk check from the air found (top 40 points only).
const AERIAL = {
  none: "no crossing provision on the busy road",
  refuge: "a pedestrian refuge or splitter island only",
  raised_table: "a raised table without zebra stripes",
  zebra: "a zebra crossing nearby, beyond the 20 m within which a mapped crossing counts",
  signals: "a signalised crossing nearby, beyond the distance within which one counts",
};

function crossingHtml(p) {
  const air = AERIAL[p.aerial] ? `
    <tr><td>Seen from the air (2024-25 imagery)</td><td>${AERIAL[p.aerial]}</td></tr>` : "";
  return `<div class="pop"><h3>${esc(p.road)}</h3><table>
    <tr><td>School zone(s)</td><td>${esc(p.schools)}</td></tr>
    <tr><td>Children whose walk crosses here</td><td>${num(p.kids)}</td></tr>
    <tr><td>Pedestrian/cyclist crashes within 30 m</td><td>${num(p.crashes)}</td></tr>
    <tr><td>On the map</td><td>${p.evidence === "unmarked crossing mapped" ? "an unmarked crossing of the busy road (no zebra, signals or patrol)" : p.evidence === "crossing of unknown type mapped" ? "a crossing of unknown type" : "no crossing mapped on the busy road within 20 m"}</td></tr>${air}
  </table><p class="caveat">From OpenStreetMap and Auckland Transport records; a crossing may still exist on the street.</p></div>`;
}

// If a popup opens under the panel, slide the map just far enough to show it:
// sideways when the panel sits on the left, upwards when it is docked at the bottom.
function clearOfPanel(popup) {
  const p = popup.getElement().getBoundingClientRect();
  const q = document.getElementById("panel").getBoundingClientRect();
  if (p.right <= q.left || p.left >= q.right || p.bottom <= q.top || p.top >= q.bottom) return;
  const docked = q.left <= 0 && q.right >= window.innerWidth;
  map.panBy(docked ? [0, p.bottom - q.top + 8] : [p.left - q.right - 8, 0], { duration: 300 });
}

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  center: [174.78, -36.88],
  zoom: 9.6,
  maxBounds: [[173.6, -37.6], [176.0, -35.9]],
  attributionControl: { compact: true },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

map.on("load", () => {
  // Insert data below the basemap labels so place names stay readable.
  const firstSymbol = map.getStyle().layers.find((l) => l.type === "symbol")?.id;

  map.addSource("zones", {
    type: "geojson", data: "data/zones.geojson",
    attribution: "Zones: Ministry of Education; analysis: LINZ, Stats NZ, NZTA, Auckland Transport, Otago NZDep, © OpenStreetMap contributors",
  });
  map.addSource("crossings", { type: "geojson", data: "data/crossings.geojson" });

  map.addLayer({
    id: "zone-fill", type: "fill", source: "zones",
    paint: { "fill-color": fillExpr("b13"), "fill-opacity": 0.6 },
  }, firstSymbol);
  map.addLayer({
    id: "zone-line", type: "line", source: "zones",
    paint: { "line-color": "#36414b", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.3, 13, 1.2], "line-opacity": 0.7 },
  }, firstSymbol);
  map.addLayer({
    id: "crossing-dot", type: "circle", source: "crossings",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["sqrt", ["get", "kids"]], 5, 3, 22, 11],
      "circle-color": "#b3123b",
      "circle-opacity": 0.85,
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 1,
    },
  });

  renderLegend("b13");

  document.querySelectorAll('input[name="metric"]').forEach((el) =>
    el.addEventListener("change", (e) => {
      map.setPaintProperty("zone-fill", "fill-color", fillExpr(e.target.value));
      renderLegend(e.target.value);
    }));

  document.getElementById("show-crossings").addEventListener("change", (e) =>
    map.setLayoutProperty("crossing-dot", "visibility", e.target.checked ? "visible" : "none"));

  map.on("click", (e) => {
    const dots = map.getLayer("crossing-dot") && map.getLayoutProperty("crossing-dot", "visibility") !== "none"
      ? map.queryRenderedFeatures(e.point, { layers: ["crossing-dot"] }) : [];
    let html;
    if (dots.length) {
      html = crossingHtml(dots[0].properties);
    } else {
      // Zones can overlap; list every zone at this point, smallest last-drawn first.
      const seen = new Set();
      const zs = map.queryRenderedFeatures(e.point, { layers: ["zone-fill"] })
        .filter((f) => !seen.has(f.properties.id) && seen.add(f.properties.id));
      if (!zs.length) return;
      html = zs.map((f) => zoneHtml(f.properties)).join("") +
        `<p class="caveat">A child in overlapping zones counts in each of them, except in the busy-road share, which counts them at the nearer school only.</p>`;
      if (zs.length > 1) html = `<p class="caveat" style="margin:0 0 6px">This spot is in ${zs.length} overlapping zones.</p>` + html;
    }
    const popup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(e.lngLat).setHTML(html).addTo(map);
    clearOfPanel(popup);
  });

  for (const id of ["zone-fill", "crossing-dot"]) {
    map.on("mouseenter", id, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; });
  }
});

// Collapsible panel (starts collapsed on small screens).
const panel = document.getElementById("panel");
const toggle = document.getElementById("toggle");
function setCollapsed(c) {
  panel.classList.toggle("collapsed", c);
  toggle.textContent = c ? "Show" : "Hide";
  toggle.setAttribute("aria-expanded", String(!c));
}
toggle.addEventListener("click", () => setCollapsed(!panel.classList.contains("collapsed")));
if (window.matchMedia("(max-width: 600px)").matches) setCollapsed(true);
