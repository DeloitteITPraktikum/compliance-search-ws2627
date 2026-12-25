import { catalog, sourceFor, sourceName } from "../sources";
import { citationsFor, example } from "./example";
import { clamp, ease, mix } from "./motion";

/* Folded sheets stay in a fixed document field as the camera moves. Only
   the two cited sources leave their positions and turn towards the reader. */
export function createSearchField(canvas) {
  const g = canvas.getContext("2d");
  const { min, max, sin, cos, hypot, PI } = Math;
  const along = (a, b, t) => [mix(a[0], b[0], t), mix(a[1], b[1], t)];

  let matches;
  const others = catalog.filter((source) => !example.citations.some((paper) => paper.doc === source.key));
  const ink = "#0c392e";
  const face = ' RegSans,"Avenir Next","Helvetica Neue",Arial,sans-serif';
  let W = 0,
    H = 0,
    dpr = 1,
    compact = false,
    stacked = false,
    copy;
  // The flat field and the projected search share one position and button size.
  let entry;
  const lensReady = 0.194;
  let seed = 41421;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const cloud = Array.from({ length: 220 }, (_, j) => ({
    f: random() * 34 - 8,
    l: random() * 31 - 19,
    u: random() * 11 - 5,
    w: 0.72 + random() * 1.14,
    tilt: (random() - 0.5) * 0.84,
    color: catalog[j % catalog.length].color,
    tail: 0.37 + random() * 0.48,
  }));
  function path(points) {
    g.beginPath();
    for (const pt of points) g.lineTo(pt[0], pt[1]);
  }
  function poly(points, fill, edge, width = 1) {
    path(points);
    g.closePath();
    if (fill) {
      g.fillStyle = fill;
      g.fill();
    }
    if (edge) {
      g.lineWidth = width;
      g.strokeStyle = edge;
      g.stroke();
    }
  }
  function line(a, b, tone, width = 1) {
    g.strokeStyle = tone;
    g.lineWidth = width;
    g.beginPath();
    g.moveTo(a[0], a[1]);
    g.lineTo(b[0], b[1]);
    g.stroke();
  }
  function label(msg, x, y, px, weight = 500, color = ink) {
    g.fillStyle = color;
    g.font = weight + " " + px + "px" + face;
    g.fillText(msg, x, y);
  }
  function resize(w, h, r, language) {
    matches = citationsFor(language).map((citation) => ({
      ...citation,
      source: sourceFor(citation.doc),
    }));
    W = max(0, w);
    H = max(0, h);
    dpr = r || 1;
    compact = W <= 640 || W < H;
    const bw = max(1, Math.round(W * dpr)),
      bh = max(1, Math.round(H * dpr));
    if (canvas.width !== bw) canvas.width = bw;
    if (canvas.height !== bh) canvas.height = bh;
    stacked = W < 620 || W < H * 1.38 || (W < 760 && H >= 415);
    if (W && H) copy = matches.map((p, i) => bodyLayout(p, endSize(i)));
    entry = { x: (compact ? 0.78 : 0.69) * W, y: 0.46 * H, size: compact ? 44 : 50 };
    return entry;
  }

  // Perspective is shared by the ruled floor and all the floating sheets.
  function camera(t, align, drift) {
    // The grid tips into the document field while the flat button is still in front.
    const arrival = ease(-0.125, 0, t);
    const turn = ease(0.02, 0.52, t),
      yaw = mix(compact ? 0.7 : 0.24, compact ? 0.92 : 0.57, turn);
    const alpha = mix(yaw * arrival, PI * 0.5, align);
    const widePitch = mix(0.6, 0.37, ease(1.0, 2.1, W / H));
    const pitch = mix(0.92, compact ? 0.56 : widePitch, arrival);
    const beta = mix(pitch, 0.5, align);
    const ca = cos(alpha),
      sa = sin(alpha),
      cb = cos(beta),
      sb = sin(beta);
    const focus = 5.1 + 2 * align,
      dist = mix(17, 11, align);
    const scale = compact ? min(W / 9.9, H / 11.8) : min(W / 19.4, H / 7.8);
    const zoom = scale * (1 + 0.37 * align);
    let tx = 0,
      ty = 0;
    function project(f, l, u) {
      const x = (f - focus) * ca + l * sa,
        z = (f - focus) * sa - l * ca;
      const den = dist + z * cb - u * sb,
        k = (zoom * dist) / max(0.6, den);
      return [tx + x * k, ty - (z * sb + u * cb) * k, k, den];
    }
    const a = project(0, 0, 0),
      b = project(10, 0, 0);
    const pan = ease(0, 0.29, t);
    const rail = min(W, H * 2.6);
    const ax = mix(entry.x, compact ? W * 0.16 : W * 0.5 - 0.295 * rail, pan);
    const ay = mix(entry.y, (compact ? 0.525 : 0.605) * H, pan);
    const track = ease(0.51, 0.68, t);
    const px = W * 0.5 + (compact ? W * 0.263 : rail * 0.155) * (1 - align);
    const py = H * (mix(compact ? 0.438 : 0.421, compact ? 0.487 : 0.438, align) + 0.63 * drift);
    tx = mix(ax - a[0], px - b[0], track);
    ty = mix(ay - a[1], py - b[1], track);
    return { project, scale, ca };
  }

  function grid(view, t, fade) {
    const project = view.project;
    function rule(a, b, color, weight) {
      let x = project(...a),
        y = project(...b);
      if (x[3] < 2 && y[3] < 2) return;
      if (x[3] < 2 || y[3] < 2) {
        const q = (2 - x[3]) / (y[3] - x[3]);
        const p = project(mix(a[0], b[0], q), mix(a[1], b[1], q), a[2]);
        if (x[3] < 2) x = p;
        else y = p;
      }
      line(x, y, color, weight);
    }
    g.save();
    g.globalAlpha = fade;
    const stepSize = compact ? 1.33 : 1.04;
    const base = mix(-0.36, -1.62, ease(0, 0.33, t));
    for (let i = -22; i <= 38; i++) {
      const n = i * stepSize;
      const tone = i === 0 ? "#37775e8c" : i % 4 === 0 ? "#57937559" : "#71a48d40";
      rule([n, -24, base], [n, 22, base], tone, 0.72);
      if (i <= 22) rule([-12, n, base], [45, n, base], tone, 0.72);
    }
    g.restore();
  }

  // Dim distant sheets as they pass behind either connection.
  function clearance(x, y, origin, targets) {
    const dx = x - origin[0],
      dy = y - origin[1];
    let nearest = Infinity;
    for (const target of targets) {
      const vx = target.x - origin[0],
        vy = target.y - origin[1];
      const u = clamp((dx * vx + dy * vy) / max(1, vx * vx + vy * vy));
      nearest = min(nearest, hypot(dx - u * vx, dy - u * vy));
    }
    return nearest;
  }

  // Faraway sheets are painted in depth order. Their sizes and tilt follow
  // the camera, with atmospheric fade near both clipping planes.
  function gallery(view, t, align, fade, origin, layout) {
    const visible = [];
    for (const page of cloud) {
      const [x, y, k, depth] = view.project(page.f, page.l, page.u);
      const w = k * page.w;
      if (depth < 3 || x < -w || x > W + w || y < -w || y > H + w) continue;
      const near = ease(0.019, 0.193, clearance(x, y, origin, layout) / H);
      const a = ease(0.15, 0.8, k / view.scale) * (1 - ease(1.05, 2.1, k / view.scale));
      const alpha = fade * a * (0.065 + 0.44 * near) * ease(-0.035, 0.15, t + page.tail * 0.08);
      if (alpha > 0.025) visible.push({ page, x, y, w, k, alpha });
    }
    visible.sort((a, b) => a.k - b.k);
    for (const { page, x, y, w, alpha } of visible) {
      const h = w * 0.59;
      g.save();
      g.globalAlpha = alpha;
      g.translate(x, y);
      const tilt = (0.27 + page.tilt) * view.ca + page.tilt * 0.24;
      g.transform(
        0.86 + 0.13 * align,
        -tilt * 0.73,
        -0.29 * view.ca + page.tilt * 0.36,
        0.8 + 0.1 * align,
        0,
        0,
      );
      g.translate(-w / 2, -h / 2);
      g.fillStyle = "#42645226";
      g.fillRect(w * 0.03, h * 0.08, w, h);
      g.fillStyle = "#ffffff";
      g.fillRect(0, 0, w, h);
      g.strokeStyle = "#7fa78e";
      g.lineWidth = 0.72;
      g.strokeRect(0, 0, w, h);
      g.fillStyle = page.color;
      g.fillRect(w * 0.1, h * 0.14, w * 0.28, h * 0.093);
      g.fillStyle = "#a1b9a9";
      for (let j = 0; j < 4; j++)
        g.fillRect(w * 0.1, h * (0.36 + j * 0.14), w * (j === 3 ? page.tail : 0.79), max(0.55, h * 0.036));
      g.restore();
    }
  }

  function vignette() {
    g.save();
    g.globalCompositeOperation = "destination-out";
    const y = g.createLinearGradient(0, 0, 0, H);
    y.addColorStop(0, "#000");
    y.addColorStop(0.21, "#0000");
    y.addColorStop(0.75, "#0000");
    y.addColorStop(1, "#000");
    g.fillStyle = y;
    g.fillRect(0, 0, W, H * 0.21);
    g.fillRect(0, H * 0.75, W, H * 0.25);
    const x = g.createLinearGradient(0, 0, W, 0);
    x.addColorStop(0, "#000");
    x.addColorStop(0.12, "#0000");
    x.addColorStop(0.88, "#0000");
    x.addColorStop(1, "#000");
    g.fillStyle = x;
    g.fillRect(0, 0, W * 0.12, H);
    g.fillRect(W * 0.88, 0, W * 0.12, H);
    g.restore();
  }

  const positions = [
    [0.5, -4.9, 1.53],
    [4.45, -8.1, -0.38],
    [4.24, 2.1, -1.47],
    [7.8, 5.1, 0.2],
    [15.1, -4.5, -1],
    [14.2, 2.2, 2.48],
    [9.6, -6.6, -3.3],
    [15.7, 7, -1.8],
  ];
  const anchors = [
    [12.36, -1.16, 1.56],
    [11.68, 3.99, -1.98],
  ];
  function endSize(i) {
    const w = stacked ? min(W * 0.894, H * 1.14, 605) : min(W * 0.424, H * 1.69, 700);
    const h = stacked ? min(H * 0.428, w * 0.52) : min(H * 0.69, w * 0.54);
    const offset = stacked ? min(H * 0.232, h * 0.6) : w * 0.552;
    const side = i ? 1 : -1;
    return { w, h, x: W * 0.5 + (stacked ? 0 : side * offset), y: H * 0.48 + (stacked ? side * offset : 0) };
  }
  function paperLayout(index, view, t) {
    const point = view.project(...anchors[index]);
    const end = endSize(index);
    const unfold = ease(0.525, 0.804, t);
    const size = compact ? W * 0.583 : clamp(273, W * 0.264, W * 0.355);
    const startWidth = min(size, H * 0.61, end.w);
    const w = mix(startWidth, end.w, unfold);
    const h = mix(startWidth * 0.48, end.h, unfold);
    // Open the horizontal gap before the two documents settle into one row.
    const spread = ease(0.499, 0.716, t),
      rise = stacked ? spread : ease(0.61, 0.8, t);
    const x = compact
      ? W * (index ? 0.637 : 0.553)
      : clamp(point[0], startWidth * 0.5 + W * 0.061, W * 0.941 - startWidth * 0.5);
    const y = H * (index ? 0.73 : 0.24);
    const tilt = (index ? 1 : -1) * 0.1 * (1 - ease(0.49, 0.748, t));
    return { x: mix(x, end.x, spread), y: mix(y, end.y, rise), w, h, tilt };
  }
  // Draw a 320 × 160 sheet with a 48 px margin just once. Repeating the
  // blur each frame is expensive when the browser draws the canvas in software.
  const shade = document.createElement("canvas");
  shade.width = 416;
  shade.height = 256;
  const stamp = shade.getContext("2d");
  stamp.fillStyle = "#133c2d33";
  stamp.shadowColor = "#133c2dbd";
  stamp.shadowBlur = 21;
  stamp.shadowOffsetX = 4;
  stamp.shadowOffsetY = 10;
  stamp.beginPath();
  stamp.moveTo(48, 48);
  stamp.lineTo(342, 48);
  stamp.lineTo(368, 74);
  stamp.lineTo(368, 208);
  stamp.lineTo(48, 208);
  stamp.closePath();
  stamp.fill();

  function leaf(w, h, source, shadow) {
    const f = min(0.16 * h, 0.1 * w);
    const sheet = [
      [0, 0],
      [w - f, 0],
      [w, f],
      [w, h],
      [0, h],
    ];
    if (shadow) g.drawImage(shade, -w * 0.15, -h * 0.3, w * 1.3, h * 1.6);
    const finish = g.createLinearGradient(0, 0, w, h);
    finish.addColorStop(0, "#ffffff");
    finish.addColorStop(1, "#fbfdfa");
    poly(sheet, finish, "#92b4a1", 0.85);
    poly(
      [
        [w - f, 0],
        [w - f, f],
        [w, f],
      ],
      source.paper,
      "#769d8c",
      0.85,
    );
    line([0.6, 0.6], [0.6, h - 0.6], source.color, max(1.7, w * 0.006));
  }
  function symbol(x, y, n, source) {
    g.save();
    g.translate(x, y);
    g.scale(n / 24, n / 24);
    poly(
      [
        [2, 1],
        [14, 1],
        [21, 8],
        [21, 26],
        [2, 26],
      ],
      source.paper,
      source.color,
      1.7,
    );
    path([
      [14, 1],
      [14, 8],
      [21, 8],
    ]);
    g.lineWidth = 1.6;
    g.strokeStyle = source.color;
    g.stroke();
    for (let k = 0; k < 3; k++) line([5.5, 12 + 4 * k], [k === 2 ? 14 : 18, 12 + 4 * k], source.color, 1.4);
    g.restore();
  }

  // Wrap once per viewport so words stay on the same line as the paper rotates.
  const serif = 'px Georgia,"Times New Roman",serif';
  function bodyLayout(p, { w, h }) {
    const inner = w * 0.866,
      area = h * 0.622;
    let size = min(w * 0.054, h * 0.143, 29);
    // Keep the highlighted phrase and the final two words together.
    const joined = p.highlight.replaceAll(" ", "\u00a0");
    const words = p.quote
      .replace(p.highlight, joined)
      .replace(/ (\S+)$/, "\u00a0$1")
      .split(" ")
      .map((word) => word.replaceAll("\u00a0", " "));
    let lines;
    do {
      g.font = size + serif;
      lines = [""];
      for (const word of words) {
        const j = lines.length - 1,
          trial = lines[j] ? lines[j] + " " + word : word;
        if (lines[j] && g.measureText(trial).width > inner) lines.push(word);
        else lines[j] = trial;
      }
      if (
        size * (1.24 * lines.length - 0.13) <= area &&
        lines.every((line) => g.measureText(line).width <= inner)
      )
        break;
      size *= 0.975;
    } while (size > 1);
    const rows = lines.map((msg) => {
      const from = msg.indexOf(p.highlight);
      if (from < 0) return { msg };
      const x = g.measureText(msg.slice(0, from)).width;
      return { msg, mark: [x, g.measureText(p.highlight).width] };
    });
    return { size, rows };
  }

  function drawPaper(index, layout, t, lang, scannerX, folding) {
    const { x, y, w, h, tilt } = layout,
      p = matches[index];
    const appear = index ? ease(0.242, 0.375, t) : ease(0.128, 0.318, t);
    if (!appear) return;
    const read = ease(0.565, 0.744, t);
    g.save();
    g.globalAlpha = appear;
    g.translate(x, y);
    g.rotate(tilt);
    g.transform(1, 0, tilt * 0.61, 1, 0, 0);
    g.translate(-w / 2, -h / 2);
    leaf(w, h, p.source, true);
    const pad = w * 0.067,
      fold = min(0.16 * h, 0.1 * w);
    const ink = appear * (1 - ease(0.948, 0.962, folding));
    g.globalAlpha = ink;
    const titleSize = min(w * 0.069, h * 0.146, 29);
    const titleX = pad + 1.32 * titleSize,
      titleBaseline = h * 0.221;
    symbol(pad, titleBaseline - 0.9 * titleSize, titleSize, p.source);
    label(p.source.name, titleX, titleBaseline, titleSize, 575);
    const metaX = titleX + g.measureText(p.source.name).width + 0.54 * titleSize;
    const ref = p.label[lang];
    const page = (lang === "de" ? " · S. " : " · p. ") + p.page_start;
    const available = w - metaX - max(fold, pad) - titleSize * 0.35;
    g.font = "465 " + titleSize + "px" + face;
    const fullSize = min(titleSize * 0.73, (available * titleSize) / g.measureText(ref + page).width);
    const metaSize = min(
      titleSize * 0.8,
      max(12, fullSize),
      (available * titleSize) / g.measureText(ref).width,
    );
    label(ref, metaX, titleBaseline, metaSize, 465, "#45645a");
    if (fullSize >= 12) {
      g.globalAlpha = ink * ease(12, 12.85, fullSize);
      label(page, metaX + g.measureText(ref).width, titleBaseline, metaSize, 465, "#45645a");
    }
    if (read < 0.25) {
      const inner = w - 2 * pad;
      g.globalAlpha = appear * (1 - ease(0, 0.25, read));
      g.fillStyle = "#bdcebf";
      g.fillRect(pad, h * 0.359, inner * 0.91, max(1.7, h * 0.033));
      g.fillRect(pad, h * 0.723, inner, max(1.7, h * 0.033));
      g.fillRect(pad, h * 0.822, inner * 0.76, max(1.7, h * 0.033));
      const size = min(w * 0.073, h * 0.151);
      g.font = size + serif;
      g.fillStyle = p.source.paper;
      g.fillRect(pad, h * 0.552, g.measureText(p.term).width, h * 0.079);
      g.fillStyle = "#24473a";
      g.fillText(p.term, pad, h * 0.61);
    }
    if (read > 0.26) {
      const end = endSize(index),
        scale = min(w / end.w, h / end.h);
      const { size, rows } = copy[index];
      const bodySize = size * scale,
        interval = bodySize * 1.24;
      const top = h * 0.608 - ((rows.length - 1) * interval) / 2 + bodySize * 0.28;
      g.font = bodySize + serif;
      rows.forEach(({ msg, mark }, j) => {
        const delay = 0.26 + (0.26 * j) / max(2, rows.length - 1);
        const reveal = ease(delay, delay + 0.455, read);
        g.globalAlpha = ink * reveal * (1 - ease(0, 0.15, folding));
        const baseline = top + j * interval + (1 - reveal) * bodySize * 0.28;
        if (mark) {
          const left = pad + mark[0] * scale - 1;
          const width = clamp(scannerX - (x - w / 2) - left, 0, mark[1] * scale + 2);
          g.fillStyle = "#ffe4a0";
          g.fillRect(left, baseline - bodySize * 0.825, width, bodySize * 1.07);
        }
        g.fillStyle = "#213e34";
        g.fillText(msg, pad, baseline, w - 2 * pad);
        // Keep the highlighted words on their sheet as the rest of the text
        // fades. They move into the compact source heading alongside the model.
        if (mark && folding > 0) {
          const gather = ease(0.12, 0.55, folding);
          const px = mix(bodySize, min(w * 0.07, h * 0.17), gather);
          const textX = pad + mix(mark[0] * scale, 0, gather);
          const textY = mix(baseline, h * 0.645, gather);
          g.save();
          g.globalAlpha = ink * ease(0, 0.15, folding);
          g.font = px + serif;
          const width = min(g.measureText(p.highlight).width, w - pad - textX);
          g.fillStyle = "#ffe4a0";
          g.fillRect(textX - 1, textY - px * 0.825, width + 2, px * 1.07);
          g.fillStyle = "#213e34";
          g.fillText(p.highlight, textX, textY, width);
          g.restore();
        }
      });
    }
    g.restore();
  }

  function otherSheets(view, t, origin, layout, lang) {
    const show = ease(0.03, 0.25, t) * (1 - ease(0.515, 0.81, t));
    if (!show) return;
    for (const [i, target] of positions.entries()) {
      const source = others[i % others.length];
      const [x, y, k] = view.project(...target);
      const w = clamp(k * 2.15, compact ? 39 : 73, min(W * 0.21, 165)),
        h = w * 0.51;
      if (x < -w || x > W + w || y < -h || y > H + h) continue;
      const edge = ease(0, 0.68 * h, min(y, H - y)) * ease(0, 0.7 * w, min(x, W - x));
      const distance = min(
        ...layout.map((sheet) =>
          max(Math.abs(sheet.x - x) / (sheet.w + w), Math.abs(sheet.y - y) / (sheet.h + h)),
        ),
      );
      const clear = ease(0.21, 0.56, clearance(x, y, origin, layout) / w);
      const fade = show * (0.16 + 0.56 * ease(0.41, 0.7, distance)) * (0.21 + 0.79 * clear) * edge;
      const tilt = ((i % 2 ? 0.28 : -0.28) + (i - 4) * 0.03) * view.ca;
      g.save();
      g.globalAlpha = fade * (compact ? 0.74 : 1);
      g.translate(x, y);
      g.rotate(tilt);
      g.translate(-w / 2, -h / 2);
      leaf(w, h, source, false);
      if (w > 75) {
        g.fillStyle = source.color;
        g.font = "550 " + w * 0.11 + "px" + face;
        g.fillText(sourceName(source, lang), w * 0.085, h * 0.31, w * 0.805);
      } else {
        g.fillStyle = source.color;
        g.fillRect(w * 0.085, h * 0.2, w * 0.29, h * 0.061);
      }
      g.fillStyle = "#94b1a2";
      for (let j = 0; j < 4; j++)
        g.fillRect(w * 0.085, h * (0.45 + j * 0.114), w * (j === 3 ? 0.46 : 0.81), max(1, h * 0.035));
      g.restore();
    }
  }

  // The question field's send icon becomes a search lens at the same spot.
  function questionPin(view, t, origin, lang) {
    const show = 1 - ease(0.5, 0.586, t);
    if (!show) return;
    const turn = ease(0.015, lensReady, t),
      size = mix(entry.size, compact ? 37 : clamp(view.scale * 0.77, 38, 57), turn);
    const [x, y] = origin;
    g.save();
    g.globalAlpha = show;
    g.translate(x, y);
    g.shadowColor = "#103c2426";
    g.shadowBlur = size * 0.22 * dpr;
    g.shadowOffsetY = 3 * dpr;
    g.beginPath();
    if (g.roundRect) g.roundRect(-size * 0.5, -size * 0.5, size, size, mix(0.295, 0.5, turn) * size);
    else g.arc(0, 0, size * 0.5, 0, PI * 2);
    g.fillStyle = "#a8e44b";
    g.fill();
    g.shadowColor = "transparent";
    g.strokeStyle = "rgba(12,57,46," + turn * 0.75 + ")";
    g.lineWidth = 1.28;
    g.stroke();
    g.save();
    g.scale(size / 45, size / 45);
    g.lineCap = "round";
    g.lineJoin = "round";
    g.strokeStyle = ink;
    g.lineWidth = 2.2;
    g.globalAlpha = show * (1 - ease(0.05, 0.5, turn));
    path([
      [0, 8],
      [0, -8],
      [-7, -1],
    ]);
    g.lineTo(0, -8);
    g.lineTo(7, -1);
    g.stroke();
    const lens = ease(0.23, 1, turn);
    g.globalAlpha = show * lens;
    g.beginPath();
    g.arc(-1.6, -1.6, 7.3, 0, 2 * PI * lens);
    g.stroke();
    line([3.5, 3.5], [3.5 + 5.9 * lens, 3.5 + 5.9 * lens], ink, 2.35);
    g.restore();
    g.globalAlpha = ease(0.245, 0.315, t) * (1 - ease(0.5, 0.546, t));
    const msg = lang === "de" ? "Ihre Frage" : "Your question",
      fs = compact ? 13 : clamp(view.scale * 0.26, 14, 23);
    g.font = "550 " + fs + "px" + face;
    const mw = g.measureText(msg).width;
    const mobile = compact || mw + size * 0.87 > W * 0.205 - 18;
    const x0 = mobile ? max(-x + 9, -mw * 0.5) : -mw - size * 0.83,
      y0 = mobile ? size * 0.67 + fs : fs * 0.34;
    const backdrop = g.createRadialGradient(
      x0 + mw * 0.5,
      y0 - fs * 0.4,
      mw * 0.3,
      x0 + mw * 0.5,
      y0 - fs * 0.4,
      mw * 0.79,
    );
    backdrop.addColorStop(0, "#f2f9ed");
    backdrop.addColorStop(1, "#f2f9ed00");
    g.fillStyle = backdrop;
    g.fillRect(x0 - fs, y0 - fs * 1.35, mw + fs * 2, fs * 1.99);
    label(msg, x0, y0, fs, 550);
    g.restore();
  }

  // Stop each arrow just outside the tilted edge of its source.
  function connect(from, box, amount, color) {
    const { x, y, w, h, tilt } = box;
    const dx = from[0] - x,
      dy = from[1] - y;
    const u = dx * cos(tilt) + dy * sin(tilt),
      v = -dx * sin(tilt) + dy * cos(tilt);
    const k = 0.5 / max(Math.abs(u - tilt * 0.61 * v) / w, Math.abs(v) / h, 0.5);
    const d = hypot(dx, dy) || 1;
    const factor = min(1, k + 3 / d);
    const to = along(from, [x + dx * factor, y + dy * factor], amount);
    const head = (compact ? 8 : 11) * amount,
      tx = (dx / d) * head,
      ty = (dy / d) * head;
    const base = [to[0] + tx, to[1] + ty];
    line(from, base, color, compact ? 1.18 : 1.55);
    poly([to, [base[0] + ty * 0.33, base[1] - tx * 0.33], [base[0] - ty * 0.33, base[1] + tx * 0.33]], color);
  }

  function scanBeam(x, layout, progress) {
    if (progress <= 0 || progress >= 1) return;
    const top = layout[0].y - layout[0].h * 0.5 - 6,
      bottom = layout[1].y + layout[1].h * 0.5 + 6;
    g.save();
    g.globalAlpha = ease(0, 0.075, progress) * (1 - ease(0.92, 1, progress));
    const width = min(W * 0.043, 56);
    const trail = g.createLinearGradient(x - width, 0, x, 0);
    trail.addColorStop(0, "#38cf8000");
    trail.addColorStop(1, "#38cf802d");
    g.fillStyle = trail;
    g.fillRect(x - width, top + 7, width, bottom - top - 14);
    const lineTint = g.createLinearGradient(0, top, 0, bottom);
    lineTint.addColorStop(0, "#08785500");
    lineTint.addColorStop(0.08, "#087855");
    lineTint.addColorStop(0.92, "#087855");
    lineTint.addColorStop(1, "#08785500");
    line([x, top], [x, bottom], lineTint, 1.5);
    g.restore();
  }

  // A wide pair must first separate vertically before the right-hand page
  // can travel left. A column can simply shrink into the source cards.
  function gather(paper, destination, index, fold) {
    const stack = stacked ? fold : ease(0, 0.55, fold);
    const slide = stacked ? fold : ease(index ? 0.14 : 0, index ? 1 : 0.8, fold);
    return {
      x: mix(paper.x, destination.x, slide),
      y: mix(paper.y, destination.y, stack),
      w: mix(paper.w, destination.w, stack),
      h: mix(paper.h, destination.h, stack),
      tilt: (index ? 1 : -1) * 0.056 * sin(PI * slide),
    };
  }
  function draw(progress, lang = "en", fold = 0, destinations) {
    if (!W || !H) return;
    const t = max(0, progress);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, canvas.width, canvas.height);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const align = ease(0.5, 0.84, t),
      drift = ease(0.69, 0.842, t) * 0.45;
    const view = camera(progress, align, drift);
    const origin = view.project(0, 0, 0);
    const layout = anchors.map((_, i) => {
      const paper = paperLayout(i, view, t);
      return fold ? gather(paper, destinations[i], i, fold) : paper;
    });
    const enter = ease(0, 0.15, t),
      exit = 1 - ease(0.55, 0.85, t);
    grid(view, t, (0.48 + 0.52 * enter) * (0.32 + 0.68 * exit));
    gallery(view, t, align, 0.45 + 0.55 * exit, origin, layout);
    vignette();
    otherSheets(view, t, origin, layout, lang);
    g.save();
    for (let i = 0; i < 2; i++) {
      const trace = ease(lensReady + i * 0.053, 0.368 + i * 0.046, t);
      g.globalAlpha = trace * (1 - ease(0.498, 0.59, t));
      if (g.globalAlpha > 0) connect(origin, layout[i], trace, matches[i].source.color);
    }
    g.restore();
    if (progress >= 0) questionPin(view, t, origin, lang);
    const scan = ease(0.738, 0.939, t);
    const x = mix(layout[0].x - layout[0].w * 0.5, layout[1].x + layout[1].w * 0.5, scan);
    layout.forEach((box, i) => drawPaper(i, box, t, lang, x, fold));
    scanBeam(x, layout, scan);
  }
  return { resize, draw };
}
