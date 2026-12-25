/** Жария сайт: `npm run build:demo`. Әдеттегі құрастыруда false, сондықтан демо коды бумаға кірмейді. */
export const DEMO = import.meta.env.VITE_DEMO === "1";

export const templatePreview = (id: string): string =>
  DEMO ? "/demo/templates/" + id + ".jpg" : "/api/posts/templates/" + id + "/preview";
