import { useEffect, useRef, useState } from "react";
import { LIVE, LIVE_BOT } from "../demo/live";
import { DEMO, templatePreview } from "../demo/mode";
import { LOGO, Arrow } from "./layout/Brand";
import { pages } from "./layout/Sidebar";
import "./landing.css";

const items = [
  [
    "finance",
    "Қаржы",
    "Кіріс пен шығысты салыстыр",
    "CSV үзіндісін жүктеп, шығынды санаттарға бөліңіз. Дайын есепті PDF түрінде сақтаңыз.",
  ],
  [
    "posts",
    "Samal SMM",
    "Кофехананың ашылуына пост дайында",
    "Бір тапсырма жазыңыз. Samal сурет пен Instagram, Telegram, Facebook, WhatsApp үшін төрт мәтін дайындайды.",
  ],
  [
    "legal",
    "Келісімшарт",
    "Кофе жеткізу шартын дайында",
    "Хат алмасудан шарттың деректерін алыңыз. Сома мен мерзімді тексеріп, Word құжатын жүктеңіз.",
  ],
  [
    "board",
    "Жұмыс жоспары",
    "Ашылу күнін жоспарла",
    "Мақсатты қадамдарға бөліп, тапсырмалардың орындалуын тақтадан бақылаңыз.",
  ],
] as const;
const questions = [
  [
    "Samal қай арналармен жұмыс істейді?",
    "Instagram, Telegram, Facebook және WhatsApp. Samal әр арнаға бөлек мәтін дайындайды және қай пост қайда шыққанын көрсетеді. Арнаға жариялауды өзіңіз растайсыз.",
  ],
  [
    "Orcify қандай тілдерде жұмыс істейді?",
    "Көмекшіге қазақша немесе орысша тапсырма беруге болады. Интерфейс қазақ тілінде.",
  ],
  [
    "Қаржы есебін қалай аламын?",
    "«Қаржы» бөлімінде CSV үзіндісін таңдаңыз. Жеке деректерсіз байқап көру үшін демо файлды пайдаланыңыз. Талдау аяқталғанда PDF есебін жүктей аласыз.",
  ],
  [
    "Менің деректерім қайда өңделеді?",
    "Осы нұсқада модель мен есептеу құралдары компьютеріңізде жұмыс істейді. Telegram-ға автоматты жіберу қосулы болса, дайын нәтижелер жеке чатқа да жіберіледі.",
  ],
  [
    "Telegram арқылы тапсырма беруге бола ма?",
    "Иә. Бот байланыстырылғаннан кейін мәтін немесе CSV файл жіберіңіз. Боттың жұмыс күйі «Автоматтандыру» бөлімінде көрсетіледі.",
  ],
];
/** Жария сайтта деректер туралы жауап басқа: модель онда бұлтта жұмыс істейді немесе мүлде жоқ. */
const faq = DEMO
  ? questions.map(([q, a]) =>
      q === "Менің деректерім қайда өңделеді?"
        ? [
            q,
            LIVE
              ? "Бұл сайтта пост, жоспар және зертхана мәтініңіз Modal бұлтындағы видеокартаға жіберіледі, сонда Gemma 4 жауап жазады. Orcify оны өзінде сақтамайды, ал Modal 7 күнге дейін ұстап, өшіреді. Банк үзіндісі мен келісімшарт бұлтқа жіберілмейді, мұнда олардың тек дайын мысалы бар. Толық нұсқада модель кәсіпкердің өз компьютерінде жұмыс істейді."
              : "Бұл демо сайт жазғаныңызды ешқайда жібермейді: бәрі браузеріңізде қалады. ЖИ жауаптары Gemma 4 моделінен алдын ала жазып алынған. Толық нұсқада модель кәсіпкердің өз компьютерінде жұмыс істейді.",
          ]
        : LIVE_BOT && q === "Telegram арқылы тапсырма беруге бола ма?"
          ? [
              q,
              `Иә. Telegram-да @${LIVE_BOT} ашып, пост немесе жоспар сұраңыз. Хабарламаңыз Telegram мен Modal серверлері арқылы өтеді, сондықтан жеке деректерді жазбаңыз. CSV файл мен келісімшарт тек толық нұсқада өңделеді.`,
            ]
          : [q, a],
    )
  : questions;
const money = (n: number) => new Intl.NumberFormat("ru-RU").format(n) + " ₸";
const months = ["Қаңтар", "Ақпан", "Наурыз", "Сәуір", "Мамыр", "Маусым"];
const income = [750, 980, 850, 1150, 1040, 1280],
  out = [520, 590, 540, 690, 640, 740];
function Finances() {
  const [month, select] = useState(5);
  const sales = income[month]! * 1000,
    costs = out[month]! * 1000;
  return (
    <div className="summit-fin">
      <div className="summit-line">
        <b>Қаржылық шолу</b>
        <select aria-label="Есеп айы" value={month} onChange={(e) => select(+e.target.value)}>
          {months.map((m, i) => (
            <option key={m} value={i}>
              {m}
            </option>
          ))}
        </select>
      </div>
      <div className="figures" aria-live="polite">
        {[
          ["Кіріс", sales],
          ["Шығыс", costs],
          ["Таза қалдық", sales - costs],
        ].map(([label, value]) => (
          <div key={label}>
            <span>{label}</span>
            <strong>{money(+value!)}</strong>
          </div>
        ))}
      </div>
      <div className="summit-chart">
        {months.map((m, i) => (
          <button
            key={m}
            onClick={() => select(i)}
            aria-pressed={month === i}
            aria-label={m + " · кіріс " + money(income[i]! * 1000) + ", шығыс " + money(out[i]! * 1000)}
          >
            <i style={{ height: income[i]! / 15 + "%" }} />
            <i style={{ height: out[i]! / 15 + "%" }} />
            <span>{m.slice(0, 3)}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
function Plan() {
  const [done, tick] = useState([true, true, false, false]);
  return (
    <div className="summit-plan">
      <div className="summit-line">
        <b>Кофехананы ашу</b>
        <span>{done.filter(Boolean).length} / 4</span>
      </div>
      <progress max={4} value={done.filter(Boolean).length} />
      {[
        "Мәзір мен бағаны бекіту",
        "Кофе жеткізушісін таңдау",
        "Әлеуметтік желіге пост жариялау",
        "Алғашқы қонақтарды шақыру",
      ].map((s, i) => (
        <label key={s}>
          <input type="checkbox" checked={done[i]} onChange={() => tick(done.map((v, j) => (j === i ? !v : v)))} />
          <span>{s}</span>
        </label>
      ))}
    </div>
  );
}
function DocumentDemo() {
  const [units, set] = useState(10);
  return (
    <div className="summit-doc">
      <small>DOCX　/　01</small>
      <h3>Кофе жеткізу шарты</h3>
      <p>Жеткізуші ай сайын тапсырыс берушіге жаңа қуырылған кофе жеткізеді.</p>
      <label>
        Айлық көлем{" "}
        <input type="range" min="5" step="5" max="40" value={units} onChange={(e) => set(+e.target.value)} />
        <b>{units} кг</b>
      </label>
      <div className="summit-line">
        <span>1 кг · 8 500 ₸</span>
        <b>{money(8500 * units)}</b>
      </div>
    </div>
  );
}
function PostDemo() {
  const [theme, change] = useState("cosmos");
  return (
    <div className="summit-post">
      <div>
        <small>INSTAGRAM　/　4:5</small>
        <h3>
          Алғашқы кофеге
          <br />
          20% жеңілдік
        </h3>
        <p>Жаңа кофеханамызда кездескенше! Ашылу күні кез келген сусынды жеңілдікпен алыңыз.</p>
        <div>
          {["cosmos", "neon", "summit"].map((v) => (
            <button key={v} aria-pressed={theme === v} onClick={() => change(v)}>
              {v}
            </button>
          ))}
        </div>
      </div>
      <img src={templatePreview(theme)} alt={theme + " дизайн үлгісі"} />
    </div>
  );
}
function Brand() {
  return (
    <a href="#/" className="summit-brand" onClick={() => window.scrollTo(0, 0)}>
      <img src={LOGO} alt="" />
      Orcify
    </a>
  );
}
export function Flight() {
  return (
    <svg className="flight" viewBox="0 0 360 155" fill="none" aria-hidden="true">
      <path
        d="M-2 119C92 160 193 52 144 50C91 47 145 167 293 46"
        stroke="#2455cb"
        strokeDasharray="4 6"
        strokeWidth="1.6"
      />
      <g transform="translate(280 4) rotate(-6 35 35)">
        <path d="M0 26 78 2 28 36Z" fill="#548cff" />
        <path d="M28 36 78 2 33 57Z" fill="#122e9c" />
        <path d="M33 57 38 40 78 2Z" fill="#7eaeff" />
        <path d="M38 40 78 2 58 65Z" fill="#2453f6" />
        <path d="M0 26 78 2 28 36" stroke="#ecf7ff" strokeWidth="1.4" />
      </g>
    </svg>
  );
}
/** Ролик экранға шыққанда ғана жүктеліп, дыбыссыз ойнайды. */
function Film() {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const node = video.current;
    if (!node || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) void node.play().catch(() => undefined);
        else node.pause();
      },
      { threshold: 0.4 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return (
    <section className="summit-film" id="film">
      <h2>Orcify 20 секундта</h2>
      <video
        ref={video}
        src="/film/orcify.mp4"
        poster="/film/poster.jpg"
        width={1280}
        height={720}
        preload="none"
        aria-label="Orcify құралдарын көрсететін қысқа ролик"
        controls
        loop
        muted
        playsInline
      />
    </section>
  );
}
export function Landing() {
  const [active, change] = useState(0),
    [open, menu] = useState(false);
  const [view, , prompt, desc] = items[active]!;

  const jump = (id: string) => {
    menu(false);
    document
      .getElementById(id)
      ?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  };
  const links = [
    ["film", "Ролик"],
    ["tools", "Құралдар"],
    ["how", "Қалай жұмыс істейді?"],
    ["answers", "Сұрақтар"],
  ] as const;
  return (
    <div
      className="summit"
      onKeyDown={(e) => {
        if (e.key === "Escape") menu(false);
      }}
    >
      <div className="summit-sky">
        <img src="/brand/alatau.webp" alt="" fetchPriority="high" />
      </div>
      <header>
        <Brand />
        <nav id="summit-menu" data-open={open}>
          {links.map(([id, label]) => (
            <button key={id} onClick={() => jump(id)}>
              {label}
            </button>
          ))}
        </nav>
        <a href="#/dashboard" className="summit-login">
          Кабинетке кіру <Arrow diagonal />
        </a>
        <button
          className="summit-menu"
          aria-label="Мәзір"
          aria-expanded={open}
          aria-controls="summit-menu"
          onClick={() => menu(!open)}
        >
          {open ? "×" : "☰"}
        </button>
      </header>
      <main className="summit-main">
        <section className="summit-intro">
          <Flight />
          <h1>
            Бизнесіңізге арналған
            <br />
            <em>ЖИ көмекшісі</em>
          </h1>
          <p>
            Пост жасаңыз, қаржыны талдаңыз, келісімшарт дайындаңыз. <br />
            Барлығын бір жерден, қазақ тілінде.
          </p>
          <div className="summit-cta">
            <a href="#/dashboard">
              Жұмысты бастау <Arrow />
            </a>
            <button onClick={() => jump("tools")}>
              <svg width="17" height="17" viewBox="0 0 20 20" fill="none" aria-hidden>
                <circle cx="10" cy="10" r="9" stroke="currentColor" strokeWidth="1.5" />
                <path d="M8 6L14 10 8 14Z" fill="currentColor" />
              </svg>
              Демоны көру
            </button>
          </div>
        </section>
        <section className="summit-demo" id="tools" aria-label="Құралдарды демо деректермен байқап көру">
          <div className="summit-window">
            <div className="summit-bar">
              <span>
                <img src={LOGO} alt="" />
                Orcify
              </span>
              <span className="summit-slash">/</span> Tau Coffee <small>Демо деректер</small>
            </div>
            <div className="summit-work">
              <div className="summit-tabs">
                {items.map(([key, name], i) => {
                  const Icon = pages[key].Icon;
                  return (
                    <button key={key} aria-pressed={i === active} onClick={() => change(i)}>
                      <Icon className="h-5 w-5" />
                      {name}
                    </button>
                  );
                })}
              </div>
              <div className="summit-stage" key={active}>
                {[<Finances />, <PostDemo />, <DocumentDemo />, <Plan />][active]}
              </div>
              <aside>
                <span>
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
                    <path d="M10 3Q11 12 20 13Q11 14 10 23Q9 14 0 13Q9 12 10 3M19 0Q19 5 24 5Q19 6 19 11Q18 6 14 5Q18 5 19 0" />
                  </svg>
                  ЖИ көмекшісі
                </span>
                <b>{prompt}</b>
                <p>{desc}</p>
                <a href={view === "board" ? "#/board?planner=1" : "#/" + view}>
                  Құралды ашу <Arrow diagonal />
                </a>
              </aside>
            </div>
          </div>
        </section>
        <Film />
        <section className="summit-section" id="how">
          <small>ЖҰМЫС БАРЫСЫ</small>
          <h2>
            Бір сұраныстан
            <br />
            дайын нәтижеге дейін
          </h2>
          <div className="summit-flow">
            {[
              [
                "Жазыңыз",
                "«Кофехананың ашылуына пост дайында» деп жазыңыз немесе қаржы есебі үшін CSV файлын тіркеңіз.",
              ],
              [
                "Тексеріңіз",
                "Посттың дизайнын таңдаңыз, есепті қарап шығыңыз немесе келісімшарттың деректерін түзетіңіз.",
              ],
              [
                "Бөлісіңіз",
                "Дайын файлды жүктеңіз. Автоматты жіберу қосулы болса, нәтиже Telegram чатыңызға да түседі.",
              ],
            ].map(([s, p], i) => (
              <article key={s}>
                <span>0{i + 1}</span>
                <h3>{s}</h3>
                <p>{p}</p>
              </article>
            ))}
          </div>
        </section>
        <section className="summit-section summit-faq" id="answers">
          <h2>
            Жиі қойылатын
            <br />
            сұрақтар
          </h2>
          <div>
            {faq.map(([q, a]) => (
              <details key={q}>
                <summary>{q}</summary>
                <p>{a}</p>
              </details>
            ))}
          </div>
        </section>
        <section className="summit-end">
          <h2>Бүгін не істейміз?</h2>
          <a href="#/home">
            Көмекшіні ашу <Arrow />
          </a>
        </section>
      </main>
      <footer>
        <Brand />
        <button onClick={() => window.scrollTo({ top: 0 })}>Жоғарыға ↑</button>
      </footer>
    </div>
  );
}
