import { clamp, ease, mix } from "./motion";
import { createSearchField } from "./field";
import { createSynthesis } from "./synthesis";
import { createPreview } from "./preview";

// All four scenes share the same scroll position. Measure on layout changes only,
// then scrub the existing canvas, SVG and text nodes without rerendering React.
export function startStory(page, closeMenus) {
  const events = new AbortController();
  const { signal } = events;
  const byId = (id) => page.querySelector("#" + id);
  const header = byId("masthead"),
    reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const experience = byId("rl-experience"),
    stage = byId("rl-journey");
  const $ = (selector) => stage.querySelector(selector);
  const lower = byId("rl-below"),
    samples = lower.querySelector(".lb-search"),
    footer = lower.querySelector(".lb-finish");
  const fixed = $(".rl-stage"),
    back = $(".rl-top"),
    root = $("#rl-reveal"),
    engraving = byId("engraving");
  const scenes = [...stage.querySelectorAll(".rl-scene")];
  const captions = [...stage.querySelectorAll(".rl-caption")];
  const [question, search, compose, answer] = [...stage.querySelectorAll(".rl-plate")];
  const cue = $(".rl-scroll-cue"),
    grid = $(".rl-blueprint"),
    lift = $(".rl-input-wrap");
  const query = $(".rl-query"),
    phrase = $(".rl-phrase"),
    glass = $(".rl-magnify");
  const send = $(".rl-send"),
    arrow = send.querySelector("svg");
  const searchStart = 0.32,
    searchEnd = 1.925,
    sourcesInView = 0.456;
  const field = createSearchField($("#rl-field"));
  const synthesis = createSynthesis(compose);
  const preview = createPreview(root, $(".rl-output"));

  const contrast = matchMedia("(forced-colors:active)");
  const end = 4.2,
    stops = [0, mix(searchStart, searchEnd, sourcesInView), 3.28, end];
  let lang,
    reading,
    metrics,
    words = [],
    lastFrame,
    fieldFrame;

  function scrollLibrary() {
    const height = Math.max(1, window.innerHeight);
    const peek = samples.getBoundingClientRect();
    const end = footer.getBoundingClientRect();
    const scan = reduce.matches ? 0 : ease(0.96, 0.33, (peek.top + peek.height / 2) / height);
    samples.style.setProperty("--scan", `${(100 * scan).toFixed(2)}%`);
    samples.style.setProperty("--sweep", Math.min(1, scan * 6, (1 - scan) * 6).toFixed(2));
    const peel = reduce.matches ? 0.5 : ease(0.15, 1.12, end.top / height);
    footer.style.setProperty("--peel", `${(peel * 5.2).toFixed(2)}deg`);
    footer.style.setProperty("--edge", (1.05 + peel * 0.83).toFixed(2));
  }
  function measure() {
    const view = fixed.offsetHeight,
      W = search.clientWidth,
      H = search.clientHeight;
    metrics = {
      windowWidth: innerWidth,
      windowHeight: innerHeight,
      stacked: getComputedStyle(libraryHeading.parentElement).display === "contents",
      view: reading ? innerHeight : view,
      travel: Math.max(1, stage.offsetHeight - view),
    };
    if (contrast.matches) return;
    const entry = field.resize(W, H, Math.min(devicePixelRatio || 1, 2), lang);
    measureQuestion(entry);
    fieldFrame = lastFrame = undefined;
    const draft = synthesis.layout();
    metrics.destinations = draft.destinations;
    preview.layout(draft);
  }
  // Measure in the resting pose, including when a resize happens midway through a press.
  function measureQuestion(entry) {
    lift.style.transform = "translate(-50%,-50%)";
    send.style.transform = phrase.style.transform = "none";
    const frame = query.getBoundingClientRect(),
      button = send.getBoundingClientRect();
    const canvas = search.getBoundingClientRect();
    const x = button.left + button.width / 2,
      y = button.top + button.height / 2;
    phrase.style.transformOrigin = x - phrase.getBoundingClientRect().left + "px 50%";
    metrics.send = {
      dx: canvas.left + entry.x - x,
      dy: canvas.top + entry.y - y,
      size: button.width,
      scale: entry.size / button.width,
      inset: [
        button.top - frame.top,
        frame.right - button.right,
        frame.bottom - button.bottom,
        button.left - frame.left,
      ],
    };
  }
  function show(node, opacity) {
    node.style.visibility = opacity > 0.001 ? "visible" : "hidden";
    node.style.opacity = opacity;
  }
  function showQuestion(p) {
    const button = metrics.send,
      approach = ease(0, -0.8, p) * metrics.view * 0.32;
    const pressAt = 0.245;
    const align = ease(0.065, pressAt, p),
      turn = ease(0.055, searchStart, p);
    lift.style.transform =
      "translate(-50%,-50%) translate(" + button.dx * align + "px," + (button.dy * align - approach) + "px)";
    grid.style.setProperty("--tilt", turn * 56 + "deg");
    grid.style.transform = "translateY(" + -approach + "px)";
    grid.style.opacity = ease(-0.68, 0, p) * (1 - ease(0.145, searchStart, p));

    // Keep the original line breaks as the whole phrase tucks under the send icon.
    const type = ease(-0.785, -0.2, p) * (words.length + 1);
    words.forEach((word, i) => {
      const fade = clamp(type - i);
      word.style.opacity = fade;
      word.style.transform = "translateY(" + (1 - fade) * 0.35 + "em)";
    });
    const fold = ease(0.065, 0.28, p),
      shrink = 1 - fold;
    phrase.style.transform = "scale(" + shrink + ")";
    phrase.style.opacity = ease(0.035, 0.18, shrink);
    glass.style.opacity = 1 - ease(0.08, 0.165, p);
    query.style.setProperty("--rim", button.inset.map((n) => n * fold - 1 + "px").join(" "));
    query.style.setProperty("--paper-alpha", 1 - ease(0.83, 0.99, fold));

    // Press as the last words fold in and release straight into the search.
    const down = ease(0.18, pressAt, p) - ease(pressAt, searchStart, p);
    const scale = mix(1, button.scale, align) * (1 - 0.11 * down);
    send.style.transform = "translateY(" + 0.045 * button.size * down + "px) scale(" + scale + ")";
    send.style.setProperty("--pressure", 9 * down + "%");
    const blur = 0.22 * button.size * (1 - 0.65 * down);
    send.style.boxShadow = "0 " + 3 * (1 - down) + "px " + blur + "px rgb(16 60 36 / " + 0.15 * fold + ")";
    arrow.style.transform = "translateY(" + 6 * down + "%)";
  }
  function paint(p) {
    lastFrame = p;
    const enter = ease(0.115, searchStart, p);
    const layers = reading
      ? [1, 1, 1, 1]
      : [
          p < searchStart ? 1 : 0,
          enter * (1 - ease(2.494, 2.58, p)),
          ease(2.13, 2.23, p) * (1 - ease(3.64, 3.8, p)),
          ease(2.76, 2.82, p),
        ];
    // Outgoing and incoming words must never be printed on top of each other,
    // even when a visitor rests halfway through a transition.
    const titles = reading
      ? [1, 1, 1]
      : [
          ease(0.19, 0.445, p) * (1 - ease(2.04, 2.18, p)),
          ease(2.18, 2.36, p) * (1 - ease(3.37, 3.52, p)),
          ease(3.52, 3.72, p),
        ];
    [question, search, compose, answer].forEach((node, i) => show(node, layers[i]));
    captions.forEach((node, i) => {
      show(node, titles[i]);
      node.style.transform = "translateY(" + (1 - titles[i]) * 9 + "px)";
    });
    show(cue, reading ? 0 : ease(-0.125, 0, p) * (1 - ease(0.075, 0.19, p)));
    if (layers[0]) showQuestion(reading ? 0 : p);
    if (layers[1]) {
      // Negative time reveals the landscape alone. Only one layer owns the button.
      const t = reading ? sourcesInView : Math.min(1, (p - searchStart) / (searchEnd - searchStart));
      const fold = reading ? 0 : ease(1.93, 2.53, p);
      if (t + fold !== fieldFrame) {
        field.draw(t, lang, fold, metrics.destinations);
        fieldFrame = t + fold;
      }
    }
    if (layers[3]) preview.draw(reading ? end : p);
    if (layers[2]) synthesis.draw(reading ? 3.29 : p, reading);
  }

  // A lifted page carries the first source from the chat rail to the document library.
  // The four corners of the actual book determine the final pose at every viewport size.
  const bridge = experience.querySelector(".rl-bridge"),
    paper = root.querySelector(".rv-scan");
  const book = experience.querySelector('.rl-library-page[data-doc="' + paper.dataset.doc + '"]');
  const box = paper.closest(".rv-page"),
    libraryHeading = byId("lb-library-heading");
  function settle() {
    if (bridge.hidden) return;
    book.style.opacity = paper.style.opacity = "";
    bridge.hidden = true;
  }
  function carryPage(bottom) {
    if (reading || bottom >= metrics.view - 0.5) {
      settle();
      return;
    }
    const r = paper.getBoundingClientRect(),
      crop = box.getBoundingClientRect();
    const g = book.getBoundingClientRect();
    const gap = g.top + g.height / 2 - bottom;
    const ratio = clamp((metrics.view - bottom) / Math.max(metrics.view * 0.72, gap + metrics.view * 0.35));
    if (!r.width || !crop.height || ratio <= 0 || ratio >= 1) {
      settle();
      return;
    }
    const corner = (k) =>
      book.parentElement.querySelector('[data-corner="' + k + '"]').getBoundingClientRect();
    const tl = corner("tl"),
      tr = corner("tr"),
      bl = corner("bl");
    bridge.hidden = false;
    const t = ease(0.04, 0.97, ratio),
      lift = Math.sin(t * Math.PI);
    let x = mix(r.left, tl.left, t) - lift * Math.min(innerWidth * 0.052, 92);
    const y = mix(r.top, tl.top, t) - lift * Math.max(0, gap * 0.31);
    const a = mix(r.width, tr.left - tl.left, t),
      b = (tr.top - tl.top) * t;
    const c = (bl.left - tl.left) * t,
      d = mix(r.height, bl.top - tl.top, t);
    let scale = 1;
    if (metrics.stacked) {
      // Leave room for the heading on phones. The sheet clears it on the
      // right before gliding across to the front of the stack.
      const heading = libraryHeading.getBoundingClientRect();
      const beside = ease(0.03, 0.34, ratio);
      const across = ease(heading.bottom + 6, Math.max(heading.bottom + 7, tr.top), y + b);
      const space = innerWidth - heading.right - 18;
      scale = mix(1, Math.min(1, space / (a + c)), beside * (1 - across));
      const right = innerWidth - 12 - (a + c) * scale;
      x = mix(mix(r.left, right, beside), tl.left, across);
    }
    bridge.style.transform = `matrix(${(scale * a) / 500},${(scale * b) / 500},${(scale * c) / 707.1},${(scale * d) / 707.1},${x},${y})`;
    const reveal = 1 - ease(0.04, 0.31, ratio);
    const insetTop = (Math.max(0, crop.top - r.top) / r.height) * 100 * reveal,
      insetBottom = (Math.max(0, r.bottom - crop.bottom) / r.height) * 100 * reveal;
    bridge.style.clipPath = `inset(${insetTop}% 0% ${insetBottom}% 0%)`;
    const alpha = ease(0, 0.067, ratio) * (1 - ease(0.92, 1, ratio));
    bridge.style.opacity = alpha;
    // Keep the underlying preview readable after its duplicate leaves the rail.
    paper.style.opacity = 1 - 0.84 * ease(0.01, 0.08, ratio) * (1 - ease(0.16, 0.44, ratio)) + "";
    book.style.opacity = 0.28 + 0.72 * ease(0.88, 0.981, ratio) + "";
  }
  // Preserve the current example when changing languages, rotating a phone or
  // switching between the sticky and reduced-motion layouts.
  let tick = 0,
    pending = 0,
    place;
  const lowerSections = [...lower.children];
  function rememberPlace(rect, p) {
    const inset = header.offsetHeight;
    if (rect.top > (reading ? inset + 1 : 1)) {
      place = null;
      return;
    }
    // The library, language example and FAQ all change height at phone widths.
    // Keep the section under the masthead instead of counting from the story end.
    if (rect.bottom <= inset + 1) {
      const section = lowerSections.findLast((node) => node.getBoundingClientRect().top <= inset + 1);
      if (!section) return;
      const box = section.getBoundingClientRect();
      place = { section, fraction: clamp((inset - box.top) / box.height) };
      return;
    }
    if (!reading && rect.bottom <= metrics.view - 1) {
      place = { exit: rect.bottom / metrics.view };
      return;
    }
    if (contrast.matches) {
      place = { chapter: 0, progress: 0 };
      return;
    }
    const index = reading
      ? scenes.findLastIndex(
          (node) => node.getBoundingClientRect().top <= Math.max(header.offsetHeight, innerHeight * 0.24),
        )
      : stops.findLastIndex((stop, i) => i === 0 || p >= (stop + stops[i - 1]) / 2);
    place = { chapter: Math.max(index, 0), progress: p };
  }
  function onScroll() {
    tick = 0;
    if (pending) return;
    if (metrics.windowWidth !== innerWidth || metrics.windowHeight !== innerHeight) {
      refresh();
      return;
    }
    const rect = stage.getBoundingClientRect(),
      vh = innerHeight;
    const p = clamp(-rect.top / (rect.top > 0 ? metrics.view : metrics.travel / end), -1, end);
    // Wait for the whole question scene to be pinned before giving up navigation.
    // WebKit can round a fractional native scroll position down by nearly one pixel.
    const pinned = !reading && rect.top < 1 && rect.bottom > metrics.view - 1;
    header.classList.toggle("scrolled", scrollY > 8);
    if (header.inert !== pinned) {
      if (pinned) closeMenus();
      header.inert = pinned;
    }
    back.inert = !pinned;
    const fade = reading ? ease(vh, 0, rect.top) : ease(-0.06, 0.49, p);
    engraving.hidden = fade >= 1;
    if (!engraving.hidden) {
      engraving.style.opacity = 1 - fade;
      engraving.style.setProperty(
        "--shift",
        reduce.matches ? "0px" : -5 * clamp(1 - rect.top / vh, 0, 1.35) + "vh",
      );
    }
    if (
      !contrast.matches &&
      (lastFrame === undefined || (!reading && lastFrame !== p && rect.top < vh + 4 && rect.bottom >= 0))
    )
      paint(reading ? 0 : p);
    rememberPlace(rect, p);
    if (rect.bottom < vh * 1.4) scrollLibrary();
    if (rect.bottom < vh * 1.1 && rect.bottom > -vh * 1.7) carryPage(rect.bottom);
    else settle();
  }
  function schedule() {
    if (!tick && !pending) tick = requestAnimationFrame(onScroll);
  }
  function layout() {
    pending = 0;
    const old = reading,
      position = place;
    lang = page.lang;
    reading = getComputedStyle(fixed).position !== "sticky";
    settle();
    words = [...query.querySelectorAll("h2 span")];
    measure();
    if (position) {
      let delta = 0;
      if (position.section) {
        const box = position.section.getBoundingClientRect();
        delta = box.top - header.offsetHeight + box.height * position.fraction;
      } else if (position.exit !== undefined) {
        delta = stage.getBoundingClientRect().bottom - position.exit * metrics.view;
      } else if (old !== reading) {
        const index = position.chapter;
        delta = reading
          ? (contrast.matches ? stage : scenes[index]).getBoundingClientRect().top - header.offsetHeight
          : stage.getBoundingClientRect().top + (metrics.travel * stops[index]) / end;
      } else if (!reading) {
        delta = stage.getBoundingClientRect().top + (metrics.travel * position.progress) / end;
      }
      if (Math.abs(delta) > 1) window.scrollBy({ top: delta, behavior: "instant" });
    }
    onScroll();
  }
  function refresh() {
    if (pending) return;
    pending = requestAnimationFrame(layout);
  }
  document.addEventListener(
    "visibilitychange",
    () => {
      if (!document.hidden) refresh();
    },
    { signal },
  );
  window.addEventListener("scroll", schedule, { passive: true, signal });
  window.addEventListener("resize", refresh, { signal });
  window.addEventListener("pageshow", refresh, { signal });
  for (const query of [contrast, reduce]) query.addEventListener("change", refresh, { signal });
  document.fonts.ready.then(() => {
    if (!signal.aborted) refresh();
  });
  layout();
  return {
    setLanguage(next) {
      if (lang !== next) refresh();
    },
    destroy() {
      events.abort();
      cancelAnimationFrame(pending);
      cancelAnimationFrame(tick);
      settle();
    },
  };
}
