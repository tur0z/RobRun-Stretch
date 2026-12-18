import { AnimatePresence, motion, useSpring, useTransform, type MotionValue } from "motion/react";
import { createContext, useContext, useEffect } from "react";
import { ART, type GameId } from "../game";

/** Pointer position over the window, -1..1 on both axes, smoothed. */
export const PointerCtx = createContext<{ x: MotionValue<number>; y: MotionValue<number> } | null>(null);

export function usePointerSource() {
  const x = useSpring(0, { stiffness: 60, damping: 18, mass: 0.6 });
  const y = useSpring(0, { stiffness: 60, damping: 18, mass: 0.6 });
  useEffect(() => {
    const move = (e: PointerEvent) => {
      x.set((e.clientX / window.innerWidth) * 2 - 1);
      y.set((e.clientY / window.innerHeight) * 2 - 1);
    };
    const leave = () => {
      x.set(0);
      y.set(0);
    };
    window.addEventListener("pointermove", move);
    document.addEventListener("pointerleave", leave);
    return () => {
      window.removeEventListener("pointermove", move);
      document.removeEventListener("pointerleave", leave);
    };
  }, [x, y]);
  return { x, y };
}

/** Shift opposite to the pointer by `depth` px: deeper layers move less. */
export function useDepth(depth: number) {
  const p = useContext(PointerCtx)!;
  const x = useTransform(p.x, (v) => -v * depth);
  const y = useTransform(p.y, (v) => -v * depth * 0.6);
  return { x, y };
}

function Layer({ depth, className, children }: { depth: number; className: string; children?: React.ReactNode }) {
  const { x, y } = useDepth(depth);
  return (
    <motion.div className={className} style={{ x, y }}>
      {children}
    </motion.div>
  );
}

/**
 * Full-window world of the selected game: background, colour glow, the character and
 * drifting dust, each on its own depth. `lit` pumps the glow when 4:3 is on.
 */
export function Scene({ game, lit = false }: { game: GameId; lit?: boolean }) {
  const art = ART[game];
  return (
    <div className="scene">
      <AnimatePresence initial={false}>
        <motion.div
          key={game}
          className="world"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.45, ease: "easeOut" }}
        >
          <Layer depth={14} className="layer bg-layer">
            <motion.div
              className={`bg ${game}`}
              style={{ backgroundImage: `url(${art.bg})` }}
              initial={{ scale: 1.12 }}
              animate={{ scale: 1.06 }}
              transition={{ duration: 1.6, ease: [0.16, 1, 0.3, 1] }}
            />
          </Layer>
          <Layer depth={26} className="layer">
            <motion.div
              className="glow"
              style={{ background: `radial-gradient(circle, ${art.color} 0%, transparent 62%)` }}
              animate={{ opacity: lit ? 0.8 : 0.5, scale: lit ? 1.08 : 1 }}
              transition={{ duration: 0.6 }}
            />
          </Layer>
          <Layer depth={44} className="layer">
            <motion.img
              className={`hero ${game}`}
              src={art.hero}
              alt=""
              draggable={false}
              style={{ filter: `drop-shadow(-16px 0 36px ${art.color}55)` }}
              initial={{ x: 140, opacity: 0 }}
              animate={{ x: 0, opacity: 1 }}
              transition={{ type: "spring", stiffness: 140, damping: 20, mass: 0.9 }}
            />
          </Layer>
        </motion.div>
      </AnimatePresence>
      <div className="vignette" />
      <Layer depth={70} className="layer dust-layer">
        <Dust />
      </Layer>
    </div>
  );
}

const MOTES = Array.from({ length: 26 }, (_, i) => {
  const r = (n: number) => ((Math.sin(i * 928.37 + n * 12.9) + 1) / 2) % 1;
  return { left: r(1) * 100, top: r(2) * 100, size: 1 + r(3) * 2.4, dur: 9 + r(4) * 10, delay: -r(5) * 12, o: 0.2 + r(6) * 0.5 };
});

function Dust() {
  return (
    <>
      {MOTES.map((m, i) => (
        <motion.i
          key={i}
          className="mote"
          style={{ left: `${m.left}%`, top: `${m.top}%`, width: m.size, height: m.size, opacity: m.o }}
          animate={{ y: [0, -40, 0], x: [0, 14, 0] }}
          transition={{ duration: m.dur, delay: m.delay, repeat: Infinity, ease: "easeInOut" }}
        />
      ))}
    </>
  );
}
