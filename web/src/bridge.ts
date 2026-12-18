// Talks to the Python side over QWebChannel. Opened in a normal browser
// (npm run dev), a mock with the same shape stands in so the UI can be worked on alone.

export type Phase = "idle" | "launching" | "applying" | "active" | "restoring";
export type Kind = "info" | "ok" | "warn" | "error";

export interface Snapshot {
  phase: Phase;
  running: boolean;
  booting: boolean;
  desktop: string;
  game_res: string;
  game_mode: string;
  game_aspect: string;
  four_three: boolean;
  stretched: boolean;
  message: string;
  message_kind: Kind;
  compat: string;
  install_path: string;
}

export interface Game {
  id: "robrun" | "valorant";
  name: string;
  exeHint: string;
  features: { autoApply: boolean; liveSwitch: boolean };
  snapshot: Snapshot | null;
  options: { stretch: boolean; width: number; height: number; autoApply: boolean };
}

export interface AppState {
  version: string;
  lastGame: string;
  app: { autostart: boolean; minimizeToTray: boolean };
  presets: [number, number][];
  games: Game[];
}

export interface Api {
  state(): Promise<AppState>;
  selectGame(id: string): void;
  toggle(id: string): void;
  setOption(id: string, key: string, value: unknown): void;
  setAppOption(key: string, value: unknown): void;
  browse(id: string): void;
  autoDetect(id: string): void;
  windowAction(action: "minimize" | "close" | "drag"): void;
  openLink(url: string): void;
  onState(cb: (s: AppState) => void): void;
  onLog(cb: (line: string) => void): void;
}

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown };
    QWebChannel?: new (transport: unknown, cb: (ch: { objects: Record<string, any> }) => void) => unknown;
  }
}

function qtApi(): Promise<Api> {
  return new Promise((resolve) => {
    new window.QWebChannel!(window.qt!.webChannelTransport, (ch) => {
      const b = ch.objects.bridge;
      const call = <T,>(fn: string, ...args: unknown[]) =>
        new Promise<T>((res) => b[fn](...args, (v: T) => res(v)));
      resolve({
        state: async () => JSON.parse(await call<string>("state")),
        selectGame: (id) => b.selectGame(id),
        toggle: (id) => b.toggle(id),
        setOption: (id, key, value) => b.setOption(id, key, JSON.stringify(value)),
        setAppOption: (key, value) => b.setAppOption(key, JSON.stringify(value)),
        browse: (id) => b.browse(id),
        autoDetect: (id) => b.autoDetect(id),
        windowAction: (a) => b.windowAction(a),
        openLink: (url) => b.openLink(url),
        onState: (cb) => b.stateChanged.connect((s: string) => cb(JSON.parse(s))),
        onLog: (cb) => b.logLine.connect(cb),
      });
    });
  });
}

// --- browser mock ---------------------------------------------------------------
function snap(over: Partial<Snapshot> = {}): Snapshot {
  return {
    phase: "idle", running: false, booting: false, desktop: "1920×1080  @ 240 Hz", game_res: "—",
    game_mode: "", game_aspect: "—", four_three: false, stretched: false, message: "",
    message_kind: "info", compat: "", install_path: "", ...over,
  };
}

function mockApi(): Api {
  const listeners: ((s: AppState) => void)[] = [];
  const logs: ((l: string) => void)[] = [];
  const st: AppState = {
    version: "2.0.0",
    lastGame: "",
    app: { autostart: false, minimizeToTray: true },
    presets: [[1440, 1080], [1280, 960], [1024, 768]],
    games: [
      {
        id: "robrun", name: "Rob-Run", exeHint: "ROB RUN.exe",
        features: { autoApply: true, liveSwitch: true },
        snapshot: snap({ running: true, game_res: "1920×1080", game_aspect: "16:9",
          install_path: "D:\\Steam\\steamapps\\common\\ROB RUN\\ROB RUN.exe" }),
        options: { stretch: true, width: 1440, height: 1080, autoApply: false },
      },
      {
        id: "valorant", name: "Valorant", exeHint: "RiotClientServices.exe",
        features: { autoApply: false, liveSwitch: false },
        snapshot: snap({ install_path: "C:\\Riot Games\\Riot Client\\RiotClientServices.exe" }),
        options: { stretch: true, width: 1440, height: 1080, autoApply: false },
      },
    ],
  };
  const emit = () => listeners.forEach((cb) => cb(structuredClone(st)));
  const game = (id: string) => st.games.find((g) => g.id === id)!;
  const set = (id: string, over: Partial<Snapshot>) => {
    const g = game(id);
    g.snapshot = { ...g.snapshot!, ...over };
    emit();
  };
  const log = (l: string) => logs.forEach((cb) => cb(`${new Date().toLocaleTimeString()}  INFO    ${l}`));
  return {
    state: async () => structuredClone(st),
    selectGame: (id) => { st.lastGame = id; },
    toggle: (id) => {
      const g = game(id);
      const { width: w, height: h, stretch } = g.options;
      if (g.snapshot!.phase === "active") {
        set(id, { phase: "restoring", message: "Возвращаем обычный режим…" });
        log(`${g.name}: disable`);
        setTimeout(() => set(id, { phase: "idle", four_three: false, stretched: false,
          game_res: "1920×1080", game_aspect: "16:9", message: "Всё вернули как было.", message_kind: "ok" }), 1100);
      } else {
        set(id, { phase: "applying", message: `Включаем ${w}×${h}…`, message_kind: "info" });
        log(`${g.name}: enable ${w}x${h}`);
        setTimeout(() => set(id, { phase: "active", running: true, four_three: true, stretched: stretch,
          game_res: `${w}×${h}`, game_aspect: "4:3", message: `Готово. ${g.name} в ${w}×${h}.`, message_kind: "ok" }), 1400);
      }
    },
    setOption: (id, key, value) => {
      const g = game(id);
      if (key === "resolution") {
        const [w, h] = value as [number, number];
        g.options.width = w;
        g.options.height = h;
      } else (g.options as any)[key] = value;
      emit();
    },
    setAppOption: (key, value) => { (st.app as any)[key] = value; emit(); },
    browse: (id) => log(`browse ${id}`),
    autoDetect: (id) => log(`autodetect ${id}`),
    windowAction: (a) => log(`window ${a}`),
    openLink: (url) => window.open(url, "_blank"),
    onState: (cb) => { listeners.push(cb); },
    onLog: (cb) => { logs.push(cb); },
  };
}

export function connect(): Promise<Api> {
  return window.qt && window.QWebChannel ? qtApi() : Promise.resolve(mockApi());
}
