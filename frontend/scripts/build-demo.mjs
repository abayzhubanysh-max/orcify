// Жария демо-сайт: npm run build:demo -> dist-demo/ (кез келген статикалық хостингке дайын).
import { execSync } from "node:child_process";
import { cpSync, existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";

if (!existsSync("public-demo/demo/data.json")) throw new Error("Алдымен backend/scripts/record_demo.py іске қосыңыз");
// LIVE_URL=https://….modal.run — келушінің өз мәтініне видеокартадағы Gemma жауап береді (backend/modal_service).
const live = process.env.LIVE_URL ? new URL(process.env.LIVE_URL).origin : "";
// LIVE_BOT=orcify_ai_bot — жария Telegram-боттың аты (backend/modal_service/connect_bot.py қосады).
const bot = (process.env.LIVE_BOT ?? "").replace(/^@/, "");
if (bot && !/^[A-Za-z0-9_]{5,32}$/.test(bot)) throw new Error("LIVE_BOT — Telegram-боттың аты болуы керек");
const env = { ...process.env, VITE_DEMO: "1", VITE_LIVE_URL: live, VITE_LIVE_BOT: bot };
execSync("npx tsc -b && npx vite build --outDir dist-demo --emptyOutDir", { stdio: "inherit", env });
cpSync("public-demo", "dist-demo", { recursive: true });
// Сайт қолданбайтын ауыр файлдар жарияланбайды.
for (const file of ["sky.png", "alatau.png", "Montserrat.ttf", "OFL-Montserrat.txt"])
  rmSync("dist-demo/brand/" + file, { force: true });
// Әлеуметтік желідегі превью толық мекенжайды талап етеді: SITE_URL=https://… npm run build:demo
writeFileSync(
  "dist-demo/index.html",
  readFileSync("dist-demo/index.html", "utf8")
    .replace("<title>Orcify</title>", "<title>Orcify · Бизнеске арналған ЖИ</title>")
    .replace('content="/brand/share.jpg"', 'content="' + (process.env.SITE_URL ?? "") + '/brand/share.jpg"'),
);
const year = "public, max-age=31536000, immutable";
writeFileSync(
  "dist-demo/vercel.json",
  JSON.stringify(
    {
      framework: null,
      buildCommand: "",
      outputDirectory: ".",
      headers: [
        { source: "/assets/(.*)", headers: [{ key: "Cache-Control", value: year }] },
        {
          source: "/(.*)",
          headers: [
            { key: "X-Content-Type-Options", value: "nosniff" },
            { key: "X-Frame-Options", value: "DENY" },
            { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
            {
              key: "Content-Security-Policy",
              value:
                "default-src 'self'; connect-src 'self'" + (live && " " + live) + "; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            },
          ],
        },
      ],
    },
    null,
    2,
  ),
);
