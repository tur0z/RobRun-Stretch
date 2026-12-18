import { AnimatePresence, motion } from "motion/react";
import type { Api, AppState, Game } from "../bridge";
import { ART, statusLine } from "../game";
import { useDepth } from "./Scene";

const col = { shown: { transition: { staggerChildren: 0.06, delayChildren: 0.12 } } };
const rise = {
  hidden: { opacity: 0, y: 18 },
  shown: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 380, damping: 28 } },
} as const;
const snap = { type: "spring", stiffness: 520, damping: 30 } as const;

export function GameScreen({ game, state, api, onBack }: { game: Game; state: AppState; api: Api; onBack: () => void }) {
  const art = ART[game.id];
  const s = game.snapshot;
  const o = game.options;
  const phase = s?.phase ?? "idle";
  const on = phase === "active";
  const busy = phase === "applying" || phase === "restoring" || phase === "launching";
  const idle = phase === "idle";
  const status = statusLine(game);
  const logo = useDepth(-10); // logo floats slightly toward the pointer, against the world

  return (
    <motion.div className="game" style={{ ["--c" as string]: art.color }} initial="hidden" animate="shown"
      exit={{ opacity: 0, x: -30, transition: { duration: 0.18 } }}>
      <motion.button className="back" onClick={onBack} aria-label="Назад к играм" variants={rise}
        whileHover={{ x: -3 }} whileTap={{ scale: 0.9 }}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="M15 5l-7 7 7 7" /></svg>
      </motion.button>

      <motion.div className="column" variants={col}>
        <motion.div className={`logo-box ${game.id}`} variants={rise} style={{ x: logo.x, y: logo.y }}>
          <motion.img src={art.logo} alt={game.name} draggable={false}
            animate={{ scale: on ? [1, 1.06, 1] : 1 }} transition={{ duration: 0.45 }} />
        </motion.div>

        <motion.button
          variants={rise}
          className={`power ${on ? "on" : ""} ${busy ? "busy" : ""}`}
          onClick={() => !(phase === "applying" || phase === "restoring") && api.toggle(game.id)}
          aria-pressed={on}
          aria-label={on ? "Выключить 4:3" : "Включить 4:3"}
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.96 }}
        >
          <motion.span className="fill" initial={false} animate={{ scaleX: on ? 1 : 0 }} transition={snap} />
          {busy && (
            <motion.span className="pulse" animate={{ opacity: [0.15, 0.5, 0.15] }}
              transition={{ duration: 1.1, repeat: Infinity }} />
          )}
          <motion.span className="label" layout transition={snap}>4:3</motion.span>
          <motion.span className="knob" layout transition={snap}>
            <motion.svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"
              animate={busy ? { rotate: 360 } : { rotate: 0 }}
              transition={busy ? { duration: 1, repeat: Infinity, ease: "linear" } : { duration: 0.2 }}>
              <path d="M12 3v8" />
              <path d="M6.3 7.5a8 8 0 1 0 11.4 0" />
            </motion.svg>
          </motion.span>
        </motion.button>

        <motion.div className="chips" variants={rise} role="radiogroup" aria-label="Разрешение">
          {state.presets.map(([w, h]) => {
            const sel = o.width === w && o.height === h;
            return (
              <motion.button key={w} role="radio" aria-checked={sel} className={`chip ${sel ? "sel" : ""}`}
                disabled={!idle && !sel} whileTap={idle ? { scale: 0.92 } : undefined}
                onClick={() => api.setOption(game.id, "resolution", [w, h])}>
                {sel && <motion.i className="chip-bg" layoutId={`chip-${game.id}`} transition={snap} />}
                <span>{w}×{h}</span>
              </motion.button>
            );
          })}
        </motion.div>

        <motion.div className="aspect" variants={rise} role="radiogroup" aria-label="Растяг">
          {[
            { v: true, label: "Растянуть на весь экран", w: 44 },
            { v: false, label: "С чёрными полосами", w: 26 },
          ].map((a) => (
            <motion.button key={String(a.v)} role="radio" aria-checked={o.stretch === a.v} aria-label={a.label}
              title={a.label} className={`asp ${o.stretch === a.v ? "sel" : ""}`} whileTap={{ scale: 0.92 }}
              onClick={() => api.setOption(game.id, "stretch", a.v)}>
              <motion.i initial={false} animate={{ width: a.w }} />
            </motion.button>
          ))}
        </motion.div>
      </motion.div>

      <AnimatePresence mode="wait">
        <motion.button
          key={status.text}
          className={`status ${status.tone}`}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.18 }}
          onClick={() => status.text === "Игра не найдена" && api.browse(game.id)}
          role="status"
        >
          <i />
          {status.text === "Игра не найдена" ? "Игра не найдена · указать путь" : status.text}
        </motion.button>
      </AnimatePresence>
    </motion.div>
  );
}
