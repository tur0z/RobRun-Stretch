import type { Game } from "./bridge";

export type GameId = Game["id"];

export const ART: Record<GameId, { color: string; bg: string; hero: string; logo: string }> = {
  robrun: {
    color: "#ff7a2c",
    bg: "./art/robrun-bg.webp",
    hero: "./art/robrun-hero.webp",
    logo: "./art/robrun-logo.webp",
  },
  valorant: {
    color: "#ff4655",
    bg: "./art/valorant-bg.webp",
    hero: "./art/valorant-hero.webp",
    logo: "./art/valorant-logo.webp",
  },
};

/** One short line for the bottom of the game screen; problems win over status. */
export function statusLine(g: Game): { text: string; tone: "ok" | "warn" | "error" | "idle" | "busy" } {
  const s = g.snapshot;
  if (!s) return { text: "", tone: "idle" };
  if (s.message_kind === "error" || s.message_kind === "warn") return { text: s.message, tone: s.message_kind };
  const o = g.options;
  switch (s.phase) {
    case "active":
      return { text: `${o.width}×${o.height} · ${o.stretch ? "растянуто" : "с полосами"}`, tone: "ok" };
    case "applying":
      return { text: "Включаем…", tone: "busy" };
    case "restoring":
      return { text: "Возвращаем…", tone: "busy" };
    case "launching":
      return { text: "Ждём игру…", tone: "busy" };
  }
  if (s.booting) return { text: "Игра запускается…", tone: "busy" };
  if (s.running) return { text: "Игра запущена", tone: "ok" };
  if (!s.install_path) return { text: "Игра не найдена", tone: "warn" };
  return { text: "Игра не запущена", tone: "idle" };
}
