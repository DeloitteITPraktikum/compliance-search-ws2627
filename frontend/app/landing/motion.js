export const clamp = (x, low = 0, high = 1) => Math.max(low, Math.min(x, high));
export const mix = (from, to, t) => from + (to - from) * t;
export function ease(a, b, p) {
  const u = clamp((p - a) / (b - a));
  return u * u * (3 - 2 * u);
}
export function styleBox(node, x, y, w, h) {
  Object.assign(node.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
}
