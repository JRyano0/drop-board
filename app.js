// Draws the board from data.json. All times are shown in Irish time.
{
  const KINDS = { secret_lair: "Secret Lair", sealed: "Sealed product", event: "Events", store: "Store exclusives" };
  const SHOPS = [
    ["Secret Lair EU store", "https://secretlair.wizards.com/eu/en", "Ships to Ireland, priced in euro"],
    ["Candy Cards", "https://candycards.eu/", "Dublin"],
    ["Phoenix TCG", "https://phoenixtcg.eu/", "Dublin, online"],
    ["Dragon's Hoard", "https://dragonshoard.ie/collections/magic-the-gathering", "Drogheda, online"],
    ["Underworld Gaming", "https://underworldgaming.ie/", "Tallaght"],
    ["Paper Dealer", "https://www.paperdealer.eu/collections/tcg-pre-orders", "Slovenia, ships across the EU"],
    ["Games Island", "https://games-island.eu/", "Germany, check the shipping cost first"],
    ["Bazaar of Magic", "https://www.bazaarofmagic.eu/en-WW", "Netherlands, shipping to Ireland can be dear"],
  ];
  const FLAVOUR = {
    secret_lair: ["The queue remembers who came early.", "Some doors open only once, and never for long.", "Whisper the hour, not the price."],
    sealed: ["Every box hums a little before it is opened.", "The tide brings new cards to every shore.", "One more pack, said no one, truthfully."],
    event: ["Bring a deck, a pen and a friend who owes you a rematch.", "The mountain shakes. Round one begins.", "Shuffle up. The rest is thunder."],
    store: ["Not every treasure ships. Some must be hunted.", "Deep in the woods, a shopkeeper unlocks the good cabinet.", "Roots run deep where regulars gather."],
  };
  const PATHS = {
    secret_lair: "M25.5 8.5a12.5 12.5 0 1 0 5.8 17.3A10.6 10.6 0 0 1 25.5 8.500zM27 15l1 2.600 2.600 1-2.600 1-1 2.600-1-2.600-2.600-1 2.600-1z",
    sealed: "M7 23c3.500 0 3.800-9.500 12-11 5.500-1 9.300 2.300 9.300 6-2-2.300-5.700-2-6.300.800-.7 3.200 3.500 5.200 11 4.200v2.500c-9 3.500-13-1-16-1-3.500 0-4 2.500-10 2.500zM8 29c4 1.500 6-1 9.500-1s6 3 13.500 1c-3 3.500-8 4.500-11.500 4.500S11 32.500 8 29z",
    event: "M23.500 6 10.500 22.500h7.300L14.500 34 29.500 16.800h-7.800z",
    store: "M31.500 8.500C18 8 9 13.500 9.500 23.300c.1 1.900.6 3.400 1.400 4.600L8 32.500l2.400 1.300 2.800-4.200c9.800 2.700 18.600-4.300 18.300-21.100zM13.600 26c2.600-5 6.500-8.700 11.600-11.300-4 3.500-7 7.300-9.300 12z",
    all: "m20 7 3.200 8.600 9.200.4-7.200 5.700 2.500 8.800L20 25.400l-7.700 5.100 2.500-8.800L7.600 16l9.200-.4z",
  };
  const HOUR = 36e5, DAY = 24 * HOUR;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const link = (url, inner, attrs = "") => (/^https:\/\//.test(url) ? `<a href="${esc(url)}" rel="noopener" ${attrs}>${inner}</a>` : inner);
  const format = (options) => { const f = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Dublin", ...options }); return (t) => f.format(t); };
  const day = (t) => format({ weekday: "short", day: "numeric", month: "short", year: "numeric" })(t).replace(",", "");
  const clock = format({ hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const irishDay = format({ year: "numeric", month: "2-digit", day: "2-digit" });
  const daysTo = (t) => { const n = (x) => { const [d, m, y] = irishDay(x).split("/"); return Date.UTC(y, m - 1, d); }; return Math.round((n(t) - n(Date.now())) / DAY); };
  const orb = (kind) => `<svg class="orb ${kind}" viewBox="0 0 40 40" aria-hidden="true"><circle class="stone" cx="20" cy="20" r="19"/><path fill-rule="evenodd" d="${PATHS[kind]}"/></svg>`;
  const number = (text) => [...text].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) % 9973, 7);
  const source = (url) => {
    const host = new URL(url).hostname.replace(/^www\./, "");
    if (host === "bsky.app") return "official Bluesky post";
    return host === "secretlair.wizards.com" ? "Secret Lair store" : host.endsWith(".wizards.com") ? "Wizards of the Coast" : host;
  };

  // How long a drop with no known end stays "open now": a sale for a day, a release for a week.
  const state = (d) => {
    const now = Date.now(), end = d.end ?? d.start + (d.allDay ? 7 * DAY : DAY);
    return now < d.start ? "coming" : now < end ? "open" : "past";
  };

  const rules = (d, now) => {
    const left = daysTo(d.start), short = d.end && d.end - d.start <= 3 * DAY, ends = d.end && `${day(d.end)}, ${clock(d.end)}`;
    if (d.soldOut) return "<b>Sold out.</b>";
    if (now === "past") return d.end ? `<b>Closed</b> ${day(d.end)}.` : "<b>Released.</b>";
    if (now === "open") {
      if (short) return `<b>Flash.</b> Every order is filled until ${ends}.`;
      return d.end ? `<b>Haste.</b> Ends ${ends}.` : d.allDay ? "<b>Out now.</b>" : "<b>Haste.</b> On sale while supplies last.";
    }
    const wait = left > 0 ? `<b>Suspend ${left}</b> <i>(${left} day${left === 1 ? "" : "s"} to go.)</i>` : "<b>Last counter.</b> It arrives today.";
    return short ? `${wait}<br>Every order placed by ${ends} is filled.` : wait;
  };

  const card = (d) => {
    const now = state(d), left = daysTo(d.start), n = number(d.id);
    const shops = d.buy?.length ? d.buy : d.type === "secret_lair" && now !== "past" ? [SHOPS[0]] : [];
    const verb = now === "coming" && d.type !== "secret_lair" ? "Pre-order" : "Buy";
    const links = d.soldOut ? [] : shops.map(([name, url]) => link(url, `<b>${verb}</b> ${esc(name)}`, 'class="buy"'));
    if (d.type === "event" && now === "coming" && !shops.length) links.push(link("https://locator.wizards.com", "<b>Find</b> a local game store", 'class="buy"'));
    if (d.type === "sealed" && now === "coming" && !shops.length) links.push("No pre-orders found yet.");
    if (d.url) links.push(link(d.url, `Source: ${esc(source(d.url))}`));
    const count = d.soldOut || now === "past" ? "Gone" : now === "open" ? "Now" : left > 0 ? `${left}d` : "Today";
    return `<li class="card ${d.type} ${now}${d.soldOut ? " sold" : ""}"><article>
      <header><h3>${link(d.url, esc(d.title))}</h3>${orb(d.type)}</header>
      <div class="art"><img src="land/${d.type}-${n % 5}.svg" alt=""></div>
      <p class="type"><span>${KINDS[d.type]}</span><span class="rarity official">Official</span></p>
      <div class="text"><p class="when">${day(d.start)}${d.allDay ? "" : `, ${clock(d.start)}${d.timeKnown === false ? " <small>(usual time)</small>" : ""}`}</p>
        <p class="rules">${rules(d, now)}</p>
        <ul class="links">${links.map((item) => `<li>${item}</li>`).join("")}</ul>
        <p class="flavour">${esc(d.notes || FLAVOUR[d.type][n % 3])}</p></div>
      <p class="count" aria-hidden="true">${count}</p></article></li>`;
  };

  let data, target = 0;
  const draw = () => {
    const hash = location.hash.slice(1).replace("-", "_"), chosen = KINDS[hash] ? hash : "all";
    const shown = data.drops.filter((d) => !d.hidden && (chosen === "all" || d.type === chosen));
    const group = (name) => shown.filter((d) => state(d) === name);
    const coming = group("coming"), open = group("open"), past = group("past").reverse(), next = coming[0];
    const scene = next?.type ?? (chosen === "all" ? "secret_lair" : chosen);
    $("hero").className = `hero ${scene}`;
    $("scene").src = `land/${scene}-hero.svg`;
    $("hero-kind").textContent = next ? `Next: ${KINDS[next.type]}` : "";
    $("hero-title").textContent = next ? next.title : "The board is quiet";
    $("hero-title").classList.toggle("long", (next?.title.length ?? 0) > 34);
    $("hero-when").textContent = !next ? "No dated drops here yet." : `${day(next.start)}${next.allDay ? "" : `, ${clock(next.start)} Irish time${next.timeKnown === false ? " (usual time, not confirmed)" : ""}`}`;
    target = next?.start ?? 0;
    $("countdown").hidden = !next;
    $("colours").innerHTML = Object.entries({ all: "Everything", ...KINDS }).map(([kind, name]) =>
      `<a href="#${kind.replace("_", "-")}" ${kind === chosen ? 'aria-current="true"' : ""}>${orb(kind)}<span>${name}</span></a>`).join("");
    $("open").hidden = !open.length;
    $("open-cards").innerHTML = open.map(card).join("");
    $("coming-cards").innerHTML = coming.map(card).join("") ||
      `<li class="back"><div>${orb(chosen)}<p><b>Still face down</b>Nothing is dated here yet. This card flips when Wizards announces one.</p></div></li>`;
    $("past").hidden = !past.length;
    $("past-count").textContent = `past 45 days (${past.length})`;
    $("past-cards").innerHTML = past.map(card).join("");
    tilt();
  };

  const tilt = () => {
    if (calm || !matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    for (const el of document.querySelectorAll(".card")) {
      const face = el.firstElementChild;
      el.onpointermove = (event) => {
        const box = el.getBoundingClientRect(), x = (event.clientX - box.left) / box.width, y = (event.clientY - box.top) / box.height;
        face.style.transform = `rotateY(${(x - 0.5) * 16}deg) rotateX(${(0.5 - y) * 12}deg) translateZ(12px)`;
        el.style.setProperty("--mx", `${x * 100}%`);
        el.style.setProperty("--my", `${y * 100}%`);
      };
      el.onpointerleave = () => { face.style.transform = ""; };
    }
  };

  const tick = () => {
    if (!target) return;
    const left = Math.floor((target - Date.now()) / 1000);
    if (left < 0) return draw();
    const values = [left / 86400, (left / 3600) % 24, (left / 60) % 60, left % 60];
    [...$("countdown").querySelectorAll("b")].forEach((cell, i) => { cell.textContent = Math.floor(values[i]); });
  };

  const sparks = () => {
    const canvas = $("embers"), ctx = canvas.getContext("2d");
    let width, height;
    const size = () => { width = canvas.width = canvas.clientWidth; height = canvas.height = canvas.clientHeight; };
    const spark = (y) => ({ x: Math.random() * width, y, r: 0.7 + Math.random() * 2.1, speed: 0.25 + Math.random() * 0.9, sway: Math.random() * 6.3 });
    size();
    addEventListener("resize", size);
    const all = Array.from({ length: Math.min(70, Math.round(width / 16)) }, () => spark(Math.random() * height));
    const step = (time) => {
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = getComputedStyle(canvas).getPropertyValue("--glow") || "#fff";
      all.forEach((s, i) => {
        s.y -= s.speed;
        s.x += Math.sin(time / 1400 + s.sway) * 0.35;
        if (s.y < -5) all[i] = spark(height + 5);
        ctx.globalAlpha = Math.max(0, Math.min(0.9, s.y / height)) * (0.55 + 0.45 * Math.sin(time / 300 + s.sway));
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, 7);
        ctx.fill();
      });
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };

  const start = async () => {
    try {
      data = await (await fetch("data.json", { cache: "no-cache" })).json();
    } catch {
      $("hero-title").textContent = "The board could not load";
      $("hero-when").textContent = "Reload the page to try again.";
      return;
    }
    for (const d of data.drops) { d.start = Date.parse(d.start); d.end = d.end ? Date.parse(d.end) : null; }
    const checked = Date.parse(data.checked);
    $("checked").textContent = `Updated ${day(checked)}, ${clock(checked)}`;
    $("late").hidden = Date.now() - checked < 13 * HOUR;
    $("posts").innerHTML = data.posts.map((p) => `<li><time>${day(Date.parse(p.at))}</time>${link(p.url, esc(p.text.length > 110 ? `${p.text.slice(0, 109)}…` : p.text))}</li>`).join("");
    $("scry").hidden = !data.posts.length;
    $("shops").innerHTML = SHOPS.map(([name, url, where]) => `<li>${link(url, esc(name))} <span>${esc(where)}</span></li>`).join("");
    draw();
    tick();
    setInterval(tick, 1000);
    addEventListener("hashchange", draw);
    if (!calm) sparks();
  };
  start();
}
