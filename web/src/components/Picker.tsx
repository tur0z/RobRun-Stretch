import { motion, useMotionValue, useSpring, useTransform } from "motion/react";
import type { Game } from "../bridge";
import { ART } from "../game";

const row = { shown: { transition: { staggerChildren: 0.06, delayChildren: 0.15 } } };
const pop = {
  hidden: { opacity: 0, y: 30, scale: 0.9 },
  shown: { opacity: 1, y: 0, scale: 1, transition: { type: "spring", stiffness: 420, damping: 26 } },
} as const;

export function Picker({ games, hot, onHover, onPick }: {
  games: Game[];
  hot: string;
  onHover: (id: string) => void;
  onPick: (id: string) => void;
}) {
  return (
    <motion.div className="cards" variants={row} initial="hidden" animate="shown" exit={{ opacity: 0, y: 20 }}>
      {games.map((g) => (
        <Card key={g.id} game={g} hot={hot === g.id} dim={!!hot && hot !== g.id}
          onHover={() => onHover(g.id)} onPick={() => onPick(g.id)} />
      ))}
      <motion.div className="card add" variants={pop} aria-hidden>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M12 5v14M5 12h14" />
        </svg>
      </motion.div>
    </motion.div>
  );
}

function Card({ game, hot, dim, onHover, onPick }: {
  game: Game;
  hot: boolean;
  dim: boolean;
  onHover: () => void;
  onPick: () => void;
}) {
  const art = ART[game.id];
  // local tilt + parallax inside the card
  const px = useSpring(useMotionValue(0), { stiffness: 220, damping: 18 });
  const py = useSpring(useMotionValue(0), { stiffness: 220, damping: 18 });
  const rotateY = useTransform(px, (v) => v * 12);
  const rotateX = useTransform(py, (v) => -v * 12);
  const bgX = useTransform(px, (v) => v * -6);
  const heroX = useTransform(px, (v) => v * 10);
  const heroY = useTransform(py, (v) => v * 6);
  const shineX = useTransform(px, [-1, 1], ["-60%", "60%"]);
  const on = game.snapshot?.phase === "active";

  return (
    <motion.div className="card-slot" variants={pop}>
    <motion.button
      className={`card ${hot ? "hot" : ""}`}
      style={{ rotateX, rotateY, ["--c" as string]: art.color }}
      animate={{ y: hot ? -12 : 0, scale: hot ? 1.07 : 1, opacity: dim ? 0.55 : 1 }}
      transition={{ type: "spring", stiffness: 380, damping: 24 }}
      whileTap={{ scale: 0.95, transition: { duration: 0.1 } }}
      onPointerEnter={onHover}
      onFocus={onHover}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        px.set(((e.clientX - r.left) / r.width) * 2 - 1);
        py.set(((e.clientY - r.top) / r.height) * 2 - 1);
      }}
      onPointerLeave={() => {
        px.set(0);
        py.set(0);
      }}
      onClick={onPick}
      aria-label={game.name}
    >
      <motion.span className="card-bg" style={{ backgroundImage: `url(${art.bg})`, x: bgX }} />
      <motion.img className={`card-hero ${game.id}`} src={art.hero} alt="" draggable={false} style={{ x: heroX, y: heroY }} />
      <span className="card-shade" />
      {hot && <motion.span className="card-shine" style={{ x: shineX }} />}
      {on && <i className="card-on" />}
      <b>{game.name}</b>
    </motion.button>
    </motion.div>
  );
}
