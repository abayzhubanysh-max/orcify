/** iPhone-дағыдай басу әсері: батырма саусақ астында сәл кішірейеді, жарқыл сол нүктеден тарайды, жібергенде серіппедей қайтады. */
const TARGET = "button, a[href], summary, [role=button], label:has(input[type=file])";
const HOLD = 90;

/** Кіші батырма көбірек, кең карточка азырақ кішірейеді. */
export function pressScale(width: number, height: number): number {
  return Math.max(0.93, 1 - 12 / Math.max(width, height, 1));
}

function findTarget(from: EventTarget | null): HTMLElement | null {
  const el = from instanceof Element ? from.closest<HTMLElement>(TARGET) : null;
  if (!el || el.matches(":disabled, [aria-disabled=true]")) return null;
  // Мәтін ішіндегі кәдімгі сілтеме батырма емес.
  return getComputedStyle(el).display === "inline" ? null : el;
}

function glow(el: HTMLElement, x: number, y: number): HTMLElement {
  const box = el.getBoundingClientRect();
  const light = document.createElement("span");
  light.className = "press-glow";
  light.setAttribute("aria-hidden", "true");
  Object.assign(light.style, {
    left: box.left + "px",
    top: box.top + "px",
    width: box.width + "px",
    height: box.height + "px",
    borderRadius: getComputedStyle(el).borderRadius,
  });
  light.style.setProperty("--x", x - box.left + "px");
  light.style.setProperty("--y", y - box.top + "px");
  document.body.append(light);
  return light;
}

export function installPress(): () => void {
  let release: (() => void) | null = null;

  const press = (el: HTMLElement, x: number, y: number) => {
    release?.();
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const box = el.getBoundingClientRect();
    const low = pressScale(box.width, box.height);
    const light = glow(el, x, y);
    const started = performance.now();
    const down = calm
      ? null
      : el.animate({ scale: [1, low] }, { duration: HOLD, easing: "cubic-bezier(.2,.8,.4,1)", fill: "forwards" });
    let over = false;
    release = () => {
      if (over) return;
      over = true;
      release = null;
      // Өте жылдам түртсе де, басылғаны көрініп үлгереді.
      window.setTimeout(
        () => {
          down?.cancel();
          if (!calm)
            el.animate(
              [
                { scale: low, easing: "ease-out" },
                { scale: 1 + (1 - low) * 0.45, offset: 0.38, easing: "ease-in-out" },
                { scale: 1 - (1 - low) * 0.14, offset: 0.68, easing: "ease-in-out" },
                { scale: 1 },
              ],
              { duration: 440 },
            );
          light
            .animate({ opacity: [1, 0] }, { duration: 380, easing: "ease-out", fill: "forwards" })
            .finished.then(
              () => light.remove(),
              () => light.remove(),
            );
        },
        Math.max(0, HOLD - (performance.now() - started)),
      );
    };
  };

  const onDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    const el = findTarget(e.target);
    if (el) press(el, e.clientX, e.clientY);
  };
  const onUp = () => release?.();
  // Пернетақтадан (Enter, бос орын) басқанда pointer оқиғасы болмайды.
  const onClick = (e: MouseEvent) => {
    if (e.detail !== 0) return;
    const el = findTarget(e.target);
    if (!el) return;
    const box = el.getBoundingClientRect();
    press(el, box.left + box.width / 2, box.top + box.height / 2);
    release?.();
  };

  document.addEventListener("pointerdown", onDown, { passive: true });
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onUp);
  window.addEventListener("blur", onUp);
  document.addEventListener("click", onClick, true);
  return () => {
    release?.();
    document.removeEventListener("pointerdown", onDown);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    window.removeEventListener("blur", onUp);
    document.removeEventListener("click", onClick, true);
  };
}
