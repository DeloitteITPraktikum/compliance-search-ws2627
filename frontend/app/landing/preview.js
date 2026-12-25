import { example } from "./example";
import { clamp, ease, mix } from "./motion";

export function createPreview(root, output) {
  const part = (name) => root.querySelector(".rv-" + name);
  const answer = part("answer"),
    spacer = part("answer-spacer"),
    screen = part("screen");
  const scan = part("scan"),
    excerpt = part("excerpt");
  const ref = example.citations[0];
  const full = part("full"),
    short = part("short");
  const focusRow = (ref.emphasisLines[0][1] + ref.emphasisLines[0][3] / 2) / 100;
  let words = [],
    view;
  // Measure the actual chat column once. The same words move out of the stack and
  // into their final position without rewrapping as the visitor scrolls.
  function layout(draft) {
    words = [...answer.querySelectorAll(".rv-word")];
    const base = root.getBoundingClientRect(),
      target = spacer.getBoundingClientRect(),
      origin = screen.getBoundingClientRect();
    const width = Math.min(target.width, draft.boxW * 0.91);
    answer.style.transform = "none";
    answer.style.width = width + "px";
    answer.style.left = target.left - origin.left + "px";
    answer.style.top = target.top - origin.top + "px";
    const height = answer.getBoundingClientRect().height;
    spacer.style.height = height + "px";
    const scale = Math.min(1.09, (draft.boxW * 0.89) / width, (draft.boxH * 0.83) / height);
    const x = target.left - base.left,
      y = target.top - base.top;
    view = {
      dx: draft.outX - (width * scale) / 2 - x,
      dy: draft.outY - (height * scale) / 2 - y,
      scale,
      backX: x + width / 2 - draft.outX,
      backY: y + height / 2 - draft.outY,
    };
    full.hidden = false;
    short.hidden = true;
    const rail = part("right"),
      page = part("page");
    if (
      rail.scrollHeight > rail.clientHeight + 1 ||
      page.clientHeight < 49 ||
      excerpt.scrollHeight > rail.clientHeight - 54
    ) {
      full.hidden = true;
      short.hidden = false;
    }
    // Centre the citation in a short crop. Never expose a gap above the page.
    page.style.setProperty("--rv-page-h", scan.offsetHeight + "px");
    scan.style.top = Math.min(0, page.clientHeight * 0.46 - scan.offsetHeight * focusRow) + "px";
  }

  function draw(p) {
    const progress = ease(2.824, 3.257, p),
      move = ease(3.35, 3.89, p),
      from = 1 - move;
    words.forEach((word, i) => (word.style.opacity = clamp(progress * (words.length + 1) - i)));
    const { dx, dy, scale, backX, backY } = view;
    answer.style.transform =
      move === 1 ? "none" : `translate3d(${dx * from}px,${dy * from}px,0) scale(${mix(scale, 1, move)})`;
    output.style.transform = `translate3d(${backX * move}px,${backY * move}px,0) scale(${mix(1, 1 / scale, move)})`;
    root.style.setProperty("--rv-ui", ease(3.52, 3.819, p));
    root.style.setProperty("--rv-surround", ease(3.681, 3.966, p));
    root.style.setProperty("--rv-rail-in", 1 - ease(3.54, 3.866, p));
    root.style.setProperty("--rv-source-in", 1 - ease(3.579, 3.901, p));
    root.style.setProperty("--rv-source", ease(3.706, 3.957, p));
  }
  return { layout, draw };
}
