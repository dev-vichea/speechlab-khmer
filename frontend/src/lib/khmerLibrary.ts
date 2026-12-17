import { API_BASE, jsonOrThrow } from "./api";

export type Delivery = {
  name: string;
  gender: "female" | "male" | "other";
  style: string;
  speed: number;
  pause_ms: number;
  emotion: string;
  tone: string;
};
export type Profile = Delivery & {
  id: string;
  origin: "Designed" | "Imported";
  design: string;
  seed: number;
  revision: string;
};
export type Catalog = {
  profiles: Profile[];
  comparison: string;
  styles: string[];
  emotions: string[];
  tones: string[];
};
const root = API_BASE + "/khmer-library";
const json = (method: string, data: unknown) => ({
  method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
});
export function settings(p: Delivery): Delivery {
  const { name, gender, style, speed, pause_ms, emotion, tone } = p;
  return { name, gender, style, speed, pause_ms, emotion, tone };
}
export const library = {
  list: async () => jsonOrThrow<Catalog>(await fetch(root, { cache: "no-store" })),
  audio: (p: Profile, kind = "preview") => root + "/" + p.id + "/audio/" + kind + "?v=" + p.revision,
  design: async (values: Delivery, description: string) =>
    jsonOrThrow<Profile>(await fetch(root + "/design", json("POST", {settings: values, description}))),
  upload: async (values: Delivery, file: File, permitted: boolean) => {
    const form = new FormData();
    form.set("file", file);
    form.set("settings", JSON.stringify(values));
    form.set("permitted", String(permitted));
    return jsonOrThrow<Profile>(await fetch(root + "/import", { method: "POST", body: form }));
  },
  save: async (id: string, values: Delivery) =>
    jsonOrThrow<Profile>(await fetch(root + "/" + id, json("PUT", values))),
  remove: async (id: string) => {
    const res = await fetch(root + "/" + id, { method: "DELETE" });
    if (!res.ok) await jsonOrThrow(res);
  },
  comparison: async (p: Profile) => {
    const res = await fetch(library.audio(p, "preview"));
    if (!res.ok) await jsonOrThrow(res);
    return res.blob();
  },
  render: async (id: string, text: string, values: Delivery) => {
    const res = await fetch(root + "/" + id + "/generate", json("POST", { text, settings: values }));
    if (!res.ok) await jsonOrThrow(res);
    return res.blob();
  },
};
