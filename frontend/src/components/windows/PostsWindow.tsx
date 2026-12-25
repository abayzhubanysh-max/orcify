import { useEffect, useRef, useState } from "react";

import type { TaskRunner } from "../../hooks/useTaskRunner";
import { api } from "../../lib/api";
import { dateTime } from "../../lib/format";
import samples from "../../lib/samples.json";
import { adapt, channels, usePublished, VERSION, type Channel } from "../../lib/samal";
import { STAGE_LABEL } from "../../lib/stages";
import type { PostCopy, PostRecord, PostTemplate, RenderedPost, TemplateInfo } from "../../types/api";
import { ChannelMark } from "../Channels";
import { Flight } from "../Landing";
import { AgentComposer, AgentStage, Skeleton, TelegramButton, type ComposerSample } from "../shared";
import "../samal.css";

const SAMPLES = samples.posts as (ComposerSample & { template: PostTemplate })[];
const BRIEF = samples.brief;

const HOME_PAGE: Record<Channel, string> = {
  Instagram: "https://www.instagram.com/",
  Telegram: "https://web.telegram.org/",
  Facebook: "https://www.facebook.com/",
  WhatsApp: "https://web.whatsapp.com/",
};
/** Автоматты жариялауға ресми API не талап етеді. */
const AUTO: Record<Channel, string> = {
  Instagram: "Кәсіби аккаунт және Meta рұқсаты. Сурет ашық сілтемеде JPEG түрінде тұруы керек.",
  Telegram: "Orcify ботын арнаға әкімші етіп қосу.",
  Facebook: "Бизнес парақшасы және Meta-ның жариялау рұқсаты.",
  WhatsApp: "WhatsApp Business Platform, мақұлданған үлгі және клиенттің келісімі.",
};

interface ReadyPost {
  post: RenderedPost;
  content: PostCopy;
}

/** «Samal» терезесі: бір тапсырма -> сурет және төрт арнаға бейімделген мәтін -> жариялау есебі. */
export function PostsWindow({
  runner,
  openPostId,
  onOpenPost,
}: {
  runner: TaskRunner;
  openPostId: string | null;
  onOpenPost: (postId: string | null) => void;
}) {
  const [text, setText] = useState("");
  const [channel, setChannel] = useState<Channel>("Instagram");
  const [template, setTemplate] = useState<PostTemplate | null>(null);
  const [templates, setTemplates] = useState<TemplateInfo[]>([]);
  const [posts, setPosts] = useState<PostRecord[] | null>(null);
  const [failed, setFailed] = useState(false);
  const { published, toggle } = usePublished();
  const pack = useRef<HTMLElement>(null);

  const loadPosts = () =>
    void api
      .posts()
      .then((list) => {
        setPosts(list);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  useEffect(() => {
    void api
      .postTemplates()
      .then(setTemplates)
      .catch(() => setTemplates([]));
    loadPosts();
  }, []);
  useEffect(() => {
    if (runner.latest?.status === "completed") loadPosts();
  }, [runner.latest?.status]);

  const opened = openPostId ? posts?.find((p) => p.post.post_id === openPostId) : undefined;
  const ready: ReadyPost | null = opened ?? runner.result?.smm ?? posts?.[0] ?? null;
  const found = !!opened;
  useEffect(() => {
    if (!found) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    pack.current?.scrollIntoView({ block: "center", behavior: calm ? "instant" : "smooth" });
  }, [openPostId, found]);

  return (
    <div className="samal" data-swarm-scope="posts">
      <header className="samal-hero">
        <Flight />
        <h1>Samal</h1>
        <p>Бір тапсырма жазыңыз. Samal сурет салып, мәтінін төрт арнаға бөлек дайындайды.</p>
      </header>

      <div className="glass">
        <div className="samal-desk">
          <div className="samal-brief">
            <AgentComposer
              id="post-text"
              label="Не туралы жазамыз?"
              placeholder="Мысалы: жаңа кофехананың ашылуы, алғашқы аптада −20% жеңілдік, аккаунт @coffee.almaty"
              text={text}
              onText={setText}
              samples={SAMPLES}
              onSample={(s) => {
                setText(s.text);
                setTemplate(SAMPLES.find((x) => x.label === s.label)?.template ?? null);
              }}
              runner={runner}
              submitLabel="Төрт арнаға дайындау"
              onSubmit={() => {
                if (openPostId) onOpenPost(null);
                void runner.submit({
                  text: BRIEF + text.trim(),
                  domain: "SMM",
                  ...(template ? { post_template: template } : {}),
                });
              }}
            >
              <fieldset disabled={runner.running || runner.submitting}>
                <legend className="mb-2 text-sm font-semibold text-ink">Сурет үлгісі</legend>
                <div className="template-strip" role="radiogroup" aria-label="Сурет үлгісі">
                  <TemplateTile selected={!template} onSelect={() => setTemplate(null)} title="Авто" note="ЖИ таңдайды" />
                  {templates.map((t) => (
                    <TemplateTile
                      key={t.id}
                      selected={template === t.id}
                      onSelect={() => setTemplate(t.id)}
                      title={t.title}
                      note={t.use_case}
                      image={t.preview_url}
                    />
                  ))}
                </div>
                <p className="template-use" aria-live="polite">
                  {templates.find((t) => t.id === template)?.use_case ?? "Үлгіні ЖИ тапсырмаңызға қарай өзі таңдайды."}
                </p>
              </fieldset>
            </AgentComposer>
          </div>

          <section className="samal-pack" ref={pack} aria-label="Арналарға арналған нұсқалар">
            <div className="samal-tabs">
              {channels.map((name) => (
                <button type="button" key={name} aria-pressed={name === channel} onClick={() => setChannel(name)}>
                  <ChannelMark name={name} />
                  {name}
                </button>
              ))}
            </div>
            {openPostId && posts && !opened && <p role="alert">Бұл пост табылмады. Соңғы пост көрсетілді.</p>}
            {runner.running ? (
              <div className="samal-wait" data-swarm-focus="posts" role="status">
                <Skeleton className="samal-wait-image" />
                <p>{STAGE_LABEL[runner.latest?.status ?? "classifying_intent"]}…</p>
              </div>
            ) : ready ? (
              <ChannelVersion
                key={ready.post.post_id + channel}
                item={ready}
                channel={channel}
                live={(published[ready.post.post_id] ?? []).includes(channel)}
                onToggle={() => toggle(ready.post.post_id, channel)}
              />
            ) : (
              <p className="samal-empty">
                {failed
                  ? "Посттар жүктелмеді. Сервер іске қосылғанын тексеріңіз."
                  : posts
                    ? "Алғашқы тапсырманы жазыңыз. Дайын нұсқалар осында шығады."
                    : "Жүктелуде…"}
              </p>
            )}
          </section>
        </div>

        {!!posts?.length && (
          <section className="samal-board">
            <div className="samal-title">
              <h2>Қай пост қайда шықты</h2>
              <p>Арнаға жариялаған соң белгілеңіз. Белгілер осы браузерде сақталады.</p>
            </div>
            <div className="samal-rows">
              {posts.map(({ post, content }) => {
                const title = content.headline + " " + content.headline_accent;
                return (
                  <div className="samal-row" key={post.post_id}>
                    <a href={"#/posts?post=" + post.post_id} data-swarm-target>
                      <img src={post.image_url} alt="" loading="lazy" />
                      <span>
                        <b>{title}</b>
                        <small>{dateTime(post.created_at)}</small>
                      </span>
                    </a>
                    <div>
                      {channels.map((name) => {
                        const live = (published[post.post_id] ?? []).includes(name);
                        return (
                          <button
                            type="button"
                            key={name}
                            aria-pressed={live}
                            aria-label={title + ", " + name + (live ? ": жарияланды" : ": жарияланбаған")}
                            title={name}
                            onClick={() => toggle(post.post_id, name)}
                          >
                            <ChannelMark name={name} />
                            {live ? "Шықты" : "Дайын"}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}
      </div>

      <section className="samal-why">
        <h2>Неге бір Samal төрт арнаға жетеді</h2>
        <p>
          Арналардың мазмұны ортақ, тек пішімі бөлек. Сондықтан ЖИ ойды бір рет жазады, ал Samal оны әр арнаның
          ережесімен қайта жинайды. Бұл кезде жаңа баға, күн немесе уәде қосылмайды.
        </p>
        <div className="samal-rules" role="table" aria-label="Арна ережелері">
          <div role="row">
            <span role="columnheader">Арна</span>
            <span role="columnheader">Қазір Samal не дайындайды</span>
            <span role="columnheader">Автоматты жариялауға не керек</span>
          </div>
          {channels.map((name) => (
            <div role="row" key={name}>
              <b role="cell">
                <ChannelMark name={name} />
                {name}
              </b>
              <span role="cell">{VERSION[name]}</span>
              <span role="cell">{AUTO[name]}</span>
            </div>
          ))}
        </div>
        <p className="samal-note">
          Қазір арнаға жариялауды өзіңіз растайсыз. Telegram-бот дайын постты жеке чатыңызға жібере алады.
        </p>
      </section>

      <AgentStage
        runner={runner}
        focusSelector={runner.running ? '[data-swarm-focus="posts"]' : null}
        scopeSelector='[data-swarm-scope="posts"]'
      />
    </div>
  );
}

function ChannelVersion({
  item: { post, content },
  channel,
  live,
  onToggle,
}: {
  item: ReadyPost;
  channel: Channel;
  live: boolean;
  onToggle: () => void;
}) {
  const [note, setNote] = useState("");
  const version = adapt(content, channel);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(version);
      setNote("Мәтін көшірілді");
    } catch {
      setNote("Көшіру мүмкін болмады. Мәтінді белгілеп, қолмен көшіріңіз.");
    }
  };
  return (
    <div className="samal-version">
      <a href={post.image_url} target="_blank" rel="noreferrer" className="samal-image" data-swarm-focus="posts">
        <img src={post.image_url} alt={content.headline + " " + content.headline_accent} />
      </a>
      <div className="samal-copy">
        <p className="samal-handle">
          <b>{content.handle || "@orcify"}</b>
          <small>{version.length} таңба</small>
        </p>
        <p className="samal-text" tabIndex={0} aria-label={channel + " мәтіні"}>
          {version}
        </p>
      </div>
      <div className="samal-actions">
        <button type="button" className="btn-primary" onClick={() => void copy()}>
          Мәтінді көшіру
        </button>
        <a href={post.image_url} download className="btn-subtle">
          Суретті жүктеу
        </a>
        <a href={HOME_PAGE[channel]} target="_blank" rel="noreferrer" className="btn-subtle">
          {channel} ашу
        </a>
        {channel === "Telegram" && (
          <TelegramButton label="Жеке чатыма жіберу" send={() => api.sendPostToTelegram(post.post_id)} />
        )}
        <label>
          <input type="checkbox" checked={live} onChange={onToggle} />
          {channel} арнасында жарияладым
        </label>
        <span role="status">{note}</span>
      </div>
    </div>
  );
}

function TemplateTile({
  selected,
  onSelect,
  title,
  note,
  image,
}: {
  selected: boolean;
  onSelect: () => void;
  title: string;
  note: string;
  image?: string;
}) {
  return (
    <button type="button" role="radio" aria-checked={selected} onClick={onSelect} title={note}>
      {image ? (
        <img src={image} alt="" className="block object-cover" />
      ) : (
        <span className="auto-tile">
          <svg width="30" height="30" viewBox="0 0 32 32" fill="currentColor" aria-hidden>
            <path d="M13 5 Q15 16 25 17 Q15 19 13 29 Q11 19 1 17 Q11 16 13 5 M25 1 Q26 7 31 8 Q26 9 25 14 Q24 9 19 8 Q24 7 25 1" />
          </svg>
        </span>
      )}
      <span className="block py-1.5 text-xs font-semibold text-ink">{title}</span>
    </button>
  );
}
