// Map-art extension: tile improvements (roads and railroads, ports, airports), and — where the data exists —
// military forts and restricted ground, wonders and protected land, and freight trade routes, each as a static layer
// drawn into the cached map (nothing animates; an idle map draws no frames), with a switch in the "Map" menu.
//
// Data: poi.json (ChinaCiv's ports, airports and railway hubs), infrastructure.json, military.json, wonders.json and
// trade.json. Which of them exist is decided by data/manifest.json (written by the pipeline): a file that is not
// listed is never requested, so the console stays free of 404s and the "Map" menu only offers switches that really
// have something to draw. China's map ships the terrain, rivers, borders and cities inside world.json; the US-only
// layers (military bases, wonders, county statistics) have no Chinese counterpart yet, so they are simply absent.
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips as usTips } from "./tips.js";
import { tips as cnTips } from "./cn/tips.js";

const TOGGLES = [
  { id: "roads", file: "infrastructure", label: "道路", icon: "t-road", def: true, title: "主要公路（示意线位：Natural Earth 1:10m，中国境内无路名）", layers: ["roads"] },
  { id: "rail", file: "infrastructure", label: "铁路", icon: "t-rail", def: true, title: "主要铁路线（示意线位：Natural Earth 1:10m）", layers: ["rail"] },
  { id: "hubs", file: "poi", label: "港口·机场·铁路枢纽", icon: "d-harbor", def: true, title: "港口、机场与铁路枢纽（按官方吞吐量分级）", layers: ["hubs"] },
  { id: "military", file: "military", label: "军事设施", icon: "m-army", def: true, title: "军事设施与限制区", layers: ["forts", "restricted", "plates"] },
  { id: "wonders", file: "wonders", label: "名胜", icon: "w-landmark", def: true, title: "名胜古迹与保护区", layers: ["wonders", "protected", "plates"] },
  { id: "trade", file: "trade", label: "贸易路线", icon: "t-trade", def: false, title: "地区之间的货运流向", layers: ["trade"] },
];

// The tooltips follow the data: the Chinese POI file says so in its own header, the US files do not.
const isCn = (m) => m.data.poi?.lang === "zh" || m.data.infrastructure?.lang === "zh";
const pick = (cnFn, usFn) => (d, m) => (isCn(m) ? cnFn(d, m) : usFn(d, m));

export function install(app) {
  const model = createModel(app.w);
  const available = new Set(app.data.manifest?.optional || []);
  const toggles = TOGGLES.filter((t) => available.has(t.file));
  const on = Object.fromEntries(toggles.map((t) => [t.id, t.def]));
  const tips = {
    ...usTips,
    port: pick(cnTips.port, usTips.port),
    airport: pick(cnTips.airport, usTips.airport),
    railhub: (d, m) => (isCn(m) ? cnTips.railhub(d, m) : null),
    movedNote: (d, m) => (isCn(m) ? cnTips.movedNote(d, m) : null),
  };
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  for (const t of toggles) {
    app.ui.addMapToggle({
      id: t.id, label: t.label, icon: t.icon, title: t.title, default: t.def,
      get: () => on[t.id],
      set: (v) => {
        on[t.id] = !!v;
        app.requestDraw();
      },
    });
  }

  const apply = (name, data) => {
    model.setData(name, data);
    app.requestDraw();
  };
  for (const name of ["poi", "infrastructure", "military", "wonders", "trade"]) {
    if (!available.has(name)) continue;
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
