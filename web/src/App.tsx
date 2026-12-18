import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { Api, AppState } from "./bridge";
import { Icon, Toggle } from "./components/Controls";
import { GameScreen } from "./components/GameScreen";
import { Picker } from "./components/Picker";
import { PointerCtx, Scene, usePointerSource } from "./components/Scene";
import { ART, type GameId } from "./game";

export function App({ api, initial }: { api: Api; initial: AppState }) {
  const [state, setState] = useState(initial);
  const known = (id: string) => initial.games.some((g) => g.id === id);
  const [open, setOpen] = useState<string>(known(initial.lastGame) ? initial.lastGame : "");
  const [hot, setHot] = useState<string>(known(initial.lastGame) ? initial.lastGame : initial.games[0].id);
  const [menu, setMenu] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [lines, setLines] = useState<string[]>([]);
  const logRef = useRef<HTMLDivElement>(null);
  const pointer = usePointerSource();

  useEffect(() => {
    api.onState(setState);
    api.onLog((l) => setLines((prev) => [...prev.slice(-400), l]));
  }, [api]);

  const go = (id: string) => {
    setOpen(id);
    if (id) setHot(id);
    setMenu(false);
    api.selectGame(id);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && e.code === "KeyD") setLogOpen((v) => !v);
      if (e.key === "Escape") (menu ? setMenu(false) : open && go(""));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [lines, logOpen]);

  const game = state.games.find((g) => g.id === open);
  const shown = (game?.id ?? hot) as GameId;
  const lit = state.games.find((g) => g.id === shown)?.snapshot?.phase === "active";

  return (
    <MotionConfig reducedMotion="user">
      <PointerCtx.Provider value={pointer}>
        <div className="app" style={{ ["--c" as string]: ART[shown].color }}>
          <Scene game={shown} lit={lit} />

          <header className="titlebar">
            <span className="mark">𝒗𝒂𝒅𝒊𝒎𝟒𝒊𝒄𝒉</span>
            <div className="drag" onMouseDown={(e) => e.button === 0 && api.windowAction("drag")} />
            <motion.button className={`tb-btn ${menu ? "act" : ""}`} aria-label="Настройки" aria-expanded={menu}
              onClick={() => setMenu((v) => !v)} animate={{ rotate: menu ? 60 : 0 }}>
              {Icon.gear}
            </motion.button>
            <button className="tb-btn" aria-label="Свернуть" onClick={() => api.windowAction("minimize")}>{Icon.min}</button>
            <button className="tb-btn close" aria-label="Закрыть" onClick={() => api.windowAction("close")}>{Icon.close}</button>
          </header>

          <AnimatePresence mode="wait">
            {game ? (
              <GameScreen key={game.id} game={game} state={state} api={api} onBack={() => go("")} />
            ) : (
              <Picker key="picker" games={state.games} hot={hot} onHover={setHot} onPick={go} />
            )}
          </AnimatePresence>

          <AnimatePresence>
            {menu && (
              <>
                <motion.div key="catch" className="catch" onClick={() => setMenu(false)} />
                <motion.div
                  key="pop"
                  className="pop"
                  initial={{ opacity: 0, y: -8, scale: 0.96 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: -8, scale: 0.96 }}
                  transition={{ type: "spring", stiffness: 520, damping: 32 }}
                >
                  <label className="opt">
                    <span>Автозапуск с Windows</span>
                    <Toggle label="Автозапуск с Windows" on={state.app.autostart}
                      onChange={(v) => api.setAppOption("autostart", v)} />
                  </label>
                  <label className="opt">
                    <span>Сворачивать в трей</span>
                    <Toggle label="Сворачивать в трей" on={state.app.minimizeToTray}
                      onChange={(v) => api.setAppOption("minimizeToTray", v)} />
                  </label>
                  {game?.features.autoApply && (
                    <label className="opt">
                      <span>Включать 4:3 при запуске игры</span>
                      <Toggle label="Включать 4:3 при запуске игры" on={game.options.autoApply}
                        onChange={(v) => api.setOption(game.id, "autoApply", v)} />
                    </label>
                  )}
                  <div className="ver">
                    v{state.version} · <a onClick={() => api.openLink("https://t.me/vadim4ich")}>t.me/vadim4ich</a>
                  </div>
                </motion.div>
              </>
            )}
          </AnimatePresence>

          <AnimatePresence>
            {logOpen && (
              <motion.div ref={logRef} className="log" initial={{ y: 240 }} animate={{ y: 0 }} exit={{ y: 240 }}
                transition={{ type: "spring", stiffness: 420, damping: 40 }}>
                {lines.length ? lines.map((l, i) => <div key={i}>{l}</div>) : "Лог пуст."}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </PointerCtx.Provider>
    </MotionConfig>
  );
}
