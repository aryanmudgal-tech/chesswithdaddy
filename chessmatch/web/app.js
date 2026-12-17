// Shows the game. Everything the models write is added as plain text, never as HTML.

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
const SIDES = ["white", "black"];
const $ = (id) => document.getElementById(id);

let game = null; // the latest state from the server
let moves = [];
let receivedAt = 0;
let chosen = null; // index of the move being looked at, or null to follow the game
let shown = -1; // index of the move now on the board
let lost = false;

// Board

function squarePosition(square) {
  return { left: (square.charCodeAt(0) - 97) * 12.5, top: (8 - Number(square[1])) * 12.5 };
}

function place(element, square) {
  const { left, top } = squarePosition(square);
  element.style.left = `${left}%`;
  element.style.top = `${top}%`;
  $("board").append(element);
  return element;
}

function make(tag, className) {
  const element = document.createElement(tag);
  element.className = className;
  return element;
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

function drawBoard(index) {
  const move = moves[index];
  const board = $("board");
  board.replaceChildren();

  for (let i = 0; i < 8; i++) {
    place(make("div", "label rank"), `a${i + 1}`).textContent = i + 1;
    place(make("div", "label file"), `${"abcdefgh"[i]}1`).textContent = "abcdefgh"[i];
  }

  const pieces = piecesIn(move ? move.fen : START);
  if (move) {
    place(make("div", "mark"), move.uci.slice(0, 2));
    place(make("div", "mark"), move.uci.slice(2, 4));
    if (/[+#]$/.test(move.san)) {
      const king = move.side === "white" ? "k" : "K";
      place(make("div", "mark check"), pieces.find((p) => p.symbol === king).square);
    }
  }
  for (const { symbol, square } of pieces) {
    const image = make("img", "piece");
    image.src = `/pieces/${symbol === symbol.toUpperCase() ? symbol : "b" + symbol}.svg`;
    image.alt = "";
    place(image, square);
    if (move && square === move.uci.slice(2, 4) && index === shown + 1) slide(image, move);
  }
  board.setAttribute("aria-label", move ? `Chess board after ${move.san}` : "Chess board, starting position");
  shown = index;
}

function slide(image, move) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const from = squarePosition(move.uci.slice(0, 2));
  const to = squarePosition(move.uci.slice(2, 4));
  const x = (from.left - to.left) * 8; // one square is 12.5% of the board, or 100% of the piece
  const y = (from.top - to.top) * 8;
  image.animate([{ transform: `translate(${x}%, ${y}%)` }, { transform: "none" }], { duration: 350, easing: "ease-in-out" });
}

// Clock

function dialFace() {
  const ticks = Array.from({ length: 12 }, (_, i) =>
    `<line class="tick" x1="50" y1="6" x2="50" y2="${i % 3 ? 11 : 15}" transform="rotate(${i * 30} 50 50)"/>`).join("");
  return `<svg viewBox="0 0 100 100" aria-hidden="true"><circle class="face" cx="50" cy="50" r="48"/>${ticks}
    <path class="star" d="M50 63l2 7 7 2-7 2-2 7-2-7-7-2 7-2z"/>
    <line class="hand hour" x1="50" y1="54" x2="50" y2="28" stroke-width="4.5"/>
    <line class="hand minute" x1="50" y1="56" x2="50" y2="14" stroke-width="2.5"/>
    <circle cx="50" cy="50" r="3.5" fill="#17264a"/></svg>`;
}

function clockText(seconds) {
  const s = Math.floor(seconds);
  const pad = (n) => String(n).padStart(2, "0");
  return `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
}

function drawClocks() {
  if (!game) return;
  for (const side of SIDES) {
    const dial = $(`dial-${side}`);
    const running = game.status === "playing" && game.turn === side && game.call_seconds > 0 && !lost;
    const sinceUpdate = running ? (performance.now() - receivedAt) / 1000 : 0;
    const seconds = game.seconds[side] + (game.turn === side ? game.call_seconds : 0) + sinceUpdate;
    dial.classList.toggle("running", running);
    dial.querySelector(".minute").setAttribute("transform", `rotate(${(seconds / 3600) * 360} 50 50)`);
    dial.querySelector(".hour").setAttribute("transform", `rotate(${(seconds / 43200) * 360} 50 50)`);
    dial.querySelector(".star").setAttribute("transform", `rotate(${Math.floor(seconds) * 45} 50 72)`);
    dial.querySelector("time").textContent = clockText(seconds);
    dial.querySelector("strong").textContent = game.names[side];
    dial.querySelector("span").textContent = `${side === "white" ? "White" : "Black"}, $${game.cost[side].toFixed(2)}`;
  }
}

// Words

function moveNumber(index) {
  return `${Math.floor(index / 2) + 1}${index % 2 ? "..." : "."}`;
}

function duration(seconds) {
  const s = Math.round(seconds);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

// Thinking summaries mark their headings with asterisks.
function plain(text) {
  return text.replaceAll("**", "").trim();
}

function drawHeadline() {
  const { status, names, turn, winner, reason } = game;
  let headline;
  if (status === "finished") headline = winner ? `${names[winner]} wins by ${reason}` : `Draw by ${reason}`;
  else if (status === "paused") headline = `Paused with ${names[turn]} to move`;
  else headline = `Move ${Math.floor(moves.length / 2) + 1}, ${names[turn]} to play as ${turn === "white" ? "White" : "Black"}`;
  if (lost) headline = "The game has stopped sending updates";
  $("headline").textContent = headline;
  document.title = `${headline} | Chess With Daddy`;

  const limit = game.budget === null ? "with no limit" : `of a $${game.budget.toFixed(2)} limit`;
  const parts = [`Both players think at ${game.effort} effort. $${game.spent.toFixed(2)} spent ${limit}.`];
  if (game.unpriced_calls) {
    const calls = game.unpriced_calls === 1 ? "1 interrupted call is" : `${game.unpriced_calls} interrupted calls are`;
    parts.push(`${calls} not included, so the real bill may be higher.`);
  }
  if (lost) parts.unshift("Check that play.py is still running in the terminal.");
  else if (status === "paused") parts.unshift(game.pause_reason, "Carry on with: python play.py --resume.");
  else if (game.notice) parts.unshift(game.notice);
  $("subline").textContent = parts.join(" ");
}

function drawLive() {
  const live = game.status === "playing" && !lost;
  $("live").hidden = !live;
  if (!live) return;
  $("live-title").textContent = `${game.names[game.turn]} is thinking`;
  const box = $("live-text");
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 24;
  const text = plain(game.thinking) || "Nothing to show yet. A summary appears here if the provider shares one.";
  if (box.textContent !== text) {
    box.textContent = text;
    if (atEnd) box.scrollTop = box.scrollHeight;
  }
}

function drawMove(index) {
  const move = moves[index];
  $("move").hidden = !move;
  if (!move) return;
  $("move-title").textContent = `${moveNumber(index)} ${move.san}, ${game.names[move.side]}`;
  $("move-comment").textContent = move.comment;
  $("move-facts").textContent =
    `Took ${duration(move.seconds)}, ${move.output_tokens.toLocaleString()} tokens and $${move.cost.toFixed(2)}.`;
  $("move-tries").replaceChildren(...move.bad_tries.map((attempt) => {
    const item = document.createElement("li");
    item.textContent = `Rejected: ${attempt.problem}`;
    return item;
  }));
  const thinking = $("move-thinking");
  thinking.hidden = !move.thinking;
  thinking.querySelector("p").textContent = plain(move.thinking);
}

// Scoresheet

function addToSheet(index) {
  const move = moves[index];
  const body = $("moves");
  if (move.side === "white") {
    const row = body.insertRow();
    const number = document.createElement("th");
    number.scope = "row";
    number.textContent = Math.floor(index / 2) + 1;
    row.append(number);
    row.insertCell();
    row.insertCell();
  }
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = move.san;
  if (move.bad_tries.length) {
    const note = document.createElement("small");
    note.textContent = `${move.bad_tries.length} illegal`;
    button.append(note);
  }
  button.addEventListener("click", () => choose(index));
  body.lastElementChild.cells[move.side === "white" ? 1 : 2].append(button);
}

function choose(index) {
  chosen = index >= moves.length - 1 ? null : Math.max(index, -1);
  show();
}

function show() {
  const index = chosen ?? moves.length - 1;
  if (index !== shown || !$("board").children.length) drawBoard(index);
  drawMove(index);
  $("latest").hidden = chosen === null;
  const buttons = document.querySelectorAll("#moves button");
  buttons.forEach((button, i) => {
    if (i === index) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  });
  scrollSheetTo(buttons[index]);
}

// Scrolls only the scoresheet. scrollIntoView would drag the whole page along.
function scrollSheetTo(button) {
  const sheet = document.querySelector(".sheet");
  if (!button) return;
  const row = button.getBoundingClientRect();
  const view = sheet.getBoundingClientRect();
  const head = sheet.querySelector("thead").offsetHeight;
  if (row.top < view.top + head) sheet.scrollTop -= view.top + head - row.top;
  else if (row.bottom > view.bottom) sheet.scrollTop += row.bottom - view.bottom;
}

// Updates

async function update() {
  try {
    const reply = await fetch(`/api/state?since=${moves.length}`);
    if (!reply.ok) throw new Error(`Server said ${reply.status}`);
    game = await reply.json();
    receivedAt = performance.now();
    lost = false;
    const first = !$("board").children.length;
    if (first) shown = moves.length + game.moves.length - 1; // don't animate the move already on the board
    for (const move of game.moves) {
      moves.push(move);
      addToSheet(moves.length - 1);
    }
    $("sheet-white").textContent = `White, ${game.names.white}`;
    $("sheet-black").textContent = `Black, ${game.names.black}`;
    $("result").hidden = game.status !== "finished";
    $("result").textContent = `Result ${game.score.replaceAll("1/2", "½")}`;
    if (first || game.moves.length) show();
  } catch (error) {
    lost = true;
    if (!game) {
      $("headline").textContent = "Can't reach the game";
      $("subline").textContent = "Check that play.py is still running in the terminal.";
    }
  }
  if (game) {
    drawHeadline();
    drawLive();
    drawClocks();
  }
  setTimeout(update, 1000);
}

document.addEventListener("keydown", (event) => {
  if (event.metaKey || event.ctrlKey || event.altKey || !game) return;
  const index = chosen ?? moves.length - 1;
  if (event.key === "ArrowLeft") choose(index - 1);
  else if (event.key === "ArrowRight") choose(index + 1);
  else return;
  event.preventDefault();
});
$("latest").addEventListener("click", () => choose(moves.length - 1));

for (const side of SIDES) {
  $(`dial-${side}`).innerHTML = `${dialFace()}<time></time><strong></strong><span></span>`;
}
setInterval(drawClocks, 250);
update();
