import { clamp, ease, styleBox } from "./motion";
import { example } from "./example";
import { sourceFor } from "../sources";

export function createSynthesis(root) {
  const one = (selector) => root.querySelector(selector);
  const vellum = one(".rl-vellum"),
    stack = one(".rl-process"),
    feed = one(".rl-feeds"),
    wires = one(".rl-wires");
  const press = one(".rl-press"),
    prompt = one(".rl-prompt"),
    output = one(".rl-output");
  const lid = one(".rl-lid"),
    sheets = [one(".rl-bottom-page"), one(".rl-top-page")],
    rim = one(".rl-edge-light");

  const refs = example.citations;
  const labels = [...feed.querySelectorAll(".rl-feed")];
  const runs = [...wires.querySelectorAll(".rl-current")];
  let geometry;
  function layout() {
    const W = root.clientWidth,
      H = root.clientHeight;
    const slim = W < 760 || W < H * 1.14;
    const midX = slim ? W * 0.696 : W * 0.447;
    const qx = slim ? W * 0.5 : midX;
    prompt.style.left = qx + "px";
    prompt.style.fontSize =
      (slim ? clamp(Math.min(W * 0.035, H * 0.038), 13, 16) : clamp(W * 0.012, 14, 21)) + "px";
    const promptH = prompt.offsetHeight;
    const qy = Math.max(promptH / 2 + 5, H * 0.087);
    prompt.style.top = qy + "px";

    const boxW = slim ? Math.min(W * 0.91, 620) : 0.324 * W;
    const boxH = slim ? clamp(H * 0.258, 115, 187) : Math.min(0.54 * H, 0.202 * W);
    const outX = slim ? W * 0.5 : W * 0.795,
      outY = slim ? H * 0.966 - boxH / 2 : H * 0.52;
    // On a phone the flow turns downwards. Centre the glass and sources in
    // the space left between the wrapped question and the resulting answer.
    const top = qy + promptH / 2,
      bottom = outY - boxH / 2;
    const midY = slim ? (top + bottom) / 2 : H * 0.53;
    const side = slim ? Math.min((bottom - top) * 0.98, W * 0.52) : Math.min(H * 0.87, W * 0.302);
    const rowW = slim ? Math.min(W * 0.377, 335) : Math.min(W * 0.202, 390);
    const x = slim ? W * 0.039 : W * 0.042;
    const labelSize = slim ? clamp(Math.min(W * 0.034, H * 0.036), 12, 17) : clamp(W * 0.013, 14, 22);
    const rowH = slim
      ? Math.min(clamp(H * 0.184, 69, 105), (bottom - top) * 0.424)
      : clamp(H * 0.19, 5.75 * labelSize, 142);
    const links = [],
      destinations = [];

    // Match the source inks on both sides of the stack.
    labels.forEach((card, i) => {
      const offset = i === 0 ? -1 : 1;
      const y = midY + offset * (rowH / 2 + (slim ? H * 0.015 : H * 0.078));
      styleBox(card, x, y - rowH / 2, rowW, rowH);
      destinations.push({ x: x + rowW / 2, y, w: rowW, h: rowH });
      card.classList.toggle("rl-slim", slim);
      card.style.fontSize = labelSize + "px";
      card.querySelector("small").hidden = rowW < 201;
      const tx = midX - 0.29 * side,
        ty = midY + side * 0.065 * offset;
      const path = `M${x + rowW} ${y} C${(x + rowW + tx) * 0.5} ${y} ${tx - side * 0.09} ${ty} ${tx} ${ty}`;
      links.push([path, sourceFor(refs[i].doc).color]);
    });
    links.push([`M${qx} ${qy} Q${qx} ${midY - side * 0.31} ${midX} ${midY - side * 0.21}`, "#007554"]);
    refs.forEach(({ doc }, i) => {
      const sign = i === 0 ? -1 : 1;
      const x = midX + 0.29 * side,
        y = midY + side * 0.042 * sign;
      const tx = slim ? outX + sign * boxW * 0.255 : outX - boxW / 2,
        ty = slim ? outY - boxH / 2 : outY + sign * boxH * 0.176;
      const from = midX + sign * side * 0.14;
      const path = slim
        ? `M${from} ${midY + side * 0.164} C${from} ${ty} ${tx} ${ty - side * 0.12} ${tx} ${ty}`
        : `M${x} ${y} C${x + 0.18 * side} ${y} ${tx - 0.104 * side} ${ty} ${tx} ${ty}`;
      links.push([path, sourceFor(doc).color]);
    });
    wires.setAttribute("viewBox", `0 0 ${W} ${H}`);
    links.forEach(([d, color], i) => {
      for (const path of [runs[i].previousElementSibling, runs[i]]) {
        path.setAttribute("d", d);
        path.setAttribute("stroke", color);
      }
    });
    styleBox(press, midX, midY, side, side);
    styleBox(output, outX - boxW / 2, outY - boxH / 2, boxW, boxH);
    geometry = { W, outX, outY, boxW, boxH, destinations };
    return geometry;
  }

  function draw(p, still) {
    const { W } = geometry;
    const enter = ease(2.16, 2.585, p),
      leave = ease(3.35, 3.8, p);
    const opening = ease(2.07, 2.67, p) * (1 - 0.77 * ease(2.83, 3.31, p));
    press.style.transform = `translate(-50%,-50%) translate3d(${W * 0.84 * (1 - enter)}px,0,0)`;
    prompt.style.opacity = ease(2.3, 2.6, p);
    prompt.style.transform = `translate(-50%,-50%) translateY(${-16 * (1 - enter)}px)`;
    feed.style.opacity = ease(2.457, 2.493, p);
    vellum.style.opacity = enter;
    wires.style.opacity = ease(2.49, 2.61, p);
    lid.setAttribute("transform", `translate(0 ${5 - 67 * opening})`);
    rim.setAttribute("transform", `translate(0 ${5 - 67 * opening})`);
    sheets[1].setAttribute("transform", `translate(${-94 * (1 - enter)} ${26 - 43 * opening})`);
    sheets[0].setAttribute("transform", `translate(${-58 * (1 - enter)} ${108 - 40 * opening})`);
    rim.style.strokeDasharray = ".28 1";
    rim.style.strokeDashoffset = 0.3 - ease(2.61, 3.16, p) * 1.5;
    runs.forEach((path, i) => {
      const start = [2.49, 2.555, 2.53, 2.74, 2.835][i];
      path.style.strokeDashoffset = 0.3 - 1.3 * ease(start, start + 0.402, p);
    });
    stack.style.opacity = 1 - ease(3.31, 3.64, p);
    stack.style.transform = `translateX(${-leave * W * 0.13}px)`;
    output.style.opacity = ease(2.57, 2.82, p) * (1 - ease(3.36, 3.69, p));
    if (still || p <= 2.82) output.style.transform = "none";
  }
  return { layout, draw };
}
