import { useEffect, useRef } from "react";

const SIZE = { width: 500, height: 330 };
const CENTER = { x: 250, y: 165 };
const TILT = -0.37;
const SLICES = 132;
const RING = { rx: 212, ry: 74 };
// Серіктер: бастапқы бұрышы, айналу жылдамдығы (рад/с), радиусы.
const MOONS = [
  [0.4, 0.42, 17],
  [2.7, 0.42, 9],
  [4.4, 0.42, 6],
] as const;

type Ink = CanvasRenderingContext2D;

/** Қырлы сақинаның бір кадры. `flow` — қырлардың сақина бойымен жылжуы, `moon` — серіктердің уақыты. */
function draw(ink: Ink, flow: number, moon: number, lean: { x: number; y: number }) {
  ink.clearRect(0, 0, SIZE.width, SIZE.height);
  ink.save();
  ink.translate(CENTER.x + lean.x * 8, CENTER.y + lean.y * 6 + Math.sin(moon * 0.9) * 4);
  ink.rotate(TILT + lean.x * 0.05);

  const ribs = ink.createLinearGradient(-49, -25, 30, 25);
  ["#c5edff", "#7ba8ff", "#285aff", "#1539d4", "#091685"].forEach((tone, i) =>
    ribs.addColorStop([0, 0.2, 0.44, 0.76, 1][i]!, tone),
  );
  const moons = MOONS.map(([start, speed, r]) => {
    const a = start + moon * speed;
    return { x: RING.rx * Math.cos(a), y: RING.ry * Math.sin(a), front: Math.sin(a) > 0, r };
  });
  const satellites = (front: boolean) => {
    ink.beginPath();
    ink.ellipse(0, 0, RING.rx, RING.ry, 0, front ? 0 : Math.PI, front ? Math.PI : Math.PI * 2);
    ink.strokeStyle = front ? "#ffffff" : "#5e8dff80";
    ink.lineWidth = front ? 3 : 1.6;
    ink.stroke();
    for (const m of moons.filter((item) => item.front === front)) {
      const r = m.r * (front ? 1.12 : 0.82);
      const ball = ink.createRadialGradient(m.x - r * 0.4, m.y - r * 0.5, 0, m.x, m.y, r * 1.15);
      ball.addColorStop(0, "#ffffff");
      ball.addColorStop(0.3, "#7ba8ff");
      ball.addColorStop(0.72, "#285aff");
      ball.addColorStop(1, "#0b1c96");
      ink.fillStyle = ball;
      ink.beginPath();
      ink.arc(m.x, m.y, r, 0, Math.PI * 2);
      ink.fill();
    }
  };

  satellites(false);
  // Артқы қырлар алдымен салынады, сондықтан сақина көлемді көрінеді.
  Array.from({ length: SLICES }, (_, i) => (i * 2 * Math.PI) / SLICES + (flow % ((2 * Math.PI) / SLICES)))
    .sort((a, b) => Math.sin(a - 0.22) - Math.sin(b - 0.22))
    .forEach((a) => {
      const size = 0.9 + 0.17 * Math.sin(3 * a + 0.3 + flow * 1.7);
      ink.save();
      ink.translate(122 * Math.cos(a), 76 * Math.sin(a));
      ink.rotate(a);
      ink.scale(size, size);
      ink.rotate(0.33 * Math.sin(2 * a + flow));
      ink.beginPath();
      ink.roundRect(-46, -23, 92, 46, 16);
      ink.fillStyle = ribs;
      ink.fill();
      ink.strokeStyle = `rgb(197 237 255 / ${0.5 + 0.28 * Math.sin(a - 0.22)})`;
      ink.lineWidth = 1.15;
      ink.stroke();
      ink.restore();
    });
  satellites(true);
  ink.restore();
}

/** Orbit логотипінің қозғалатын көлемді нұсқасы. `busy` — жұмыс жүріп жатқанда жылдамырақ айналады. */
export function Orbit({ busy = false }: { busy?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const pace = useRef(1);
  pace.current = busy ? 3 : 1;

  useEffect(() => {
    const el = canvas.current;
    const ink = el?.getContext("2d");
    if (!el || !ink) return;
    const density = Math.min(window.devicePixelRatio || 1, 2);
    el.width = SIZE.width * density;
    el.height = SIZE.height * density;
    ink.scale(density, density);

    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const lean = { x: 0, y: 0 };
    const aim = { x: 0, y: 0 };
    let frame = 0;
    let last = 0;
    let flow = 0;
    let moon = 0;
    let speed = 1;
    let visible = true;

    const tick = (now: number) => {
      const dt = last ? Math.min((now - last) / 1000, 0.05) : 0;
      last = now;
      speed += (pace.current - speed) * Math.min(dt * 2.5, 1);
      flow += dt * 0.42 * speed;
      moon += dt * speed;
      lean.x += (aim.x - lean.x) * Math.min(dt * 4, 1);
      lean.y += (aim.y - lean.y) * Math.min(dt * 4, 1);
      draw(ink, flow, moon, lean);
      frame = requestAnimationFrame(tick);
    };
    const sync = () => {
      cancelAnimationFrame(frame);
      last = 0;
      if (calm.matches) draw(ink, 0, 0, { x: 0, y: 0 });
      else if (visible) frame = requestAnimationFrame(tick);
    };
    const follow = (e: PointerEvent) => {
      aim.x = (e.clientX / window.innerWidth) * 2 - 1;
      aim.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    // Экраннан шығып кетсе, анимация тоқтайды.
    const watch = new IntersectionObserver(([entry]) => {
      visible = entry?.isIntersecting ?? true;
      sync();
    });
    draw(ink, 0, 0, lean);
    watch.observe(el);
    calm.addEventListener("change", sync);
    window.addEventListener("pointermove", follow, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      watch.disconnect();
      calm.removeEventListener("change", sync);
      window.removeEventListener("pointermove", follow);
    };
  }, []);

  return <canvas ref={canvas} className="orbit" width={SIZE.width} height={SIZE.height} aria-hidden="true" />;
}
