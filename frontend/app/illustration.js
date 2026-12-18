import { sourceFor } from "./sources";
import { mix } from "./landing/motion";

// Two sets of engraved lines recall the fine printing on banknotes. Rasterise
// once per viewport and move the two layers without redrawing the curves.
function engrave(surface) {
  const { sin, cos, PI } = Math;
  let previousWidth, previousHeight;
  function paint() {
    const w = surface.clientWidth,
      h = surface.clientHeight;
    if (!w || !h || (w === previousWidth && h === previousHeight)) return;
    previousWidth = w;
    previousHeight = h;
    // Overscan both layers so the drift and scroll never reveal their edges.
    const mx = Math.ceil(w * 0.04),
      my = Math.ceil(h * 0.12);
    const width = w + 2 * mx,
      height = h + 2 * my;
    const resolution = Math.min(devicePixelRatio || 1, 2, Math.sqrt(6000000 / (width * height)));
    [...surface.children].forEach((canvas, j) => {
      canvas.style.cssText = `left:${-mx}px;top:${-my}px;width:${width}px;height:${height}px`;
      canvas.width = Math.round(width * resolution);
      canvas.height = Math.round(height * resolution);
      const pen = canvas.getContext("2d");
      pen.setTransform(resolution, 0, 0, resolution, mx * resolution, my * resolution);
      const ink = pen.createLinearGradient(0, 0, w, h * 0.6);
      ink.addColorStop(0, "#569e78");
      ink.addColorStop(0.48, "#7fba74");
      ink.addColorStop(1, "#459a97");
      pen.strokeStyle = ink;
      const side = j ? 1 : -1;
      for (let i = 1; i < 51; i++) {
        const t = i / 51;
        const x = 821 + 1.12 * ((j ? 310 : -274) + side * 238 * t),
          y = 513 + 0.88 * side * (109 - t * 300);
        const a = 1.12 * (720 + t * 405),
          b = 0.88 * (490 + t * 105);
        const points = Array.from({ length: 64 }, (_, k) => {
          const u = (2 * PI * k) / 64;
          const radius =
            1 +
            0.212 * sin(u * 2 + 0.71 + j) +
            0.091 * cos(u * 4 + 2.7 * t + 0.51 * j) +
            0.018 * cos(u * 6 - 4.1 * t);
          return [((x + a * cos(u) * radius) * w) / 1600, ((y + b * sin(u) * radius) * h) / 1000];
        });
        // Joining at the midpoints keeps adjacent sections tangent.
        pen.globalAlpha = 0.33 * sin(t * PI);
        pen.beginPath();
        let [px, py] = points.at(-1);
        pen.moveTo((px + points[0][0]) / 2, (py + points[0][1]) / 2);
        for (let k = 0; k < points.length; k++) {
          [px, py] = points[k];
          const [x, y] = points[(k + 1) % points.length];
          pen.quadraticCurveTo(px, py, (px + x) / 2, (py + y) / 2);
        }
        pen.closePath();
        pen.stroke();
      }
    });
  }
  const resize = new ResizeObserver(paint);
  resize.observe(surface);
  paint();
  return resize;
}

// Two interwoven ribbons form the section sign. Each lane carries a stream of
// small fragments. Sampling by distance keeps them evenly spaced around a bend.
export function startIllustration(root, examples) {
  const events = new AbortController();
  const listen = (target, type, listener) =>
    target.addEventListener(type, listener, { signal: events.signal });
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const engraving = engrave(root.querySelector("#engraving .print"));
  const diagram = root.querySelector("#diagram");
  const buttons = [...diagram.querySelectorAll(".doc")];
  const sources = examples.map((item) => sourceFor(item.key));
  const canvas = diagram.querySelector("#streams"),
    g = canvas.getContext("2d");
  let running = 0,
    elapsed = 0,
    previous = 0;
  let hover = -1,
    selected = -1,
    cursor = null,
    visible = true;
  const { sin, cos, hypot, PI } = Math;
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
    lanes.push({ i, marks, speed: 9 + rng() * 21 });
  }
  const cords = examples.map(({ x, y, curve }) => route([x, y], [curve]));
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
      const strong = i === (hover < 0 ? selected : hover);
      g.fillStyle = g.strokeStyle = s.color;
      if (!front) {
        g.globalAlpha = strong ? 0.98 : 0.63;
        g.lineWidth = strong ? 2.1 : 1.35;
        line(g, c, 0, c.length - 1);
        g.globalAlpha = strong ? 0.5 : 0.27;
        g.lineWidth = 0.85;
        line(g, c, 0, c.length - 1, 6);
        line(g, c, 0, c.length - 1, -6);
        g.globalAlpha = 0.95;
        for (let j = 0; j < (strong ? 4 : 2); j++) {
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
      const palette =
        palettes[
          flip ? (i >= 9 ? 2 : i <= -8 ? 3 : i <= 5 ? 0 : 1) : i >= 10 ? 3 : i < -8 ? 2 : i < 0 ? 1 : 0
        ];
      const traced = hover < 0 ? selected : hover;
      const match = traced === -1 || (side + Math.floor((i + 13) / 4)) % sources.length === traced;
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
        g.globalAlpha =
          Math.min(1, (1 - u) * 14) * (0.96 - 0.3 * edge) * (1 - dissolve * 0.63) * (match ? 1 : 0.52);
        g.strokeStyle = match && traced !== -1 ? sources[traced].color : palette[idx];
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

  function draw() {
    g.clearRect(0, 0, 700, 700);
    connect(elapsed, false);
    drawHalf(0, elapsed, true);
    drawHalf(1, elapsed, true);
    drawHalf(0, elapsed, false);
    drawHalf(1, elapsed, false);
    connect(elapsed, true);
  }
  function fit() {
    const b = canvas.getBoundingClientRect(),
      ratio = Math.min(devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(b.width * ratio));
    const height = Math.max(1, Math.round(b.height * ratio));
    // Resizing clears the bitmap, even when the new size is identical.
    if (canvas.width === width && canvas.height === height) return;
    canvas.width = width;
    canvas.height = height;
    g.setTransform(width / 700, 0, 0, height / 700, 0, 0);
    draw();
  }
  function frame(now) {
    if (previous === 0 || now - previous >= 1000 / 36) {
      if (previous) elapsed += Math.min(0.09, (now - previous) / 1000);
      previous = now;
      draw();
    }
    running = requestAnimationFrame(frame);
  }
  function sync() {
    if (events.signal.aborted) return;
    cancelAnimationFrame(running);
    previous = 0;
    if (visible && !reduce.matches && !document.hidden) running = requestAnimationFrame(frame);
    else if (visible) draw();
  }
  function highlight(index) {
    if (hover === index) return;
    hover = index;
    buttons.forEach((el, i) => el.classList.toggle("traced", i === index));
    if (reduce.matches) draw();
  }
  function select(index) {
    selected = index;
    highlight(-1);
    cursor = null;
    if (reduce.matches) draw();
  }
  function diagramPoint(event) {
    const r = canvas.getBoundingClientRect();
    return { x: (700 * (event.clientX - r.left)) / r.width, y: (700 * (event.clientY - r.top)) / r.height };
  }
  function documentAt(point) {
    const distance = Math.max(15, (14 * 700) / canvas.clientWidth);
    return cords.findIndex((c) => {
      for (let j = c.length - 1; j >= 0; j -= 7) {
        if (hypot(point.x - c[j].x, point.y - c[j].y) < distance) return true;
      }
      return false;
    });
  }
  listen(diagram, "pointermove", (ev) => {
    if (ev.pointerType === "touch" || ev.target.closest("button")) return;
    const point = diagramPoint(ev);
    const index = documentAt(point);
    diagram.style.cursor = index >= 0 ? "pointer" : "";
    highlight(index);
    if (!reduce.matches) cursor = index < 0 ? point : null;
  });
  listen(diagram, "click", (ev) => {
    if (ev.target.closest("button")) return;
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
  listen(document, "visibilitychange", sync);
  listen(reduce, "change", () => {
    cursor = null;
    sync();
  });
  const resize = new ResizeObserver(fit);
  resize.observe(diagram);
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  });
  visibility.observe(diagram);
  fit();
  sync();
  return {
    select,
    destroy() {
      events.abort();
      visibility.disconnect();
      resize.disconnect();
      engraving.disconnect();
      cancelAnimationFrame(running);
    },
  };
}
