// Two interwoven ribbons form the section sign. Each lane carries a stream of
// small fragments. Sampling by distance keeps them evenly spaced around a bend.
export function startIllustration(sources) {
  const events = new AbortController();
  const byId = (id) => document.getElementById(id);
  const listen = (element, event, callback) =>
    element.addEventListener(event, callback, { signal: events.signal });
  const canvas = byId("streams"),
    tide = byId("tide"),
    diagram = byId("diagram");
  const g = canvas.getContext("2d"),
    sea = tide.getContext("2d");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let paused = reduced.matches,
    running = 0,
    elapsed = 0,
    previous = 0;
  let hover = -1,
    cursor = null,
    visible = true;
  const { sin, cos, hypot, PI } = Math;
  const mix = (a, b, t) => a + (b - a) * t;
  function random(seed) {
    let n = seed;
    return () => {
      n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
      return n / 4294967296;
    };
  }
  function bezier(a, b, c, d, t) {
    const u = 1 - t;
    return a * u * u * u + 3 * b * t * u * u + 3 * c * t * t * u + d * t * t * t;
  }
  function route(start, curves) {
    const points = [];
    let [x, y] = start,
      total = 0;
    for (const [ax, ay, bx, by, endX, endY] of curves) {
      for (let j = 0; j <= 180; j++) {
        const t = j / 180;
        const px = bezier(x, ax, bx, endX, t),
          py = bezier(y, ay, by, endY, t);
        const prev = points.at(-1);
        if (prev) total += hypot(px - prev.x, py - prev.y);
        points.push({ x: px, y: py, d: total });
      }
      x = endX;
      y = endY;
    }
    const result = [];
    let j = 0;
    for (let i = 0; i < total; i++) {
      while (points[j + 1].d < i) j++;
      const a = points[j],
        b = points[j + 1],
        t = (i - a.d) / (b.d - a.d || 1);
      const h = hypot(b.x - a.x, b.y - a.y) || 1;
      result.push({ x: mix(a.x, b.x, t), y: mix(a.y, b.y, t), dx: (b.x - a.x) / h, dy: (b.y - a.y) / h });
    }
    return result;
  }

  const arc = route(
    [475, 181],
    [
      [462, 55, 216, 49, 216, 182],
      [216, 302, 496, 285, 496, 412],
      [496, 440, 478, 465, 440, 479],
    ],
  );
  const palettes = [
    ["#024c3b", "#087059", "#00a479", "#17be89", "#53db96", "#a9e85e", "#199c7a"],
    ["#047074", "#058a92", "#00a99f", "#19beda", "#42ccec", "#70d4ec", "#147da2"],
    ["#135c96", "#347ebe", "#56b3ec", "#858be3", "#a6a2f5", "#7fd4e0", "#0e88ae"],
    ["#367732", "#64a12a", "#7fcb29", "#94dd3d", "#abed56", "#c3f680", "#41bd69"],
  ];
  const lanes = [];
  for (let i = -13; i <= 13; i++) {
    const rng = random(8421 + 379 * i);
    let at = rng() * 10;
    const marks = [];
    while (at < arc.length) {
      const size = 2 + rng() * 9 + (rng() < 0.22 ? 9 : 0);
      if (rng() > 0.035)
        marks.push({ at, size, light: rng(), offset: rng() - 0.5, blur: rng(), twist: rng() });
      at += size + 1.5 + rng() * 3;
    }
    lanes.push({ i, marks, speed: 9 + rng() * 21, phase: rng() * 6 });
  }
  const cords = [
    route([88, 112], [[80, 233, 163, 208, 238, 238]]),
    route([606, 248], [[601, 377, 531, 308, 472, 366]]),
    route([95, 515], [[103, 409, 176, 452, 242, 392]]),
  ];
  const taps = cords.map((c) => c.at(-1));
  function line(ctx, pts, from, to, offset = 0) {
    ctx.beginPath();
    for (let j = from; j <= to; j += 2) {
      const p = pts[j];
      ctx.lineTo(p.x - p.dy * offset, p.y + p.dx * offset);
    }
    ctx.stroke();
  }
  function connect(t, front) {
    cords.forEach((c, i) => {
      const s = sources[i];
      g.save();
      const strong = i === hover;
      if (openness > 0.08) {
        g.restore();
        return;
      }
      g.fillStyle = g.strokeStyle = s.color;
      if (!front) {
        g.globalAlpha = strong ? 0.98 : 0.72;
        g.lineWidth = strong ? 2.1 : 1.35;
        line(g, c, 0, c.length - 1);
        g.globalAlpha = strong ? 0.5 : 0.27;
        g.lineWidth = 0.85;
        line(g, c, 0, c.length - 1, 6);
        line(g, c, 0, c.length - 1, -6);
        g.globalAlpha = 0.95;
        for (let j = 0; j < (strong ? 8 : 4); j++) {
          const distance = (t * (strong ? 113 : 50) + j * 68 + 12) % c.length;
          const p = c[Math.floor(distance)];
          const side = strong ? 7 : 5.8;
          g.fillRect(p.x - side / 2, p.y - side / 2, side, side);
        }
      } else {
        const p = taps[i];
        g.strokeStyle = "#f2f9ed";
        g.lineWidth = 4.2;
        line(g, c, Math.floor(c.length * 0.62), c.length - 1);
        g.strokeStyle = s.color;
        g.lineWidth = 1.35;
        line(g, c, Math.floor(c.length * 0.61), c.length - 1);
        g.fillStyle = "#f2f9ed";
        g.lineWidth = 1.5;
        g.beginPath();
        g.arc(p.x, p.y, strong ? 11 : 8.5, 0, 2 * PI);
        g.fill();
        g.stroke();
        g.fillStyle = s.color;
        g.beginPath();
        g.arc(p.x, p.y, strong ? 5.5 : 4, 0, 2 * PI);
        g.fill();
      }
      g.restore();
    });
  }
  function drawHalf(side, t, back) {
    const flip = side === 1;
    g.save();
    if (flip) {
      g.translate(700, 700);
      g.scale(-1, -1);
    }
    const radius = 44;
    g.lineCap = "butt";
    for (const { i, marks, speed } of lanes) {
      const f = i / 13;
      const morph = ease(openness);
      const path = searchPaths[Math.floor((i + 13) / 9)];
      const palette =
        palettes[
          flip ? (i >= 9 ? 2 : i <= -8 ? 3 : i <= 5 ? 0 : 1) : i >= 10 ? 3 : i < -8 ? 2 : i < 0 ? 1 : 0
        ];
      for (const m of marks) {
        const position = (m.at + t * speed) % arc.length;
        const u = position / arc.length;
        if (u > 0.78 !== back) continue;
        const p = arc[Math.floor(position)],
          q = arc[Math.min(Math.floor(position) + 1, arc.length - 1)];
        const frac = position - Math.floor(position);
        const width = radius * (0.89 + 0.12 * sin(2 * PI * u + 0.7) + 0.09 * sin(5 * PI * u + 1));
        const dissolve = Math.max(0, 1 - u * 7) ** 1.65;
        const edge = Math.abs(f) ** 6;
        const chaos = edge * m.blur;
        const reach =
          f * width + sin(7 * u + f * 2 + t * 0.52) * 3 + m.offset * (0.85 + chaos * 29 + dissolve * 38);
        const amount = dissolve * 51 * m.twist + chaos * 4;
        let x = mix(p.x, q.x, frac) - p.dy * reach - p.dx * amount;
        let y = mix(p.y, q.y, frac) + p.dx * reach - p.dy * amount;
        if (morph > 0) {
          const next = path[Math.floor(u * path.length)];
          x = mix(x, flip ? 700 - next.x : next.x, morph);
          y = mix(y, flip ? 700 - next.y : next.y, morph);
        }
        let scale = 1;
        if (cursor) {
          const dx = x - (flip ? 700 - cursor.x : cursor.x),
            dy = y - (flip ? 700 - cursor.y : cursor.y);
          const strength = Math.max(0, 1 - hypot(dx, dy) / 98) ** 2;
          x += dx * 0.56 * strength;
          y += dy * 0.56 * strength;
          scale += 0.5 * strength;
        }
        const light =
          0.5 +
          0.24 * sin(u * 8 + f * 2.7 + t * 0.27) +
          0.14 * cos(3 * u + f * 4) +
          (m.light - 0.5) * 0.8 -
          (back ? 0.29 : 0);
        const idx = Math.min(5, Math.max(0, Math.floor(light * 6)));
        const highlight = hover === -1 ? 0 : (side + Math.floor((i + 13) / 4)) % 3 === hover ? 1 : -1;
        g.globalAlpha =
          (1 - morph) *
          Math.min(1, (1 - u) * 14) *
          (0.96 - 0.3 * edge) *
          (1 - dissolve * 0.63) *
          (highlight === -1 ? 0.44 : 1);
        g.strokeStyle = highlight === 1 ? sources[hover].color : palette[idx];
        g.lineWidth = (2.7 - 0.53 * edge + 0.7 * m.blur) * scale;
        const d = m.size * 0.5 * (1 - dissolve * 0.7) * scale;
        g.beginPath();
        g.moveTo(x - p.dx * d, y - p.dy * d);
        g.lineTo(x + p.dx * d, y + p.dy * d);
        g.stroke();
      }
    }
    g.restore();
  }
  // Unfold the same fragments into three search paths. The selected document
  // carries its passage on to the answer, while the other routes fall away.
  let target = 0,
    openness = 0,
    selection = 0;
  const searchPaths = [112, 350, 588].map((x) =>
    route(
      [350, 72],
      [
        [350, 165, x, 118, x, 252],
        [x, 374, 350, 316, 350, 460],
        [350, 550, 350, 546, 350, 630],
      ],
    ),
  );
  const inks = [
    ["#01543a", "#007654", "#10b97b", "#61d692", "#a0e947", "#5cb977"],
    ["#004c88", "#067dba", "#149fd8", "#4bc9f5", "#8ed8eb", "#14c9cc"],
    ["#513887", "#7054bb", "#9773e5", "#b895ef", "#999ff1", "#947edd"],
  ];
  function story(enabled, index) {
    selection = index;
    target = Number(enabled);
    highlight(-1);
    cursor = null;
    diagram.style.cursor = "";
    if (paused || reduced.matches) {
      openness = target;
      draw();
    }
  }
  function ease(t) {
    return t * t * t * (t * (t * 6 - 15) + 10);
  }
  function paintStream(side, t, progress) {
    const reversed = side === 1;
    const time = t * 1.35;
    for (const { i, marks, speed, phase } of lanes) {
      const group = Math.floor((i + 13) / 9);
      const path = searchPaths[group],
        colors = inks[group];
      const lane = (((i + 13) % 9) - 4) * 2 + side - 0.5;
      const active = group === selection;
      for (const m of marks) {
        const u = ((m.at + t * speed) % arc.length) / arc.length;
        const a = path[Math.floor(u * path.length)];
        if (!active && a.y > 409) continue;
        const sharp = active ? 1 : Math.max(0, 1 - (a.y - 240) / 168);
        const scale = 0.52 + 0.54 * sin(PI * Math.max(0, (a.y - 70) / 180)) ** 2;
        const thickness = (2.7 + 0.45 * sin(u * PI * 6 + phase)) * (active ? 1.32 : 1);
        const offset = lane * thickness * scale + sin(phase + a.y * 0.036 + time) * 1.7;
        const alpha = sharp * (active ? 0.94 : hover === group ? 0.77 : 0.52);
        let x = a.x - offset * a.dy,
          y = a.y + offset * a.dx;
        if (progress !== 1) {
          const p = arc[Math.floor(u * arc.length)];
          const fromX = p.x - p.dy * i * 3.3,
            fromY = p.y + p.dx * i * 3.3;
          x = mix(reversed ? 700 - fromX : fromX, x, progress);
          y = mix(reversed ? 700 - fromY : fromY, y, progress);
        }
        const length = m.size * 0.44;
        g.lineWidth = (active ? 2.75 : 2.1) * (0.78 + m.light * 0.22);
        g.strokeStyle = colors[Math.floor(m.light * 6)];
        g.globalAlpha = alpha * progress;
        g.beginPath();
        g.moveTo(x - length * a.dx, y - length * a.dy);
        g.lineTo(x + length * a.dx, y + length * a.dy);
        g.stroke();
      }
    }
  }
  function drawSearch(t, p) {
    g.save();
    for (let i = 0; i < 3; i++) {
      const path = searchPaths[i];
      g.globalAlpha = p * (i === selection ? 0.5 : 0.23);
      g.lineWidth = 1;
      g.strokeStyle = sources[i].color;
      for (const offset of [-33, 33])
        line(g, path, 0, i === selection ? path.length - 1 : Math.floor(path.length * 0.56), offset);
    }
    paintStream(0, t, p);
    paintStream(1, t, p);
    g.restore();
  }

  function renderSymbol(t) {
    g.clearRect(0, 0, 700, 700);
    const progress = ease(openness);
    if (progress < 1) {
      g.save();
      connect(t, false);
      drawHalf(0, t, true);
      drawHalf(1, t, true);
      drawHalf(0, t, false);
      drawHalf(1, t, false);
      connect(t, true);
      g.restore();
    }
    if (progress > 0) drawSearch(t, progress);
  }

  // A low current of the same fragments runs through the foot of the page.
  const waveRows = Array.from({ length: 29 }, (_, j) => {
    const rng = random(2026 + j * 121),
      marks = [];
    let x = -30;
    while (x < 1480) {
      const width = 2 + 7.5 * rng() ** 2;
      if (rng() > 0.12) marks.push({ x, width, y: rng(), tone: rng(), v: rng() });
      x += width + 2.3 + 4 * rng();
    }
    return { j, marks, rate: rng() * 12 + 3 };
  });
  function renderTide(t) {
    sea.clearRect(0, 0, 1440, 245);
    for (const { j, marks, rate } of waveRows) {
      const f = j / 28;
      const pal = palettes[[0, 1, 3, 2, 1, 0, 0, 3][j % 8]];
      for (const m of marks) {
        const x = ((m.x + 30 + t * rate) % 1510) - 30;
        const a = x / 1440;
        const edge = Math.abs(a - 0.48) * 2;
        const phase = sin(t * 0.22);
        const y =
          225 -
          34 * f +
          12 * sin(a * 16 + phase + f * 2.4) +
          edge * (75 * sin(a * 11 - f * 2.15 + 0.4 * phase) - 29 * f) +
          23 * cos(a * 13 + 1.8 * f + phase * 0.6) +
          3 * (m.y - 0.5) * (1 + f ** 7 * 12);
        sea.fillStyle = pal[1 + Math.floor(m.tone * 5)];
        sea.globalAlpha = (0.33 + 0.48 * edge) * (0.66 + 0.34 * m.v);
        sea.fillRect(x, y, m.width, 1.55 + m.tone);
      }
    }
  }
  function fit() {
    for (const [surface, x, y] of [
      [canvas, 700, 700],
      [tide, 1440, 245],
    ]) {
      const b = surface.getBoundingClientRect(),
        ratio = Math.min(devicePixelRatio || 1, 2);
      surface.width = Math.max(1, Math.round(b.width * ratio));
      surface.height = Math.max(1, Math.round(b.height * ratio));
      surface.getContext("2d").setTransform(surface.width / x, 0, 0, surface.height / y, 0, 0);
    }
    draw();
  }
  function draw() {
    renderSymbol(elapsed);
    renderTide(elapsed);
  }
  function frame(now) {
    if (previous === 0 || now - previous >= 1000 / 36) {
      if (previous) {
        const dt = Math.min(0.09, (now - previous) / 1000);
        elapsed += dt;
        if (target !== openness)
          openness += Math.sign(target - openness) * Math.min(Math.abs(target - openness), dt / 0.84);
      }
      previous = now;
      draw();
    }
    running = requestAnimationFrame(frame);
  }
  function sync() {
    cancelAnimationFrame(running);
    previous = 0;
    if (visible && !paused && !document.hidden && !byId("detail").open)
      running = requestAnimationFrame(frame);
    else draw();
  }
  // The paths and their pins are larger pointer targets for the same document
  // buttons. The buttons provide the keyboard and screen-reader interaction.
  const buttons = Array.from(diagram.querySelectorAll(".doc"));
  function highlight(index) {
    if (hover === index) return;
    hover = index;
    buttons.forEach((el, i) => el.classList.toggle("traced", i === index && !target));
    if (paused) draw();
  }
  function diagramPoint(event) {
    const r = canvas.getBoundingClientRect();
    return { x: (700 * (event.clientX - r.left)) / r.width, y: (700 * (event.clientY - r.top)) / r.height };
  }
  function documentAt(point) {
    if (openness || target) return -1;
    const distance = Math.max(15, (14 * 700) / canvas.clientWidth);
    return cords.findIndex((c) => {
      for (let j = c.length - 1; j >= 0; j -= 7) {
        if (hypot(point.x - c[j].x, point.y - c[j].y) < distance) return true;
      }
      return false;
    });
  }
  listen(diagram, "pointermove", (ev) => {
    if (ev.pointerType === "touch" || ev.target.closest("button,a")) return;
    const point = diagramPoint(ev);
    const index = documentAt(point);
    diagram.style.cursor = index >= 0 ? "pointer" : "";
    highlight(index);
    if (!paused) cursor = index < 0 ? point : null;
  });
  listen(diagram, "click", (ev) => {
    if (ev.target.closest("button,a")) return;
    const index = documentAt(diagramPoint(ev));
    if (index >= 0) buttons[index].click();
  });
  listen(diagram, "pointerleave", () => {
    cursor = null;
    highlight(-1);
  });
  buttons.forEach((el, i) => {
    listen(el, "pointerenter", () => {
      cursor = null;
      highlight(i);
    });
    listen(el, "focus", () => highlight(i));
    listen(el, "pointerleave", () => highlight(-1));
    listen(el, "blur", () => highlight(-1));
  });
  function setPause(value) {
    paused = value;
    cursor = null;
    openness = target;
    sync();
  }
  listen(document, "visibilitychange", sync);
  const resize = new ResizeObserver(fit);
  resize.observe(diagram);
  resize.observe(tide);
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  });
  observer.observe(byId("landing"));
  fit();
  sync();
  return {
    sync,
    story,
    setPause,
    get paused() {
      return paused;
    },
    destroy() {
      events.abort();
      resize.disconnect();
      observer.disconnect();
      cancelAnimationFrame(running);
    },
  };
}
