import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
} from "react";
import { usePrefersReducedMotion } from "../../../hooks/usePrefersReducedMotion";

export type HeroBackdropIntensity = "full" | "reduced";

export interface HeroBackdropHandle {
  pulse: () => void;
  setRunning: (running: boolean) => void;
}

export interface HeroBackdropProps {
  intensity?: HeroBackdropIntensity;
  className?: string;
  // Settings page toggle (MotionPreferenceContext), independent of the OS
  // prefers-reduced-motion signal below -- either one being "off" renders a
  // single static frame instead of running the animation loop.
  motionEnabled?: boolean;
}

interface MatrixNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
  baseX: number;
  baseY: number;
  radius: number;
  tension: number;
  pulsePhase: number;
}

interface Shockwave {
  x: number;
  y: number;
  radius: number;
  maxRadius: number;
  power: number;
}

interface IntensityConfig {
  spacing: number;
  pointerRadius: number;
  forceMultiplier: number;
  pulseChance: number;
  maxOpacity: number;
  nodeRadius: number;
  idleLineWidth: number;
  tensionedLineWidthBase: number;
  tensionedLineWidthSlope: number;
  linkGlowBase: number;
  linkGlowSlope: number;
  linkGlowCap: number;
  haloBase: number;
  haloSlope: number;
  haloCap: number;
  nodeBoost: number;
}

// "full" is tuned for the Home hero, which backs its body text with
// translucent panels (see LandingPage.tsx) -- it assumes that protection
// and is brighter than is safe for unprotected body copy elsewhere.
const INTENSITY_CONFIG: Record<HeroBackdropIntensity, IntensityConfig> = {
  full: {
    spacing: 60,
    pointerRadius: 220,
    forceMultiplier: 1,
    pulseChance: 0.2,
    maxOpacity: 0.21,
    nodeRadius: 1.7,
    idleLineWidth: 0.85,
    tensionedLineWidthBase: 1,
    tensionedLineWidthSlope: 1.5,
    linkGlowBase: 0.2,
    linkGlowSlope: 0.5,
    linkGlowCap: 0.68,
    haloBase: 0.13,
    haloSlope: 0.3,
    haloCap: 0.42,
    nodeBoost: 0.5,
  },
  reduced: {
    spacing: 96,
    pointerRadius: 140,
    forceMultiplier: 0.3,
    pulseChance: 0.04,
    maxOpacity: 0.16,
    nodeRadius: 1.4,
    idleLineWidth: 0.65,
    tensionedLineWidthBase: 0.8,
    tensionedLineWidthSlope: 1.2,
    linkGlowBase: 0.15,
    linkGlowSlope: 0.4,
    linkGlowCap: 0.55,
    haloBase: 0.1,
    haloSlope: 0.25,
    haloCap: 0.35,
    nodeBoost: 0.4,
  },
};

function readTokenColor(varName: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
  return value || fallback;
}

function hexToRgbChannels(hex: string): string {
  const normalized = hex.replace("#", "");
  if (normalized.length !== 6) return "255, 255, 255";
  const r = parseInt(normalized.slice(0, 2), 16);
  const g = parseInt(normalized.slice(2, 4), 16);
  const b = parseInt(normalized.slice(4, 6), 16);
  return `${r}, ${g}, ${b}`;
}

export const HeroBackdrop = forwardRef<HeroBackdropHandle, HeroBackdropProps>(
  function HeroBackdrop({ intensity = "full", className = "", motionEnabled = true }, ref) {
    const containerRef = useRef<HTMLDivElement | null>(null);
    const canvasRef = useRef<HTMLCanvasElement | null>(null);

    const prefersReducedMotion = usePrefersReducedMotion() || !motionEnabled;
    const isIntersectingRef = useRef(true);
    const isTabVisibleRef = useRef(true);
    const isRunningRef = useRef(true);

    const nodesRef = useRef<MatrixNode[]>([]);
    const shockwavesRef = useRef<Shockwave[]>([]);
    const dimensionsRef = useRef({ width: 0, height: 0, cols: 0, rows: 0, spacing: 52 });
    const pointerRef = useRef({ x: -2000, y: -2000, isDown: false });
    const configRef = useRef<IntensityConfig>(INTENSITY_CONFIG[intensity]);

    useEffect(() => {
      configRef.current = INTENSITY_CONFIG[intensity];
    }, [intensity]);

    const buildLattice = useCallback((width: number, height: number) => {
      const spacing = configRef.current.spacing;
      const cols = Math.ceil(width / spacing) + 1;
      const rows = Math.ceil(height / spacing) + 1;
      const nodes: MatrixNode[] = [];

      for (let c = 0; c < cols; c++) {
        for (let r = 0; r < rows; r++) {
          const x = c * spacing;
          const y = r * spacing;
          nodes.push({
            x,
            y,
            vx: 0,
            vy: 0,
            baseX: x,
            baseY: y,
            radius: configRef.current.nodeRadius,
            tension: 0,
            pulsePhase: Math.random() * Math.PI * 2,
          });
        }
      }

      dimensionsRef.current = { width, height, cols, rows, spacing };
      nodesRef.current = nodes;
    }, []);

    useImperativeHandle(ref, () => ({
      pulse: () => {
        const { width, height } = dimensionsRef.current;
        shockwavesRef.current.push({
          x: width / 2,
          y: height / 2,
          radius: 10,
          maxRadius: Math.max(width, height) * 0.85,
          power: 1.2,
        });
      },
      setRunning: (running: boolean) => {
        isRunningRef.current = running;
      },
    }));

    useEffect(() => {
      const container = containerRef.current;
      const canvas = canvasRef.current;
      if (!container || !canvas) return;

      const ctx = canvas.getContext("2d", { alpha: false });
      if (!ctx) return;

      // Paints one motionless frame from the lattice's current state. Only
      // ever called from inside the resize observer below, so it always
      // runs *after* buildLattice() has populated real node positions --
      // never against the 0x0 / empty-nodes state that exists before the
      // observer's first (always-asynchronous) callback fires.
      const drawStaticFrame = () => {
        const { width, height } = dimensionsRef.current;
        const backgroundColor = readTokenColor("--color-background", "#0a0b0f");
        const nodeChannels = hexToRgbChannels(readTokenColor("--color-text-primary", "#f2f3f5"));

        ctx.fillStyle = backgroundColor;
        ctx.fillRect(0, 0, width, height);

        for (const n of nodesRef.current) {
          ctx.fillStyle = `rgba(${nodeChannels}, ${configRef.current.maxOpacity * 0.8})`;
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.radius, 0, Math.PI * 2);
          ctx.fill();
        }
      };

      const resizeObserver = new ResizeObserver((entries) => {
        for (const entry of entries) {
          const rect = entry.contentRect;
          const dpr = Math.min(window.devicePixelRatio || 1, 2);

          // Mutating canvas.width/height clears the bitmap, so any
          // previously-painted static frame is wiped out right here -- the
          // repaint below is what makes reduced motion survive a resize.
          canvas.width = Math.floor(rect.width * dpr);
          canvas.height = Math.floor(rect.height * dpr);
          canvas.style.width = `${rect.width}px`;
          canvas.style.height = `${rect.height}px`;

          ctx.setTransform(1, 0, 0, 1, 0, 0);
          ctx.scale(dpr, dpr);
          buildLattice(rect.width, rect.height);

          if (prefersReducedMotion) {
            drawStaticFrame();
          }
        }
      });

      resizeObserver.observe(container);
      return () => resizeObserver.disconnect();
    }, [buildLattice, prefersReducedMotion]);

    useEffect(() => {
      const container = containerRef.current;
      if (!container || typeof IntersectionObserver === "undefined") return;

      const observer = new IntersectionObserver(([entry]) => {
        isIntersectingRef.current = entry.isIntersecting;
      });
      observer.observe(container);
      return () => observer.disconnect();
    }, []);

    useEffect(() => {
      const handleVisibility = () => {
        isTabVisibleRef.current = !document.hidden;
      };
      document.addEventListener("visibilitychange", handleVisibility);
      return () => document.removeEventListener("visibilitychange", handleVisibility);
    }, []);

    useEffect(() => {
      // Reduced motion is fully handled by the resize-observer effect above
      // (initial paint + repaint on every resize) -- there is no RAF loop
      // to start in that case.
      if (prefersReducedMotion) return;

      const canvas = canvasRef.current;
      if (!canvas) return;

      const ctx = canvas.getContext("2d", { alpha: false });
      if (!ctx) return;

      let animId = 0;
      let lastTime = performance.now();

      const render = (now: number) => {
        const dt = Math.min((now - lastTime) / 1000, 0.033);
        lastTime = now;

        if (!isRunningRef.current || !isIntersectingRef.current || !isTabVisibleRef.current) {
          animId = requestAnimationFrame(render);
          return;
        }

        const { width, height, cols, rows, spacing } = dimensionsRef.current;
        const nodes = nodesRef.current;
        const shockwaves = shockwavesRef.current;
        const pointer = pointerRef.current;
        const config = configRef.current;

        const backgroundColor = readTokenColor("--color-background", "#0a0b0f");
        const nodeChannels = hexToRgbChannels(readTokenColor("--color-text-primary", "#f2f3f5"));
        const accentChannels = hexToRgbChannels(readTokenColor("--color-accent", "#6d7bf7"));

        ctx.fillStyle = backgroundColor;
        ctx.fillRect(0, 0, width, height);

        for (let s = shockwaves.length - 1; s >= 0; s--) {
          const sw = shockwaves[s];
          sw.radius += 400 * dt;
          sw.power *= Math.pow(0.12, dt);
          if (sw.radius > sw.maxRadius || sw.power < 0.01) {
            shockwaves.splice(s, 1);
          }
        }

        const SPRING_K = 26;
        const DAMPING = 0.85;

        for (const n of nodes) {
          n.pulsePhase += dt * 3.2;

          const dx = pointer.x - n.x;
          const dy = pointer.y - n.y;
          const dist = Math.sqrt(dx * dx + dy * dy);

          if (dist < config.pointerRadius && dist > 0) {
            const ratio = 1 - dist / config.pointerRadius;
            const force = ratio * 1600 * config.forceMultiplier;
            const angle = Math.atan2(dy, dx);
            n.vx -= Math.cos(angle) * force * dt;
            n.vy -= Math.sin(angle) * force * dt;
            n.tension = Math.min(1, n.tension + ratio * 0.5);
          }

          for (const sw of shockwaves) {
            const swDx = n.x - sw.x;
            const swDy = n.y - sw.y;
            const swDist = Math.sqrt(swDx * swDx + swDy * swDy);
            const delta = Math.abs(swDist - sw.radius);

            if (delta < 55) {
              const force = (1 - delta / 55) * sw.power * 2800 * config.forceMultiplier;
              const angle = Math.atan2(swDy, swDx);
              n.vx += Math.cos(angle) * force * dt;
              n.vy += Math.sin(angle) * force * dt;
              n.tension = 1.0;
            }
          }

          const hx = n.baseX - n.x;
          const hy = n.baseY - n.y;
          n.vx += hx * SPRING_K * dt;
          n.vy += hy * SPRING_K * dt;

          n.vx *= DAMPING;
          n.vy *= DAMPING;
          n.x += n.vx * dt * 60;
          n.y += n.vy * dt * 60;

          n.tension = Math.max(0, n.tension - dt * 0.9);
        }

        if (Math.random() < config.pulseChance * dt * 30) {
          const idx = Math.floor(Math.random() * nodes.length);
          shockwaves.push({
            x: nodes[idx]?.x ?? 0,
            y: nodes[idx]?.y ?? 0,
            radius: 4,
            maxRadius: spacing * 3,
            power: 0.5,
          });
        }

        for (let c = 0; c < cols; c++) {
          for (let r = 0; r < rows; r++) {
            const idx = c * rows + r;
            const n = nodes[idx];
            if (!n) continue;

            if (c < cols - 1) {
              const nr = nodes[(c + 1) * rows + r];
              if (nr) drawLatticeLink(ctx, n, nr, spacing, nodeChannels, config);
            }
            if (r < rows - 1) {
              const nd = nodes[c * rows + (r + 1)];
              if (nd) drawLatticeLink(ctx, n, nd, spacing, nodeChannels, config);
            }
          }
        }

        for (const n of nodes) {
          const dx = pointer.x - n.x;
          const dy = pointer.y - n.y;
          const dist = Math.sqrt(dx * dx + dy * dy);
          const isNear = dist < config.pointerRadius;

          const currentRadius = isNear
            ? n.radius * 2.2 + n.tension * 1.5
            : n.radius + Math.sin(n.pulsePhase) * 0.25;

          if (isNear || n.tension > 0.1) {
            ctx.fillStyle = `rgba(${accentChannels}, ${Math.min(config.haloCap, config.haloBase + n.tension * config.haloSlope)})`;
            ctx.beginPath();
            ctx.arc(n.x, n.y, currentRadius * 2.2, 0, Math.PI * 2);
            ctx.fill();
          }

          ctx.fillStyle = isNear || n.tension > 0.1
            ? `rgba(${accentChannels}, ${config.maxOpacity + config.nodeBoost})`
            : `rgba(${nodeChannels}, ${config.maxOpacity})`;

          ctx.beginPath();
          ctx.arc(n.x, n.y, Math.max(0.8, currentRadius), 0, Math.PI * 2);
          ctx.fill();
        }

        animId = requestAnimationFrame(render);
      };

      animId = requestAnimationFrame(render);
      return () => cancelAnimationFrame(animId);
    }, [prefersReducedMotion]);

    // The container is `pointer-events-none` (it must never intercept clicks
    // meant for real UI above it), which also means it's invisible to hit
    // testing -- a React onMouseMove prop here would simply never fire. A
    // window-level listener tracks the cursor regardless of what's on top.
    useEffect(() => {
      if (prefersReducedMotion) return;

      const handlePointerMove = (event: PointerEvent) => {
        const container = containerRef.current;
        if (!container) return;
        const rect = container.getBoundingClientRect();
        pointerRef.current.x = event.clientX - rect.left;
        pointerRef.current.y = event.clientY - rect.top;
      };

      window.addEventListener("pointermove", handlePointerMove);
      return () => window.removeEventListener("pointermove", handlePointerMove);
    }, [prefersReducedMotion]);

    return (
      <div
        ref={containerRef}
        aria-hidden="true"
        className={`pointer-events-none select-none overflow-hidden bg-background ${className}`}
      >
        <canvas ref={canvasRef} className="block h-full w-full" />
      </div>
    );
  },
);

function drawLatticeLink(
  ctx: CanvasRenderingContext2D,
  n1: MatrixNode,
  n2: MatrixNode,
  restLen: number,
  nodeChannels: string,
  config: IntensityConfig,
) {
  const dx = n1.x - n2.x;
  const dy = n1.y - n2.y;
  const dist = Math.sqrt(dx * dx + dy * dy);
  const stretch = Math.abs(dist - restLen) / restLen;
  const isTensioned = n1.tension > 0.05 || n2.tension > 0.05 || stretch > 0.1;

  if (isTensioned) {
    const glow = Math.max(n1.tension, n2.tension, stretch * 2);
    ctx.strokeStyle = `rgba(${nodeChannels}, ${Math.min(config.linkGlowCap, config.linkGlowBase + glow * config.linkGlowSlope)})`;
    ctx.lineWidth = config.tensionedLineWidthBase + glow * config.tensionedLineWidthSlope;
  } else {
    ctx.strokeStyle = `rgba(${nodeChannels}, ${config.maxOpacity * 0.3})`;
    ctx.lineWidth = config.idleLineWidth;
  }

  ctx.beginPath();
  ctx.moveTo(n1.x, n1.y);
  ctx.lineTo(n2.x, n2.y);
  ctx.stroke();
}

export default HeroBackdrop;
