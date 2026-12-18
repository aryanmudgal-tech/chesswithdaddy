// Draws one frame of the game video for any moment t, in seconds.
// No timers or CSS animations: the same t always gives the same picture, so the
// capture script can step through the video frame by frame.

const SIZE = 90; // pixels per square
const SIDES = ["white", "black"];
const BOOK_ICON =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M2.5 5.2C5.3 3.9 8.6 4 11 5.8v13.6c-2.4-1.6-5.7-1.7-8.5-.4V5.2zm19 0c-2.8-1.3-6.1-1.2-8.5.6v13.6c2.4-1.6 5.7-1.7 8.5-.4V5.2z"/></svg>';
const LABELS = {
  book: { name: "Book", color: "#8a5a3c", icon: BOOK_ICON },
  brilliant: { name: "Brilliant", color: "#6c3fd1", icon: "!!" },
  great: { name: "Great", color: "#2563c9", icon: "!" },
  best: { name: "Best", color: "#1d7f4e", icon: "★" },
  excellent: { name: "Excellent", color: "#3f9a63", icon: "✓" },
  good: { name: "Good", color: "#7c9a86", icon: "✓" },
  inaccuracy: { name: "Inaccuracy", color: "#e3a514", icon: "?!", dark: true },
  mistake: { name: "Mistake", color: "#e0701f", icon: "?" },
  miss: { name: "Miss", color: "#c43c86", icon: "✕" },
  blunder: { name: "Blunder", color: "#c2281d", icon: "??" },
  illegal: { name: "Illegal", color: "#c2281d", icon: "✕" },
};
const ORDER = ["book", "brilliant", "great", "best", "excellent", "good", "inaccuracy", "mistake", "miss", "blunder"];

const $ = (id) => document.getElementById(id);
const clamp = (x, low = 0, high = 1) => Math.min(high, Math.max(low, x));
const ease = (p) => 1 - Math.pow(1 - p, 3);

let data = null;
const svgs = {};
let moveEvents = [];
let reviewEvent = null;

// Small helpers

function xy(square) {
  return { x: (square.charCodeAt(0) - 97) * SIZE, y: (8 - Number(square[1])) * SIZE };
}

function piecesIn(fen) {
  const pieces = [];
  fen.split(" ")[0].split("/").forEach((row, i) => {
    let file = 0;
    for (const symbol of row) {
      if (symbol >= "1" && symbol <= "8") file += Number(symbol);
      else pieces.push({ symbol, square: "abcdefgh"[file++] + (8 - i) });
    }
  });
  return pieces;
}

function pieceAt(fen, square) {
  return piecesIn(fen).find((piece) => piece.square === square)?.symbol;
}

function art(symbol) {
  return svgs[symbol === symbol.toUpperCase() ? symbol : "b" + symbol];
}

function at(className, { x, y }, inner = "", extra = "") {
  return `<div class="${className}" style="left:${x}px;top:${y}px;${extra}">${inner}</div>`;
}

function badge(label, place = "") {
  const look = LABELS[label];
  return `<span class="badge" style="background:${look.color};color:${look.dark ? "#17264a" : "#fff"};${place}">${look.icon}</span>`;
}

function money(dollars) {
  return `$${dollars.toFixed(2)}`;
}

function thinking(seconds) {
  const whole = Math.round(seconds);
  return whole < 60 ? `${whole} s` : `${Math.floor(whole / 60)} min ${whole % 60} s`;
}

function clock(seconds) {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function evaluation(text, short = false) {
  if (text === "1-0" || text === "0-1") return short ? text : "Checkmate";
  if (/^-?M\d+$/.test(text)) return (text.startsWith("-") ? "−#" : "#") + text.replace(/^-?M/, "");
  const value = Number(text);
  if (Number.isNaN(value)) return text;
  const shown = short ? Math.abs(value).toFixed(1) : Math.abs(value).toFixed(2);
  return (value < 0 ? "−" : "+") + shown;
}

function slideTime(event) {
  return Math.min(0.22, 0.6 * (event.end - event.start));
}

function eventAt(t) {
  let found = data.timeline[0];
  for (const event of data.timeline) {
    if (event.start <= t) found = event;
    else break;
  }
  return found;
}

// Parts drawn once

function buildStatic() {
  for (const side of SIDES) $(`strip-${side}`).querySelector(".name").textContent = data.names[side];
  $("hook-white").textContent = data.full_names.white;
  $("hook-black").textContent = data.full_names.black;

  let coords = "";
  for (let i = 0; i < 8; i++) {
    const fileDark = i % 2 === 0; // a1, c1, e1, g1 are dark
    coords += `<span class="coord" style="left:${i * SIZE + 76}px;top:${7 * SIZE + 72}px;color:${fileDark ? "var(--vinyl-light)" : "var(--vinyl)"}">${"abcdefgh"[i]}</span>`;
    const rankDark = i % 2 === 0; // a1, a3, a5, a7 are dark
    coords += `<span class="coord" style="left:5px;top:${(7 - i) * SIZE + 5}px;color:${rankDark ? "var(--vinyl-light)" : "var(--vinyl)"}">${i + 1}</span>`;
  }
  $("squares").innerHTML = coords;

  buildReview();
}

function buildReview() {
  const { names, result, totals, counts, accuracy, wasted, engine } = data;
  const full = Math.ceil(data.moves.length / 2);
  $("review-title").textContent = result.winner
    ? `${names[result.winner]} wins by ${result.reason} in ${full} moves`
    : `A draw by ${result.reason} after ${full} moves`;
  const played = new Date(`${data.played}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  $("review-sub").textContent = `Played ${played}. Every move graded by ${engine.name ?? "Stockfish"}.`;
  $("review-engine").textContent = `Engine: ${engine.name ?? "Stockfish"}, depth ${engine.depth ?? "?"}`;

  const table = $("review-table");
  const row = (cells, className = "") => {
    const tr = document.createElement("tr");
    if (className) tr.className = className;
    cells.forEach((cell, i) => {
      const td = document.createElement(i === 0 && className === "head" ? "th" : className === "head" ? "th" : "td");
      if (cell instanceof Node) td.append(cell);
      else td.textContent = cell;
      tr.append(td);
    });
    table.append(tr);
    return tr;
  };
  row(["", `${names.white} (White)`, `${names.black} (Black)`], "head");
  row(["Accuracy", `${accuracy.white}%`, `${accuracy.black}%`], "lead");
  for (const label of ORDER) {
    const name = document.createElement("span");
    name.innerHTML = badge(label);
    name.append(LABELS[label].name);
    const tr = row([name, String(counts.white[label] ?? 0), String(counts.black[label] ?? 0)]);
    SIDES.forEach((side, i) => {
      if (!counts[side][label]) tr.children[i + 1].classList.add("zero");
    });
  }
  row(["Cost", money(totals.white.cost), money(totals.black.cost)], "gap");
  row(["Thinking time", thinking(totals.white.seconds), thinking(totals.black.seconds)]);
  row(["Tokens written", totals.white.tokens.toLocaleString("en-US"), totals.black.tokens.toLocaleString("en-US")]);
  row(["Spent on blunders and misses", money(wasted.white), money(wasted.black)]);

  drawGraph();
}

function drawGraph() {
  const width = 952;
  const evalHeight = 118;
  const barTop = 136;
  const barHeight = 62;
  const n = data.moves.length;
  const step = width / n;
  const y = (chance) => evalHeight - (chance / 100) * evalHeight;
  const points = [`0,${y(data.start_white_chance)}`];
  data.moves.forEach((move, i) => points.push(`${((i + 1) * step).toFixed(1)},${y(move.white_chance).toFixed(1)}`));
  const most = Math.max(...data.moves.map((move) => move.cost));
  let svg = `<rect x="0" y="0" width="${width}" height="${evalHeight}" fill="#17264a"/>`;
  svg += `<polygon points="0,${evalHeight} ${points.join(" ")} ${width},${evalHeight}" fill="#fff"/>`;
  svg += `<line x1="0" x2="${width}" y1="${evalHeight / 2}" y2="${evalHeight / 2}" stroke="#cdbb55" stroke-dasharray="4 4"/>`;
  if (data.book_plies) {
    const x = data.book_plies * step;
    svg += `<line x1="${x}" x2="${x}" y1="0" y2="${barTop + barHeight}" stroke="#8a5a3c" stroke-width="2" stroke-dasharray="3 3"/>`;
    svg += `<text x="${x + 6}" y="16" font-size="14" fill="#8a5a3c" font-weight="700" stroke="#f9eca0" stroke-width="4" paint-order="stroke">Out of book</text>`;
  }
  const colours = { white: "#17264a", black: "#8a5a3c" };
  data.moves.forEach((move, i) => {
    const height = Math.max(1, (move.cost / most) * barHeight);
    const x = i * step + step * 0.15;
    svg += `<rect x="${x.toFixed(1)}" y="${(barTop + barHeight - height).toFixed(1)}" width="${(step * 0.7).toFixed(1)}" height="${height.toFixed(1)}" fill="${colours[move.side]}"/>`;
  });
  const dearest = [...data.moves].sort((a, b) => b.cost - a.cost).slice(0, 2).sort((a, b) => a.ply - b.ply);
  dearest.forEach((move, i) => {
    // The earlier one is labelled on its left, the later one on its right, so neither covers the other's bar.
    const left = i === 0 && dearest.length > 1;
    const x = left ? move.ply * step - 4 : (move.ply + 1) * step + 4;
    const words = `${move.number}${move.san} cost ${money(move.cost)} (${LABELS[move.label].name.toLowerCase()})`;
    svg += `<text x="${x.toFixed(1)}" y="${barTop + 15}" font-size="15" font-weight="700" fill="#17264a" text-anchor="${left ? "end" : "start"}">${words}</text>`;
  });
  svg += `<text x="${width}" y="${barTop + barHeight - 4}" font-size="14" text-anchor="end" fill="#52607d"><tspan fill="${colours.white}" font-weight="700">■</tspan> ${data.names.white}   <tspan fill="${colours.black}" font-weight="700">■</tspan> ${data.names.black}</text>`;
  $("graph-svg").innerHTML = svg;
}

// Parts drawn every frame

function marks(move) {
  const [from, to] = [move.uci.slice(0, 2), move.uci.slice(2, 4)];
  return at("sq mark", xy(from)) + at("sq mark", xy(to));
}

function kingSquare(fen, white) {
  return piecesIn(fen).find((piece) => piece.symbol === (white ? "K" : "k")).square;
}

function drawMove(event, t) {
  const move = data.moves[event.ply];
  const slide = clamp((t - event.start) / slideTime(event));
  let html = marks(move);
  if (slide < 1) {
    const moving = new Set(move.slides.map(([from]) => from));
    for (const piece of piecesIn(move.fen_before)) if (!moving.has(piece.square)) html += at("piece", xy(piece.square), art(piece.symbol));
    for (const [from, to] of move.slides) {
      const a = xy(from);
      const b = xy(to);
      const p = ease(slide);
      html += at("piece", { x: a.x + (b.x - a.x) * p, y: a.y + (b.y - a.y) * p }, art(pieceAt(move.fen_before, from)), "z-index:2");
    }
  } else {
    if (/[+#]$/.test(move.san)) html += at("sq check", xy(kingSquare(move.fen, move.side === "black")));
    for (const piece of piecesIn(move.fen)) html += at("piece", xy(piece.square), art(piece.symbol));
    const since = t - event.start - slideTime(event);
    const grow = ease(clamp(since / 0.14));
    const { x, y } = xy(move.uci.slice(2, 4));
    html += badge(move.label, `left:${x + SIZE - 30}px;top:${y - 14}px;transform:scale(${0.4 + 0.6 * grow});opacity:${grow}`);
  }
  $("layer").innerHTML = html;
  showMove(move, event);
}

function drawBlooper(event, t) {
  const move = data.moves[event.ply];
  const ghost = move.ghost;
  const since = t - event.start;
  let html = event.ply > 0 ? marks(data.moves[event.ply - 1]) : "";
  for (const piece of piecesIn(move.fen_before)) html += at("piece", xy(piece.square), art(piece.symbol));
  const a = xy(ghost.from);
  const b = xy(ghost.to);
  const p = ease(clamp((since - 0.2) / 0.6));
  if (since > 0.85) {
    html += at("sq wrong", b);
    const blocker = ghost.reason.match(/ on ([a-h][1-8])/);
    if (blocker) html += at("sq blocker", xy(blocker[1]));
    html += `<svg class="path" viewBox="0 0 720 720"><line x1="${a.x + 45}" y1="${a.y + 45}" x2="${b.x + 45}" y2="${b.y + 45}" stroke="#c2281d" stroke-width="6" stroke-dasharray="12 10" stroke-linecap="round"/></svg>`;
  }
  html += at("ghost", { x: a.x + (b.x - a.x) * p, y: a.y + (b.y - a.y) * p }, art(ghost.piece), "z-index:3");
  if (since > 0.85) {
    const stamp = ease(clamp((since - 0.85) / 0.12));
    html += at("stamp", { x: clamp(b.x - 38, 0, 554), y: b.y + 20 }, "Illegal", `opacity:${stamp};transform:rotate(-8deg) scale(${1.6 - 0.6 * stamp})`);
  }
  $("layer").innerHTML = html;
  showBlooper(move, since);
}

function drawStill(move) {
  let html = move ? marks(move) : "";
  for (const piece of piecesIn(move ? move.fen : "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR")) html += at("piece", xy(piece.square), art(piece.symbol));
  $("layer").innerHTML = html;
  $("panel").classList.add("hidden");
}

function showMove(move, event) {
  const look = LABELS[move.label];
  const panel = $("panel");
  panel.classList.remove("hidden");
  panel.style.borderTopColor = look.color;
  panel.style.background = event.key ? `color-mix(in srgb, ${look.color} 12%, #fff)` : "#fff";
  $("panel-number").textContent = `Move ${Math.floor(move.ply / 2) + 1}`;
  $("panel-who").textContent = data.names[move.side];
  $("panel-san").textContent = move.san;
  $("panel-san").classList.remove("struck");
  $("panel-label").querySelector(".badge").outerHTML = badge(move.label);
  const word = $("panel-label").querySelector(".word");
  word.textContent = look.name;
  word.style.color = look.dark ? "#8a6400" : look.color;
  $("panel").querySelector("dl").hidden = false;
  $("panel-time").textContent = thinking(move.seconds);
  $("panel-cost").textContent = money(move.cost);
  $("panel-eval").textContent = evaluation(move.eval);
  $("panel-reason").textContent = "";
}

function showBlooper(move, since) {
  const panel = $("panel");
  panel.classList.remove("hidden");
  panel.style.borderTopColor = LABELS.illegal.color;
  panel.style.background = `color-mix(in srgb, ${LABELS.illegal.color} 10%, #fff)`;
  $("panel-number").textContent = `Move ${Math.floor(move.ply / 2) + 1}`;
  $("panel-who").textContent = `${data.names[move.side]} tries`;
  $("panel-san").textContent = move.ghost.san;
  $("panel-san").classList.toggle("struck", since > 0.85);
  $("panel-label").querySelector(".badge").outerHTML = badge("illegal");
  const word = $("panel-label").querySelector(".word");
  word.textContent = since > 0.85 ? "Illegal" : "";
  word.style.color = LABELS.illegal.color;
  $("panel").querySelector("dl").hidden = true;
  const reason = move.ghost.reason;
  const sentence = /^[a-h][1-8]/.test(reason) ? reason : reason[0].toUpperCase() + reason.slice(1);
  $("panel-reason").textContent = since > 0.85 ? `${sentence}. ${data.names[move.side]} gets two more tries.` : "";
}

function drawPlayers(t, event) {
  const totals = { white: { cost: 0, seconds: 0 }, black: { cost: 0, seconds: 0 } };
  if (event.kind === "review") {
    for (const side of SIDES) Object.assign(totals[side], data.totals[side]);
  } else {
    for (const e of moveEvents) {
      if (e.start > t) break;
      const move = data.moves[e.ply];
      const part = clamp((t - e.start) / Math.max(0.05, 0.7 * (e.end - e.start)));
      totals[move.side].cost += move.cost * part;
      totals[move.side].seconds += move.seconds * part;
    }
  }
  const mover = event.kind === "move" ? data.moves[event.ply].side : null;
  for (const side of SIDES) {
    const strip = $(`strip-${side}`);
    strip.querySelector(".money").textContent = money(totals[side].cost);
    strip.querySelector(".clock").textContent = clock(totals[side].seconds);
    strip.classList.toggle("moving", side === mover && t - event.start < 0.7 * (event.end - event.start));
  }
}

function drawEval(t) {
  let before = data.start_white_chance;
  let now = before;
  let since = Infinity;
  let text = "+0.0";
  for (const e of moveEvents) {
    if (e.start > t) break;
    const landed = e.start + slideTime(e);
    if (t < landed) break;
    before = now;
    now = data.moves[e.ply].white_chance;
    text = data.moves[e.ply].eval;
    since = t - landed;
  }
  const value = before + (now - before) * ease(clamp(since / 0.35));
  $("evalfill").style.height = `${value}%`;
  const label = $("evaltext");
  label.textContent = evaluation(text, true);
  const whiteAhead = value >= 50;
  label.style.top = whiteAhead ? "auto" : "6px";
  label.style.bottom = whiteAhead ? "6px" : "auto";
  label.style.color = whiteAhead ? "#17264a" : "#fff";
}

function drawCaption(t) {
  const caption = data.captions.find((c) => c.start <= t && t < c.end);
  const element = $("caption");
  element.textContent = caption ? caption.text : "";
  element.style.opacity = caption ? Math.min(clamp((t - caption.start) / 0.2), clamp((caption.end - t) / 0.2)) : 0;
}

function renderAt(t) {
  const event = eventAt(t);
  const hook = event.kind === "hook" ? 1 - clamp((t - (event.end - 0.45)) / 0.45) : 0;
  $("hook").style.opacity = hook;
  $("hook").style.visibility = hook > 0 ? "visible" : "hidden";
  const review = clamp((t - reviewEvent.start) / 0.5);
  $("review").style.opacity = review;
  $("review").style.visibility = review > 0 ? "visible" : "hidden";

  if (event.kind === "move") drawMove(event, t);
  else if (event.kind === "blooper") drawBlooper(event, t);
  else if (event.kind === "hook") drawStill(null);
  else drawStill(data.moves[data.moves.length - 1]);
  drawPlayers(t, event);
  drawEval(t);
  drawCaption(t);
}

// Start-up: capture mode waits to be driven; otherwise it plays with a scrubber.

async function load() {
  data = await (await fetch("review.json")).json();
  const names = ["P", "N", "B", "R", "Q", "K", "bp", "bn", "bb", "br", "bq", "bk"];
  await Promise.all(names.map(async (name) => (svgs[name] = await (await fetch(`pieces/${name}.svg`)).text())));
  moveEvents = data.timeline.filter((event) => event.kind === "move");
  reviewEvent = data.timeline[data.timeline.length - 1];
  buildStatic();
  await document.fonts.ready;
  renderAt(0);
}

function preview() {
  const scrub = $("scrub");
  scrub.max = data.duration;
  let playing = true;
  let origin = performance.now();
  let t = 0;
  const fit = () => {
    const scale = Math.min(innerWidth / 1080, (innerHeight - 48) / 1080);
    $("frame").style.transform = `scale(${scale})`;
  };
  addEventListener("resize", fit);
  fit();
  $("play").addEventListener("click", () => {
    playing = !playing;
    $("play").textContent = playing ? "Pause" : "Play";
    origin = performance.now() - t * 1000;
  });
  scrub.addEventListener("input", () => {
    t = Number(scrub.value);
    origin = performance.now() - t * 1000;
    renderAt(t);
  });
  const tick = (now) => {
    if (playing) {
      t = ((now - origin) / 1000) % data.duration;
      scrub.value = t;
      renderAt(t);
    }
    $("time").textContent = `${t.toFixed(1)} s of ${data.duration.toFixed(1)} s`;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

const capture = new URLSearchParams(location.search).has("capture");
if (capture) document.body.classList.add("capture");
window.renderAt = renderAt;
window.videoReady = load().then(() => {
  if (!capture) preview();
  return data.duration;
});
