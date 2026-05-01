import TelegramBot from "node-telegram-bot-api";
import exifr from "exifr";
import { GoogleGenAI } from "@google/genai";
import OpenAI from "openai";
import Anthropic from "@anthropic-ai/sdk";
// ══════════════════════════════════════════════
//  ВСТАВЬ СВОИ КЛЮЧИ ЗДЕСЬ
// ══════════════════════════════════════════════
const TELEGRAM_BOT_TOKEN = "СЮДА_ТОКЕН_ОТ_BOTFATHER";
const GEMINI_API_KEY     = "СЮДА_КЛЮЧ_GEMINI";
const OPENAI_API_KEY     = "СЮДА_КЛЮЧ_OPENAI";       // или "" если нет
const ANTHROPIC_API_KEY  = "СЮДА_КЛЮЧ_ANTHROPIC";    // или "" если нет
const PICARTA_API_KEY    = "СЮДА_КЛЮЧ_PICARTA";       // или "" если нет
// ══════════════════════════════════════════════
const gemini    = GEMINI_API_KEY    ? new GoogleGenAI({ apiKey: GEMINI_API_KEY })   : null;
const openai    = OPENAI_API_KEY    ? new OpenAI({ apiKey: OPENAI_API_KEY })         : null;
const anthropic = ANTHROPIC_API_KEY ? new Anthropic({ apiKey: ANTHROPIC_API_KEY })  : null;
const TG_LIMIT = 4000;
// ─── PROMPTS ──────────────────────────────────────────────────────────────────
const EXTRACT_PROMPT = `Ты — OCR и детектор объектов. Извлеки из фото ВСЕ текстовые и визуальные улики для определения геолокации.
Верни СТРОГО JSON без пояснений:
{
  "visible_text": ["любые слова, цифры, буквы — каждое слово отдельно"],
  "street_signs": ["названия улиц, номера домов, указатели"],
  "shop_brands": ["названия магазинов, кафе, заправок, банков"],
  "plate_fragments": ["фрагменты номерных знаков"],
  "landmarks": ["узнаваемые здания, памятники, мосты"],
  "vehicle_models": ["марки и модели всех видимых машин, автобусов, трамваев"],
  "infrastructure": ["трамвайные рельсы", "столбы бетонные СВ-95", "тротуарная плитка серая", "и т.д."],
  "language_script": "кириллица / латиница / арабица / смешанная / не видно",
  "building_series": "серия панельного дома (П-44, 1-335, 606, КОПЭ...) или null"
}
Если что-то не видно — пустой массив. Не выдумывай. ТОЛЬКО JSON.`;
function buildMainPrompt(ctx) {
  const parts = ["=== ИЗВЛЕЧЁННЫЕ УЛИКИ (OCR + детектор) ==="];
  if (ctx) {
    if (ctx.language_script)        parts.push(`Язык надписей: ${ctx.language_script}`);
    if (ctx.visible_text?.length)   parts.push(`Видимый текст: ${ctx.visible_text.join(", ")}`);
    if (ctx.street_signs?.length)   parts.push(`Знаки/улицы: ${ctx.street_signs.join(", ")}`);
    if (ctx.shop_brands?.length)    parts.push(`Магазины/бренды: ${ctx.shop_brands.join(", ")}`);
    if (ctx.plate_fragments?.length) parts.push(`Номера машин: ${ctx.plate_fragments.join(", ")}`);
    if (ctx.landmarks?.length)      parts.push(`Ориентиры: ${ctx.landmarks.join(", ")}`);
    if (ctx.vehicle_models?.length) parts.push(`Транспорт: ${ctx.vehicle_models.join(", ")}`);
    if (ctx.infrastructure?.length) parts.push(`Инфраструктура: ${ctx.infrastructure.join(", ")}`);
    if (ctx.building_series)        parts.push(`Серия дома: ${ctx.building_series}`);
  }
  parts.push("=== ИСПОЛЬЗУЙ ЭТИ УЛИКИ С АБСОЛЮТНЫМ ПРИОРИТЕТОМ ===");
  return `Ты — лучший в мире эксперт по визуальной геолокации. Профессиональный игрок GeoGuessr (10 000 часов) и OSINT-аналитик.
${parts.join("\n")}
Проведи ДЕТАЛЬНЫЙ анализ фото по каждому пункту:
1. СЕРИИ ПАНЕЛЬНЫХ ДОМОВ: П-44, П-3М, КОПЭ, И-209А = Москва. 1-335, 1-468, 606 = Санкт-Петербург. 111-90, 111-97 = регионы. 97 серия = Екатеринбург.
2. СТОЛБЫ И ПРОВОДА: деревянные с укосинами = сёла СНГ. СВ-95 бетонные конические = Россия города. СИП-провода = после 2000.
3. ДОРОЖНЫЕ ЗНАКИ: ГОСТ Р 52290 = Россия. Жёлтый фон = Беларусь. Синий = Украина.
4. ТРАНСПОРТ: Lada/УАЗ = СНГ. ЛиАЗ 5292 = крупные города РФ. ПАЗ = регионы. МАЗ = Беларусь.
5. ВЫВЕСКИ: Пятёрочка/Магнит/Перекрёсток = Россия. Сильпо/АТБ = Украина. Евроопт = Беларусь.
6. АСФАЛЬТ И ТРОТУАРЫ: серая квадратная плитка = Москва реновация. Красный кирпич = СПб центр. Советский бетон = провинция.
7. БАЛКОНЫ: застеклённые вразнобой = регионы. Металлостекло = реновация Москва.
8. ДЕРЕВЬЯ: берёза = центральная Россия. Тополь пирамидальный = юг/Казахстан. Каштан = Украина/юг.
9. ИНФРАСТРУКТУРА: надземные теплотрассы = северная Россия/Сибирь. Синие шкафы МОЭсК = Московская область.
10. ОСОБЫЕ МАРКЕРЫ: Триколор ТВ = Россия. Реклама с ценами. Номера машин.
Верни СТРОГО валидный JSON:
{
  "reasoning": "детективная цепочка улик",
  "top_candidates": [
    {"country": "Россия", "region": "Свердловская область", "city": "Екатеринбург", "district": "Уралмаш", "street": "пр. Космонавтов", "lat": 56.8765, "lon": 60.6143, "confidence": 0.72},
    {"country": "Россия", "region": "Челябинская область", "city": "Челябинск", "district": null, "street": null, "lat": 55.154, "lon": 61.429, "confidence": 0.15}
  ]
}
ПРАВИЛА:
- lat/lon до 0.001 — конкретный район, не центр страны.
- Санкт-Петербург ТОЛЬКО если серии 1-335/606 или гранитные набережные/классика Невского.
- Москва ТОЛЬКО если серии П-44/КОПЭ или метро/МЦК/МЦД-знаки.
- district и street — null если не определимо.
- ТОЛЬКО JSON.`;
}
function buildDistrictPrompt(city, region, country, ctx) {
  const clues = ctx ? [
    ctx.visible_text?.length  ? `Текст: ${ctx.visible_text.join(", ")}` : "",
    ctx.street_signs?.length  ? `Знаки: ${ctx.street_signs.join(", ")}` : "",
    ctx.landmarks?.length     ? `Ориентиры: ${ctx.landmarks.join(", ")}` : "",
  ].filter(Boolean).join("\n") : "";
  return `Ты — эксперт по геолокации. Установлено: фото снято в городе ${city}, ${region}, ${country}.
${clues ? `\nУлики:\n${clues}\n` : ""}
Определи РАЙОН и УЛИЦУ внутри ${city}. Смотри на стиль застройки, номера домов, названия улиц на знаках, характерные объекты, рельеф.
Верни СТРОГО JSON:
{"district":"название района или null","street":"название улицы или null","lat":0.0,"lon":0.0,"confidence":0.5,"reasoning":"почему этот район"}
ТОЛЬКО JSON.`;
}
// ─── UTIL ─────────────────────────────────────────────────────────────────────
function extractJson(text) {
  if (!text) return null;
  let t = text.trim().replace(/^```json\s*/i,"").replace(/^```\s*/i,"").replace(/```\s*$/i,"");
  const s = t.indexOf("{"), e = t.lastIndexOf("}");
  if (s===-1||e===-1) return null;
  try { return JSON.parse(t.slice(s,e+1)); } catch { return null; }
}
function normCandidates(parsed) {
  return (parsed?.top_candidates ?? []).slice(0,3).map(c => ({
    country:    c.country    ?? undefined,
    region:     c.region     ?? undefined,
    city:       c.city       ?? undefined,
    district:   c.district   ?? undefined,
    street:     c.street     ?? undefined,
    lat:        typeof c.lat==="number" ? c.lat : undefined,
    lon:        typeof c.lon==="number" ? c.lon : undefined,
    confidence: typeof c.confidence==="number" ? c.confidence : undefined,
  }));
}
// ─── EXIF ─────────────────────────────────────────────────────────────────────
async function extractExifGps(buffer) {
  try {
    const d = await exifr.parse(buffer, { gps:true, exif:true });
    if (!d) return null;
    const lat = d.latitude, lon = d.longitude;
    if (typeof lat!=="number"||typeof lon!=="number") return null;
    return { lat, lon,
      altitude: typeof d.GPSAltitude==="number" ? d.GPSAltitude : undefined,
      takenAt:  d.DateTimeOriginal instanceof Date ? d.DateTimeOriginal.toISOString() : undefined,
    };
  } catch { return null; }
}
// ─── REVERSE GEOCODE ──────────────────────────────────────────────────────────
async function reverseGeocode(lat, lon) {
  try {
    const r = await fetch(
      `https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=json&accept-language=ru`,
      { headers: { "User-Agent": "TelegramGeoBot/2.0" } }
    );
    if (!r.ok) return null;
    const d = await r.json(), a = d.address ?? {};
    return {
      city:    a.city ?? a.town ?? a.village ?? a.hamlet,
      state:   a.state ?? a.region,
      country: a.country,
      display: d.display_name,
    };
  } catch { return null; }
}
// ─── PICARTA ──────────────────────────────────────────────────────────────────
async function callPicarta(base64) {
  if (!PICARTA_API_KEY) return null;
  try {
    const r = await fetch("https://picarta.ai/classify", {
      method:"POST",
      headers:{"Content-Type":"application/json","Authorization":`Bearer ${PICARTA_API_KEY}`},
      body: JSON.stringify({ TOKEN:PICARTA_API_KEY, IMAGE:base64, TOP_K:3,
        Center_LATITUDE:null, Center_LONGITUDE:null, RADIUS:null }),
    });
    if (!r.ok) return null;
    const d = await r.json();
    const top = { country:d.country, province:d.province, city:d.city,
      lat:typeof d.ai_lat==="number"?d.ai_lat:undefined,
      lon:typeof d.ai_lon==="number"?d.ai_lon:undefined,
      confidence:typeof d.ai_confidence==="number"?d.ai_confidence:undefined };
    const candidates = Array.isArray(d.topk_predictions_dict)
      ? d.topk_predictions_dict.map(c=>({ country:c.country, province:c.province, city:c.city,
          lat:c.gps?.[0], lon:c.gps?.[1], confidence:c.score }))
      : [top];
    return { topCandidate:top, candidates };
  } catch { return null; }
}
// ─── OVERPASS ─────────────────────────────────────────────────────────────────
async function validateOverpass(lat, lon) {
  try {
    const q = `[out:json][timeout:7];(
      node["railway"="tram_stop"](around:5000,${lat},${lon});
      way["railway"="tram"](around:5000,${lat},${lon});
      node["railway"="station"]["station"="subway"](around:5000,${lat},${lon});
      node["place"~"city|town"](around:30000,${lat},${lon});
      node["amenity"~"university|hospital|stadium"](around:5000,${lat},${lon});
    );out body 20;`;
    const r = await fetch("https://overpass-api.de/api/interpreter",{
      method:"POST", headers:{"Content-Type":"application/x-www-form-urlencoded"},
      body:`data=${encodeURIComponent(q)}`, signal:AbortSignal.timeout(8000),
    });
    if (!r.ok) return null;
    const data = await r.json(), el = data.elements ?? [];
    return {
      hasTram:  el.some(e=>e.tags?.railway==="tram_stop"||(e.type==="way"&&e.tags?.railway==="tram")),
      hasMetro: el.some(e=>e.tags?.railway==="station"&&e.tags?.station==="subway"),
      places:   [...new Set(el.filter(e=>e.tags?.name).map(e=>e.tags.name))].slice(0,5),
      cityName: el.find(e=>e.tags?.place==="city"||e.tags?.place==="town")?.tags?.name,
    };
  } catch { return null; }
}
// ─── AI: OCR ─────────────────────────────────────────────────────────────────
async function extractContext(base64, mimeType) {
  if (!gemini) return null;
  try {
    const res = await gemini.models.generateContent({
      model:"gemini-2.5-flash-preview-05-20",
      contents:[{role:"user",parts:[{text:EXTRACT_PROMPT},{inlineData:{mimeType,data:base64}}]}],
      config:{maxOutputTokens:2048,temperature:0.0},
    });
    const p = extractJson(res.text ?? "");
    if (!p) return null;
    return { visible_text:p.visible_text??[], street_signs:p.street_signs??[],
      shop_brands:p.shop_brands??[], plate_fragments:p.plate_fragments??[],
      landmarks:p.landmarks??[], vehicle_models:p.vehicle_models??[],
      infrastructure:p.infrastructure??[], language_script:p.language_script??"не видно",
      building_series:p.building_series??null };
  } catch { return null; }
}
// ─── AI: АНАЛИЗ ───────────────────────────────────────────────────────────────
async function analyzeGemini(base64, mimeType, ctx) {
  if (!gemini) return { source:"Gemini 2.5 Pro", ok:false, candidates:[] };
  try {
    const res = await gemini.models.generateContent({
      model:"gemini-2.5-pro",
      contents:[{role:"user",parts:[{text:buildMainPrompt(ctx)},{inlineData:{mimeType,data:base64}}]}],
      config:{maxOutputTokens:8192,temperature:0.1},
    });
    const p = extractJson(res.text??"");
    if (!p) return { source:"Gemini 2.5 Pro", ok:false, error:"не разобрал ответ", candidates:[] };
    return { source:"Gemini 2.5 Pro", ok:true, candidates:normCandidates(p) };
  } catch(e) { return { source:"Gemini 2.5 Pro", ok:false, error:e?.message, candidates:[] }; }
}
async function analyzeOpenAI(base64, mimeType, ctx) {
  if (!openai) return { source:"GPT-5", ok:false, candidates:[] };
  try {
    const res = await openai.chat.completions.create({
      model:"gpt-5.4", max_completion_tokens:8192,
      response_format:{type:"json_object"},
      messages:[
        {role:"system",content:"Ты — эксперт по визуальной геолокации. Отвечаешь ТОЛЬКО валидным JSON."},
        {role:"user",content:[
          {type:"text",text:buildMainPrompt(ctx)},
          {type:"image_url",image_url:{url:`data:${mimeType};base64,${base64}`,detail:"high"}},
        ]},
      ],
    });
    const p = extractJson(res.choices[0]?.message?.content??"");
    if (!p) return { source:"GPT-5", ok:false, error:"не разобрал ответ", candidates:[] };
    return { source:"GPT-5", ok:true, candidates:normCandidates(p) };
  } catch(e) { return { source:"GPT-5", ok:false, error:e?.message, candidates:[] }; }
}
async function analyzeAnthropic(base64, mimeType, ctx) {
  if (!anthropic) return { source:"Claude Opus 4.7", ok:false, candidates:[] };
  try {
    const res = await anthropic.messages.create({
      model:"claude-opus-4-7", max_tokens:8192,
      system:"Ты — эксперт по визуальной геолокации. Отвечаешь ТОЛЬКО валидным JSON.",
      messages:[{role:"user",content:[
        {type:"image",source:{type:"base64",media_type:mimeType,data:base64}},
        {type:"text",text:buildMainPrompt(ctx)},
      ]}],
    });
    const block = res.content.find(b=>b.type==="text");
    const p = extractJson(block?.text??"");
    if (!p) return { source:"Claude Opus 4.7", ok:false, error:"не разобрал ответ", candidates:[] };
    return { source:"Claude Opus 4.7", ok:true, candidates:normCandidates(p) };
  } catch(e) { return { source:"Claude Opus 4.7", ok:false, error:e?.message, candidates:[] }; }
}
async function narrowDistrict(base64, mimeType, city, region, country, ctx) {
  if (!gemini) return null;
  try {
    const res = await gemini.models.generateContent({
      model:"gemini-2.5-pro",
      contents:[{role:"user",parts:[
        {text:buildDistrictPrompt(city,region,country,ctx)},
        {inlineData:{mimeType,data:base64}},
      ]}],
      config:{maxOutputTokens:2048,temperature:0.1},
    });
    const p = extractJson(res.text??"");
    if (!p) return null;
    return { district:p.district??undefined, street:p.street??undefined,
      lat:typeof p.lat==="number"?p.lat:undefined,
      lon:typeof p.lon==="number"?p.lon:undefined,
      confidence:typeof p.confidence==="number"?p.confidence:undefined };
  } catch { return null; }
}
// ─── КОНСЕНСУС ────────────────────────────────────────────────────────────────
function buildConsensus(analyses, picarta) {
  const tally = new Map();
  let total = 0;
  for (const a of analyses) {
    if (!a.ok||!a.candidates.length) continue;
    total++;
    a.candidates.forEach((c,i) => {
      const k = [c.country,c.region,c.city].filter(Boolean).join("/").toLowerCase();
      if (!k) return;
      const w = (c.confidence??0.4)*(1-i*0.2);
      const e = tally.get(k);
      e ? (e.weight+=w, e.count++) : tally.set(k,{c,weight:w,count:1});
    });
  }
  if (picarta?.topCandidate) {
    total++;
    const c = { country:picarta.topCandidate.country, region:picarta.topCandidate.province,
      city:picarta.topCandidate.city, lat:picarta.topCandidate.lat,
      lon:picarta.topCandidate.lon, confidence:picarta.topCandidate.confidence };
    const k = [c.country,c.region,c.city].filter(Boolean).join("/").toLowerCase();
    if (k) {
      const w = (c.confidence??0.5)*1.5;
      const e = tally.get(k);
      e ? (e.weight+=w, e.count++) : tally.set(k,{c,weight:w,count:1});
    }
  }
  if (!tally.size) return { best:null, agreementCount:0, totalSources:total };
  let best = null;
  for (const v of tally.values()) if (!best||v.weight>best.weight) best=v;
  return { best:best?.c??null, agreementCount:best?.count??0, totalSources:total };
}
// ─── TELEGRAM ─────────────────────────────────────────────────────────────────
const esc  = t => String(t).replace(/([_*`[\]()])/g,"\\$1");
const gmap = (lat,lon) => typeof lat==="number"&&typeof lon==="number" ? `https://www.google.com/maps?q=${lat},${lon}` : null;
const ymap = (lat,lon) => typeof lat==="number"&&typeof lon==="number" ? `https://yandex.ru/maps/?ll=${lon},${lat}&z=15&pt=${lon},${lat}` : null;
const coord= (lat,lon) => typeof lat==="number"&&typeof lon==="number" ? `${lat.toFixed(4)}, ${lon.toFixed(4)}` : "—";
const place= c => [c.street,c.district,c.city,c.region,c.country].filter(Boolean).join(", ")||"—";
const cand = c => `${place(c)}${typeof c.confidence==="number"?` (${Math.round(c.confidence*100)}%)`:""}`;
async function sendLong(bot, chatId, text) {
  const chunks=[]; let buf="";
  for (const line of text.split("\n")) {
    if ((buf+line+"\n").length>TG_LIMIT){chunks.push(buf);buf="";}
    buf+=line+"\n";
  }
  if (buf) chunks.push(buf);
  for (const c of chunks)
    await bot.sendMessage(chatId,c,{parse_mode:"Markdown",disable_web_page_preview:true});
}
const bot = new TelegramBot(TELEGRAM_BOT_TOKEN, { polling:true });
bot.on("polling_error", e => console.error("Polling error:", e?.message));
bot.onText(/^\/start/, msg => bot.sendMessage(msg.chat.id,"👋 Пришли фото — определю, где оно снято."));
bot.onText(/^\/help/,  msg => bot.sendMessage(msg.chat.id,"Пришли фото. Лучше документом (📎 → файл)."));
async function handleImage(chatId, fileId) {
  let working = null;
  try {
    working = await bot.sendMessage(chatId,"🔎 Определяю место… (~30–60 сек)");
    const file = await bot.getFile(fileId);
    if (!file.file_path) throw new Error("Telegram не вернул file_path");
    const resp = await fetch(`https://api.telegram.org/file/bot${TELEGRAM_BOT_TOKEN}/${file.file_path}`);
    if (!resp.ok) throw new Error(`Ошибка скачивания: ${resp.status}`);
    const buffer  = Buffer.from(await resp.arrayBuffer());
    const lower   = file.file_path.toLowerCase();
    const mimeType = lower.endsWith(".png")?"image/png":lower.endsWith(".webp")?"image/webp":"image/jpeg";
    const base64  = buffer.toString("base64");
    // EXIF — если есть GPS сразу точный ответ
    const exif = await extractExifGps(buffer);
    if (exif) {
      const rev = await reverseGeocode(exif.lat, exif.lon);
      const p   = rev ? [rev.city,rev.state,rev.country].filter(Boolean).join(", ") : "—";
      const lines = ["🎯 *Точное место (EXIF)*","",`📍 ${p||"адрес не получен"}`,`🌍 ${coord(exif.lat,exif.lon)}`];
      if (rev?.display) lines.push(`📮 ${esc(rev.display)}`);
      const gl=gmap(exif.lat,exif.lon), yl=ymap(exif.lat,exif.lon);
      if (gl) lines.push(`🗺 [Google Maps](${gl})`);
      if (yl) lines.push(`🗺 [Яндекс Карты](${yl})`);
      await bot.sendMessage(chatId,lines.join("\n"),{parse_mode:"Markdown",disable_web_page_preview:false});
      return;
    }
    // OCR + Picarta параллельно
    const [ctx, picarta] = await Promise.all([
      extractContext(base64, mimeType),
      callPicarta(base64),
    ]);
    // Основной анализ тремя ИИ
    const analyses = await Promise.all([
      analyzeGemini(base64, mimeType, ctx),
      analyzeOpenAI(base64, mimeType, ctx),
      analyzeAnthropic(base64, mimeType, ctx),
    ]);
    // Консенсус
    const consensus = buildConsensus(analyses, picarta);
    // Уточнение до района
    if (consensus.best?.city && (consensus.best?.confidence??0) >= 0.4) {
      const d = await narrowDistrict(base64,mimeType,
        consensus.best.city, consensus.best.region??"", consensus.best.country??"", ctx);
      if (d) {
        if (d.district && !consensus.best.district) consensus.best.district = d.district;
        if (d.street   && !consensus.best.street)   consensus.best.street   = d.street;
        if (d.lat && d.lon && (d.confidence??0)>0.5) { consensus.best.lat=d.lat; consensus.best.lon=d.lon; }
      }
    }
    // Overpass проверка
    let osmInfo = "";
    if (typeof consensus.best?.lat==="number"&&typeof consensus.best?.lon==="number") {
      const osm = await validateOverpass(consensus.best.lat, consensus.best.lon);
      if (osm) {
        const rows=[];
        if (osm.cityName)  rows.push(`Город (OSM): ${osm.cityName}`);
        if (osm.hasTram)   rows.push("✓ Трамвайные линии подтверждены (OSM)");
        if (osm.hasMetro)  rows.push("✓ Метро подтверждено (OSM)");
        if (osm.places?.length) rows.push(`Объекты рядом: ${osm.places.join(", ")}`);
        if (rows.length) osmInfo = rows.join("\n");
      }
    }
    // Ответ
    const lines=[];
    if (consensus.best) {
      lines.push(`📍 *${place(consensus.best)}*`);
      if (typeof consensus.best.lat==="number"&&typeof consensus.best.lon==="number") {
        lines.push(`🌍 ${coord(consensus.best.lat,consensus.best.lon)}`);
        const rev = await reverseGeocode(consensus.best.lat, consensus.best.lon);
        if (rev?.display) lines.push(`📮 ${esc(rev.display)}`);
        const gl=gmap(consensus.best.lat,consensus.best.lon), yl=ymap(consensus.best.lat,consensus.best.lon);
        if (gl&&yl) lines.push(`🗺 [Google Maps](${gl})   [Яндекс](${yl})`);
      }
      const pct = typeof consensus.best.confidence==="number"?Math.round(consensus.best.confidence*100):null;
      lines.push(`📊 Согласие: ${consensus.agreementCount}/${consensus.totalSources}${pct!==null?` · уверенность ${pct}%`:""}`);
      if (osmInfo){lines.push("");lines.push("🗄 *OpenStreetMap:*");lines.push(osmInfo);}
    } else {
      lines.push("⚠️ Не удалось определить место.");
      lines.push("Пришли фото с деталями: вывески, дома, транспорт.");
    }
    // Версии источников
    const altLines=[];
    if (picarta?.candidates?.[0]) {
      const t=picarta.candidates[0];
      const p=[t.city,t.province,t.country].filter(Boolean).join(", ")||"—";
      const c=typeof t.confidence==="number"?` (${Math.round(t.confidence*100)}%)`:"";
      altLines.push(`• Picarta: ${p}${c}`);
    }
    for (const a of analyses)
      if (a.ok&&a.candidates[0]) altLines.push(`• ${a.source}: ${cand(a.candidates[0])}`);
    if (altLines.length){lines.push("");lines.push("_Версии источников:_");lines.push(...altLines);}
    // Улики
    if (ctx) {
      const clues=[];
      if (ctx.visible_text?.length)  clues.push(`Текст: ${ctx.visible_text.slice(0,5).join(", ")}`);
      if (ctx.shop_brands?.length)   clues.push(`Бренды: ${ctx.shop_brands.join(", ")}`);
      if (ctx.street_signs?.length)  clues.push(`Знаки: ${ctx.street_signs.join(", ")}`);
      if (ctx.building_series)       clues.push(`Серия дома: ${ctx.building_series}`);
      if (clues.length){lines.push("");lines.push("_Улики на фото:_ "+clues.join(" · "));}
    }
    await sendLong(bot, chatId, lines.join("\n"));
  } catch(err) {
    console.error("Ошибка:", err);
    await bot.sendMessage(chatId,`❌ Ошибка: ${err?.message??"неизвестная ошибка"}`);
  } finally {
    if (working) bot.deleteMessage(chatId, working.message_id).catch(()=>{});
  }
}
bot.on("photo",    async msg => { if (!msg.photo?.length) return; await handleImage(msg.chat.id, msg.photo[msg.photo.length-1].file_id); });
bot.on("document", async msg => { if (!msg.document) return; if (!(msg.document.mime_type??"").startsWith("image/")){ bot.sendMessage(msg.chat.id,"Пришли изображение."); return; } await handleImage(msg.chat.id, msg.document.file_id); });
bot.on("message",  msg => { if (msg.photo||msg.document||msg.text?.startsWith("/")) return; bot.sendMessage(msg.chat.id,"📷 Пришли фото — определю, где оно снято."); });
console.log("Bot started ✓");
