import React, { useState, useEffect, useRef, useMemo, useCallback } from "react";

/* =================================================================
   ERAS — Practitioner Console · Draft III
   Heavier ambient VFX, hardened against render failure.

   Robustness changes vs Draft II:
   - Reveals are driven by React state + inline transitions, never by
     CSS keyframes on opacity:0. If anything fails, content is VISIBLE.
   - Error boundary prints the actual error instead of a blank screen.
   - Canvas is fully optional; the UI never depends on it.
   - Frame rate capped, loop pauses when the tab is hidden.

   VFX stack (single canvas, five layers, back to front):
     0  aurora wash      slow radial blooms, very low alpha
     1  far particles    small, dim, weak parallax
     2  lattice          cursor-reactive, mid parallax
     3  pulses           signals travelling along edges
     4  near particles   large soft bokeh, strong parallax
     5  vignette         radial darkening at the edges
   ================================================================= */

/* ---------------- error boundary ---------------- */
class Boundary extends React.Component {
  constructor(p) { super(p); this.state = { err: null }; }
  static getDerivedStateFromError(err) { return { err }; }
  render() {
    if (this.state.err) {
      return (
        <div style={{
          padding: 26, fontFamily: "ui-monospace, monospace", fontSize: 13,
          background: "#0A0C10", color: "#E8EBEF", minHeight: "100vh", lineHeight: 1.7
        }}>
          <div style={{ color: "#C2974E", marginBottom: 10 }}>Render failed</div>
          <pre style={{ whiteSpace: "pre-wrap", color: "#A2ABB5" }}>
            {String(this.state.err && this.state.err.message)}
          </pre>
          <div style={{ color: "#69727C", marginTop: 14 }}>
            Copy this message — it names the exact line that broke.
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

/* ---------------- stylesheet ---------------- */
const CSS = `
.eras {
  --void:#06070A; --base:#0A0C10; --surface:#111419; --raised:#181C22;
  --line:#262C34; --line-soft:#1C2129;
  --ink:#E8EBEF; --ink-2:#A2ABB5; --ink-3:#69727C;
  --sig:#7B96D4; --sig-dim:#2C3750;
  --pulse:#6FC7BE; --pulse-dim:#1E3A38;
  --flag:#C2974E; --flag-dim:#362D1C;
  --sans:'IBM Plex Sans',system-ui,-apple-system,sans-serif;
  --mono:'IBM Plex Mono',ui-monospace,SFMono-Regular,monospace;
  --disp:'Space Grotesk','IBM Plex Sans',system-ui,sans-serif;
  color-scheme:dark; background:var(--base); color:var(--ink);
  font-family:var(--sans); font-size:15px; line-height:1.65; min-height:100vh;
  -webkit-font-smoothing:antialiased;
}
.eras *,.eras *::before,.eras *::after{box-sizing:border-box}
.eras button,.eras input,.eras select{font:inherit;color:inherit}
.eras :focus-visible{outline:2px solid var(--sig);outline-offset:2px;border-radius:3px}
.eras .disp{font-family:var(--disp);font-weight:600;letter-spacing:-.025em;line-height:1.12}
.eras .mono{font-family:var(--mono);font-variant-numeric:tabular-nums}
.eras .eyebrow{font-family:var(--mono);font-size:10.5px;font-weight:500;letter-spacing:.16em;
  text-transform:uppercase;color:var(--ink-3)}

@keyframes eras-breathe{0%,100%{opacity:.45}50%{opacity:1}}
@keyframes eras-spin{to{transform:rotate(360deg)}}
@keyframes eras-blink{0%,45%{opacity:1}50%,100%{opacity:0}}
.eras .caret{display:inline-block;width:7px;height:15px;background:var(--pulse);
  vertical-align:-2px;margin-left:2px;animation:eras-blink 1s steps(1) infinite}
.eras .spinner{width:14px;height:14px;border:1.6px solid var(--line);border-top-color:var(--sig);
  border-radius:50%;animation:eras-spin .7s linear infinite}
.eras .live{display:inline-flex;align-items:center;gap:7px;font-family:var(--mono);font-size:10.5px;
  letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3)}
.eras .live b{width:6px;height:6px;border-radius:50%;background:var(--pulse);
  animation:eras-breathe 2.4s ease-in-out infinite}

.eras .shell{display:flex;min-height:100vh;position:relative;z-index:1}
.eras .amb{position:fixed;inset:0;z-index:0;pointer-events:none}
.eras .side{width:240px;flex-shrink:0;border-right:1px solid var(--line-soft);
  background:rgba(17,20,25,.82);backdrop-filter:blur(14px);display:flex;flex-direction:column;
  position:sticky;top:0;height:100vh;z-index:10}
.eras .brand{padding:21px 18px 18px;border-bottom:1px solid var(--line-soft)}
.eras .brand-mark{font-family:var(--disp);font-size:15px;font-weight:700;display:flex;align-items:center;gap:9px}
.eras .brand-sub{font-family:var(--mono);font-size:10px;letter-spacing:.12em;text-transform:uppercase;
  color:var(--ink-3);margin-top:5px}
.eras .nav{padding:15px 10px;flex:1;overflow-y:auto}
.eras .nav-label{padding:0 8px 8px}
.eras .nav-item{position:relative;width:100%;display:flex;align-items:center;gap:10px;padding:9px;
  border:0;background:none;border-radius:7px;color:var(--ink-2);font-size:14px;cursor:pointer;
  text-align:left;transition:background .15s,color .15s,transform .15s}
.eras .nav-item:hover{background:var(--raised);color:var(--ink);transform:translateX(2px)}
.eras .nav-item[data-on="1"]{background:var(--sig-dim);color:var(--ink)}
.eras .nav-item[data-on="1"]::before{content:'';position:absolute;left:-10px;top:9px;bottom:9px;
  width:2px;background:var(--sig);border-radius:0 2px 2px 0}
.eras .nav-item[data-on="1"] svg{color:var(--sig)}
.eras .nav-count{margin-left:auto;font-family:var(--mono);font-size:11px;color:var(--ink-3)}
.eras .side-foot{border-top:1px solid var(--line-soft);padding:12px 10px}
.eras .main{flex:1;min-width:0;display:flex;flex-direction:column;position:relative}
.eras .topbar{height:60px;flex-shrink:0;border-bottom:1px solid var(--line-soft);display:flex;
  align-items:center;gap:14px;padding:0 26px;background:rgba(10,12,16,.7);
  backdrop-filter:blur(14px);position:sticky;top:0;z-index:20}
.eras .crumb{font-size:13.5px;color:var(--ink-3)}
.eras .crumb b{color:var(--ink);font-weight:500}
.eras .page{padding:30px 26px 72px;max-width:1200px;width:100%}

.eras .card{background:rgba(17,20,25,.78);backdrop-filter:blur(10px);
  border:1px solid var(--line-soft);border-radius:12px}
.eras .card-h{padding:15px 18px;border-bottom:1px solid var(--line-soft);display:flex;align-items:center;gap:12px}
.eras .btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:9px 15px;
  border-radius:8px;border:1px solid var(--line);background:var(--raised);font-size:14px;
  font-weight:450;cursor:pointer;transition:background .15s,border-color .15s,transform .12s,opacity .15s}
.eras .btn:hover:not(:disabled){background:#212630;border-color:#343C46}
.eras .btn:active:not(:disabled){transform:translateY(1px)}
.eras .btn:disabled{opacity:.4;cursor:not-allowed}
.eras .btn-primary{background:var(--sig);border-color:var(--sig);color:#070A0D;font-weight:500}
.eras .btn-primary:hover:not(:disabled){background:#8FA6DE;border-color:#8FA6DE}
.eras .btn-ghost{background:none;border-color:transparent;color:var(--ink-2)}
.eras .btn-ghost:hover:not(:disabled){background:var(--raised);color:var(--ink)}
.eras .btn-sm{padding:6px 11px;font-size:13px}
.eras .btn-block{width:100%}
.eras .field{margin-bottom:15px}
.eras .lab{display:block;font-size:13px;color:var(--ink-2);margin-bottom:6px}
.eras .inp{width:100%;padding:10px 12px;border-radius:8px;border:1px solid var(--line);
  background:rgba(12,15,19,.85);color:var(--ink);font-size:14.5px;transition:border-color .15s,box-shadow .15s}
.eras .inp::placeholder{color:#4B535C}
.eras .inp:focus{border-color:var(--sig);outline:none;box-shadow:0 0 0 3px rgba(123,150,212,.11)}
.eras .hint{font-size:12.5px;color:var(--ink-3);margin-top:6px}
.eras .err{font-size:12.5px;color:var(--flag);margin-top:8px;display:flex;gap:6px}
.eras .chip{display:inline-flex;align-items:center;gap:6px;font-family:var(--mono);font-size:10.5px;
  letter-spacing:.06em;text-transform:uppercase;padding:3px 8px;border-radius:5px;
  border:1px solid var(--line);color:var(--ink-3);background:var(--raised)}
.eras .chip[data-tone="flag"]{color:var(--flag);border-color:var(--flag-dim);background:#1F1A11}
.eras .chip[data-tone="sig"]{color:var(--sig);border-color:var(--sig-dim);background:#12161F}
.eras .chip[data-tone="pulse"]{color:var(--pulse);border-color:var(--pulse-dim);background:#0E1A19}
.eras .band{display:flex;gap:2px;align-items:flex-end;height:16px}
.eras .band i{width:4px;border-radius:1px;background:var(--line);display:block;transform-origin:bottom;
  transition:background .35s ease,transform .35s cubic-bezier(.19,1,.22,1)}
.eras .band i[data-on="1"]{background:var(--ink-2)}
.eras .band[data-mute="1"] i[data-on="1"]{background:var(--ink-3)}
.eras table{width:100%;border-collapse:collapse}
.eras th{text-align:left;padding:11px 16px;border-bottom:1px solid var(--line-soft);
  font-family:var(--mono);font-size:10.5px;font-weight:500;letter-spacing:.13em;
  text-transform:uppercase;color:var(--ink-3)}
.eras td{padding:13px 16px;border-bottom:1px solid var(--line-soft);font-size:14px}
.eras tbody tr{cursor:pointer;transition:background .13s}
.eras tbody tr:hover{background:var(--raised)}
.eras tbody tr:last-child td{border-bottom:0}

.eras .auth{display:flex;min-height:100vh;position:relative;z-index:1}
.eras .auth-art{flex:1 1 54%;position:relative;display:flex;flex-direction:column;
  justify-content:space-between;padding:46px;min-width:0;border-right:1px solid var(--line-soft)}
.eras .auth-form{flex:1 1 46%;display:flex;align-items:center;justify-content:center;
  padding:46px 32px;min-width:0;background:rgba(10,12,16,.55);backdrop-filter:blur(20px)}
.eras .auth-inner{width:100%;max-width:376px}
.eras .seg{display:flex;gap:4px;padding:3px;background:var(--raised);border:1px solid var(--line-soft);
  border-radius:9px;margin-bottom:22px}
.eras .seg button{flex:1;padding:7px;border:0;background:none;border-radius:6px;color:var(--ink-3);
  font-size:13.5px;cursor:pointer;transition:.15s}
.eras .seg button[data-on="1"]{background:var(--surface);color:var(--ink);box-shadow:0 1px 3px rgba(0,0,0,.45)}
.eras .roles{display:grid;grid-template-columns:1fr 1fr 1fr;gap:7px}
.eras .role{padding:9px 5px;border-radius:8px;border:1px solid var(--line);background:rgba(12,15,19,.7);
  color:var(--ink-2);font-size:12.5px;cursor:pointer;transition:.15s}
.eras .role[data-on="1"]{border-color:var(--sig);background:var(--sig-dim);color:var(--ink)}
.eras .meter{display:flex;gap:3px;margin-top:8px}
.eras .meter i{height:3px;flex:1;border-radius:2px;background:var(--line);transition:background .3s}
.eras .meter i[data-on="1"]{background:var(--sig)}
.eras .demo-note{margin-top:22px;padding:12px 14px;border-radius:9px;border:1px dashed var(--line);
  background:rgba(17,20,25,.7);font-size:12.5px;color:var(--ink-3)}
.eras .demo-note code{font-family:var(--mono);color:var(--ink-2);font-size:12px}

.eras .scrim{position:fixed;inset:0;background:rgba(4,5,8,.74);z-index:40;backdrop-filter:blur(3px)}
.eras .drawer{position:fixed;top:0;right:0;bottom:0;width:min(580px,100%);
  background:rgba(17,20,25,.96);backdrop-filter:blur(20px);border-left:1px solid var(--line);
  z-index:41;display:flex;flex-direction:column}
.eras .drawer-h{padding:20px 24px;border-bottom:1px solid var(--line-soft);display:flex;gap:12px;align-items:flex-start}
.eras .drawer-b{padding:24px;overflow-y:auto;flex:1}
.eras .modal{position:fixed;top:50%;left:50%;width:min(520px,calc(100% - 32px));
  background:rgba(17,20,25,.97);backdrop-filter:blur(20px);border:1px solid var(--line);
  border-radius:14px;z-index:41;overflow:hidden;box-shadow:0 30px 80px rgba(0,0,0,.6)}
.eras .menu{position:absolute;top:46px;right:0;width:214px;z-index:30;background:var(--raised);
  border:1px solid var(--line);border-radius:10px;padding:6px;box-shadow:0 14px 36px rgba(0,0,0,.55)}
.eras .menu button{width:100%;text-align:left;padding:8px 10px;border:0;background:none;border-radius:6px;
  color:var(--ink-2);font-size:13.5px;cursor:pointer;display:flex;align-items:center;gap:9px}
.eras .menu button:hover{background:var(--surface);color:var(--ink)}
.eras .avatar{width:30px;height:30px;border-radius:50%;flex-shrink:0;display:grid;place-items:center;
  font-family:var(--mono);font-size:11px;font-weight:600;background:var(--sig-dim);color:var(--sig);
  border:1px solid #3B4863}
.eras .stat-row{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line-soft);
  border:1px solid var(--line-soft);border-radius:12px;overflow:hidden}
.eras .stat{background:rgba(17,20,25,.82);padding:16px 18px;transition:background .18s}
.eras .stat:hover{background:var(--raised)}
.eras .stat-n{font-family:var(--mono);font-size:27px;font-weight:500;letter-spacing:-.03em;margin-top:4px}
.eras .note{border-left:2px solid var(--line);padding:2px 0 2px 14px;color:var(--ink-2);
  font-size:13.5px;line-height:1.72}
.eras .disclaim{border:1px solid var(--line);background:rgba(14,17,22,.8);border-radius:9px;
  padding:15px 17px;font-size:13px;line-height:1.72;color:var(--ink-2)}
.eras .lst{margin:0;padding-left:18px}
.eras .lst li{margin-bottom:8px;color:var(--ink-2);font-size:13.5px;line-height:1.68}
.eras .empty{padding:48px 20px;text-align:center;color:var(--ink-3)}
.eras .grid2{display:grid;grid-template-columns:1.35fr 1fr;gap:18px}
.eras .stepline{position:relative;padding-left:26px;padding-bottom:18px}
.eras .stepline::before{content:'';position:absolute;left:6px;top:16px;bottom:0;width:1px;background:var(--line)}
.eras .stepline:last-child{padding-bottom:0}
.eras .stepline:last-child::before{display:none}
.eras .stepdot{position:absolute;left:0;top:4px;width:13px;height:13px;border-radius:50%;
  border:1.5px solid var(--line);background:var(--surface);transition:.3s}
.eras .stepline[data-state="run"] .stepdot{border-color:var(--pulse);animation:eras-breathe 1.3s ease-in-out infinite}
.eras .stepline[data-state="done"] .stepdot{border-color:var(--sig);background:var(--sig)}

@media (max-width:980px){
  .eras .side{display:none}
  .eras .auth-art{display:none}
  .eras .stat-row{grid-template-columns:1fr 1fr}
  .eras .grid2{grid-template-columns:1fr}
}
@media (prefers-reduced-motion:reduce){
  .eras *,.eras *::before,.eras *::after{animation:none!important;transition:none!important}
}
`;

/* ---------------- hooks ---------------- */
function useReduced() {
  const [r, setR] = useState(false);
  useEffect(() => {
    try {
      const m = window.matchMedia("(prefers-reduced-motion: reduce)");
      setR(m.matches);
      const h = e => setR(e.matches);
      m.addEventListener("change", h);
      return () => m.removeEventListener("change", h);
    } catch { /* ignore */ }
  }, []);
  return r;
}

/* Reveal: state-driven. Default opacity is 1 if anything goes wrong. */
function Rv({ d = 0, children, style }) {
  const reduced = useReduced();
  const [on, setOn] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setOn(true), d);
    return () => clearTimeout(t);
  }, [d]);
  if (reduced) return <div style={style}>{children}</div>;
  return (
    <div style={{
      opacity: on ? 1 : 0.001,
      transform: on ? "none" : "translateY(13px)",
      transition: "opacity .55s cubic-bezier(.19,1,.22,1), transform .55s cubic-bezier(.19,1,.22,1)",
      ...style,
    }}>{children}</div>
  );
}

const easeOut = t => 1 - Math.pow(1 - t, 3);

function useTween(target, ms = 900) {
  const reduced = useReduced();
  const [v, setV] = useState(target);
  useEffect(() => {
    if (reduced) { setV(target); return; }
    let raf = 0, t0 = 0;
    setV(0);
    const step = ts => {
      if (!t0) t0 = ts;
      const p = Math.min((ts - t0) / ms, 1);
      setV(target * easeOut(p));
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, ms, reduced]);
  return v;
}

const CountUp = ({ to, pad = 2 }) => {
  const v = useTween(to, 950);
  return <span>{String(Math.round(v)).padStart(pad, "0")}</span>;
};

/* ---------------- icons ---------------- */
const I = ({ d, size = 16 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>
);
const IcGrid = () => <I d={<><rect x="3" y="3" width="7" height="7" /><rect x="14" y="3" width="7" height="7" /><rect x="3" y="14" width="7" height="7" /><rect x="14" y="14" width="7" height="7" /></>} />;
const IcList = () => <I d={<><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" /></>} />;
const IcUsers = () => <I d={<><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M22 21v-2a4 4 0 0 0-3-3.87" /></>} />;
const IcNode = () => <I d={<><circle cx="12" cy="5" r="2" /><circle cx="5" cy="17" r="2" /><circle cx="19" cy="17" r="2" /><path d="M12 7v4M12 11 6.5 15.5M12 11l5.5 4.5" /></>} />;
const IcCog = () => <I d={<><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" /></>} />;
const IcOut = () => <I d={<><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" /></>} />;
const IcX = () => <I d={<><path d="M18 6L6 18M6 6l12 12" /></>} />;
const IcPlus = () => <I d={<><path d="M12 5v14M5 12h14" /></>} />;
const IcSearch = () => <I d={<><circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" /></>} />;
const IcAlert = () => <I d={<><path d="M12 9v4M12 17h.01" /><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /></>} size={13} />;
const IcCheck = () => <I d={<><path d="M20 6 9 17l-5-5" /></>} size={13} />;

/* ================= ambient field ================= */
function Field({ mode = "full" }) {
  const ref = useRef(null);
  const reduced = useReduced();

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    let ctx;
    try { ctx = canvas.getContext("2d"); } catch { return; }
    if (!ctx) return;

    const soft = mode === "soft";
    const K = soft ? 0.34 : 1;
    const SP = soft ? 62 : 46, RY_F = 0.866, R = 175;

    let raf = 0, w = 0, h = 0, alive = true;
    let grid = [], edges = [], pulses = [], far = [], near = [], blobs = [];
    let cols = 0, rows = 0;
    const P = { x: -9999, y: -9999, tx: -9999, ty: -9999 };
    const OFF = { x: 0, y: 0, tx: 0, ty: 0 };

    const rnd = (a, b) => a + Math.random() * (b - a);

    const build = () => {
      const RY = SP * RY_F;
      cols = Math.ceil(w / SP) + 4;
      rows = Math.ceil(h / RY) + 4;
      grid = [];
      for (let r = 0; r < rows; r++) {
        const row = [];
        for (let c = 0; c < cols; c++) {
          row.push({
            ox: c * SP + (r % 2 ? SP / 2 : 0) - SP * 1.5,
            oy: r * RY - RY * 1.5,
            x: 0, y: 0, near: 0, ph: Math.random() * Math.PI * 2,
          });
        }
        grid.push(row);
      }
      edges = [];
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const a = grid[r][c];
          if (c + 1 < cols) edges.push([a, grid[r][c + 1]]);
          if (r + 1 < rows) {
            edges.push([a, grid[r + 1][c]]);
            const s = r % 2 ? c + 1 : c - 1;
            if (s >= 0 && s < cols) edges.push([a, grid[r + 1][s]]);
          }
        }
      }
      pulses = [];

      const area = (w * h) / 1000;
      far = Array.from({ length: Math.min(150, Math.round(area * 0.09)) }, () => ({
        x: rnd(0, w), y: rnd(0, h), r: rnd(0.4, 1.1),
        vy: rnd(-0.05, -0.015), a: rnd(0.1, 0.32), ph: rnd(0, 6.28),
      }));
      near = Array.from({ length: Math.min(26, Math.round(area * 0.016)) }, () => ({
        x: rnd(0, w), y: rnd(0, h), r: rnd(9, 26),
        vy: rnd(-0.12, -0.04), a: rnd(0.03, 0.085), ph: rnd(0, 6.28),
        hue: Math.random() > 0.55 ? "111,199,190" : "123,150,212",
      }));
      blobs = [
        { x: w * 0.24, y: h * 0.3, r: Math.max(w, h) * 0.42, hue: "70,95,165", sp: 0.00007, ph: 0 },
        { x: w * 0.76, y: h * 0.68, r: Math.max(w, h) * 0.36, hue: "44,120,116", sp: 0.00009, ph: 2.1 },
        { x: w * 0.55, y: h * 0.12, r: Math.max(w, h) * 0.3, hue: "92,78,150", sp: 0.00006, ph: 4.4 },
      ];
    };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      const rect = canvas.getBoundingClientRect();
      w = Math.max(1, rect.width);
      h = Math.max(1, rect.height);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      build();
      draw(0);
    };

    const spawn = () => {
      if (!edges.length || pulses.length > (soft ? 5 : 16)) return;
      pulses.push({ e: edges[(Math.random() * edges.length) | 0], p: 0, v: rnd(0.005, 0.017) });
    };

    const draw = ts => {
      ctx.clearRect(0, 0, w, h);

      /* --- 0. aurora wash --- */
      for (const b of blobs) {
        const t = reduced ? 0 : ts;
        const bx = b.x + Math.cos(t * b.sp + b.ph) * w * 0.09 + OFF.x * 0.25;
        const by = b.y + Math.sin(t * b.sp * 1.3 + b.ph) * h * 0.09 + OFF.y * 0.25;
        const g = ctx.createRadialGradient(bx, by, 0, bx, by, b.r);
        g.addColorStop(0, `rgba(${b.hue},${0.13 * K})`);
        g.addColorStop(0.55, `rgba(${b.hue},${0.045 * K})`);
        g.addColorStop(1, `rgba(${b.hue},0)`);
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, w, h);
      }

      /* --- 1. far particles --- */
      for (const p of far) {
        if (!reduced) {
          p.y += p.vy;
          if (p.y < -4) { p.y = h + 4; p.x = rnd(0, w); }
        }
        const tw = reduced ? 1 : 0.6 + 0.4 * Math.sin(ts * 0.0016 + p.ph);
        ctx.fillStyle = `rgba(168,186,214,${p.a * tw * K})`;
        ctx.beginPath();
        ctx.arc(p.x + OFF.x * 0.18, p.y + OFF.y * 0.18, p.r, 0, Math.PI * 2);
        ctx.fill();
      }

      /* --- 2. lattice --- */
      const px = P.x - OFF.x * 0.6, py = P.y - OFF.y * 0.6;
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const n = grid[r][c];
          const drift = reduced ? 0 : Math.sin(ts * 0.0011 + n.ph) * 2.6;
          const vx = n.ox - px, vy = n.oy - py;
          const d = Math.hypot(vx, vy);
          let dx = 0, dy = 0;
          if (d < R && d > 0.001) {
            const f = Math.pow(1 - d / R, 2) * 21;
            dx = (vx / d) * f; dy = (vy / d) * f;
          }
          n.x = n.ox + dx + OFF.x * 0.6;
          n.y = n.oy + dy + drift + OFF.y * 0.6;
          n.near = d < R ? 1 - d / R : 0;
        }
      }
      ctx.lineWidth = 1;
      for (const [a, b] of edges) {
        const g = Math.max(a.near, b.near);
        const al = (0.035 + g * 0.44) * K;
        ctx.strokeStyle = g > 0.02 ? `rgba(123,150,212,${al})` : `rgba(118,130,146,${al})`;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const n = grid[r][c];
          if (n.near <= 0.05) continue;
          const gg = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, 7);
          gg.addColorStop(0, `rgba(123,150,212,${n.near * 0.5 * K})`);
          gg.addColorStop(1, "rgba(123,150,212,0)");
          ctx.fillStyle = gg;
          ctx.beginPath(); ctx.arc(n.x, n.y, 7, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = `rgba(170,195,240,${n.near * 0.75 * K})`;
          ctx.beginPath(); ctx.arc(n.x, n.y, 1 + n.near * 1.5, 0, Math.PI * 2); ctx.fill();
        }
      }

      /* --- 3. pulses --- */
      for (let i = pulses.length - 1; i >= 0; i--) {
        const pu = pulses[i];
        if (!reduced) pu.p += pu.v;
        if (pu.p >= 1) { pulses.splice(i, 1); continue; }
        const [a, b] = pu.e;
        const x = a.x + (b.x - a.x) * pu.p;
        const y = a.y + (b.y - a.y) * pu.p;
        const fade = Math.sin(pu.p * Math.PI);
        const g = ctx.createRadialGradient(x, y, 0, x, y, 11);
        g.addColorStop(0, `rgba(111,199,190,${0.8 * fade * K})`);
        g.addColorStop(1, "rgba(111,199,190,0)");
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(x, y, 11, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = `rgba(200,245,240,${fade * K})`;
        ctx.beginPath(); ctx.arc(x, y, 1.6, 0, Math.PI * 2); ctx.fill();
      }

      /* --- 4. near bokeh --- */
      for (const p of near) {
        if (!reduced) {
          p.y += p.vy;
          if (p.y < -p.r * 2) { p.y = h + p.r * 2; p.x = rnd(0, w); }
        }
        const bx = p.x + OFF.x * 1.5, by = p.y + OFF.y * 1.5;
        const g = ctx.createRadialGradient(bx, by, 0, bx, by, p.r);
        g.addColorStop(0, `rgba(${p.hue},${p.a * K})`);
        g.addColorStop(1, `rgba(${p.hue},0)`);
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(bx, by, p.r, 0, Math.PI * 2); ctx.fill();
      }

      /* --- crosshair --- */
      if (!soft && P.x > -1000) {
        ctx.strokeStyle = `rgba(111,199,190,${0.42 * K})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(P.x - 13, P.y); ctx.lineTo(P.x - 5, P.y);
        ctx.moveTo(P.x + 5, P.y); ctx.lineTo(P.x + 13, P.y);
        ctx.moveTo(P.x, P.y - 13); ctx.lineTo(P.x, P.y - 5);
        ctx.moveTo(P.x, P.y + 5); ctx.lineTo(P.x, P.y + 13);
        ctx.stroke();
        ctx.strokeStyle = `rgba(111,199,190,${0.15 * K})`;
        ctx.beginPath(); ctx.arc(P.x, P.y, 22, 0, Math.PI * 2); ctx.stroke();
      }

      /* --- 5. vignette --- */
      const vg = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.28, w / 2, h / 2, Math.max(w, h) * 0.78);
      vg.addColorStop(0, "rgba(6,7,10,0)");
      vg.addColorStop(1, "rgba(6,7,10,0.62)");
      ctx.fillStyle = vg;
      ctx.fillRect(0, 0, w, h);
    };

    let last = 0, acc = 0;
    const FRAME = 1000 / 40;
    const loop = ts => {
      if (!alive) return;
      raf = requestAnimationFrame(loop);
      const dt = last ? ts - last : FRAME;
      if (dt < FRAME) return;
      last = ts;
      P.x += (P.tx - P.x) * 0.14;
      P.y += (P.ty - P.y) * 0.14;
      OFF.x += (OFF.tx - OFF.x) * 0.045;
      OFF.y += (OFF.ty - OFF.y) * 0.045;
      acc += dt;
      if (acc > (soft ? 900 : 340)) { spawn(); acc = 0; }
      draw(ts);
    };

    const onMove = e => {
      const rect = canvas.getBoundingClientRect();
      P.tx = e.clientX - rect.left;
      P.ty = e.clientY - rect.top;
      OFF.tx = ((P.tx / Math.max(w, 1)) - 0.5) * -26;
      OFF.ty = ((P.ty / Math.max(h, 1)) - 0.5) * -26;
      if (reduced) { P.x = P.tx; P.y = P.ty; draw(0); }
    };
    const onLeave = () => {
      P.tx = -9999; P.ty = -9999; OFF.tx = 0; OFF.ty = 0;
      if (reduced) { P.x = -9999; P.y = -9999; draw(0); }
    };
    const onVis = () => {
      if (document.hidden) { alive = false; cancelAnimationFrame(raf); }
      else if (!reduced) { alive = true; last = 0; raf = requestAnimationFrame(loop); }
    };

    resize();
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerleave", onLeave);
    document.addEventListener("visibilitychange", onVis);
    if (!reduced) raf = requestAnimationFrame(loop);

    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [mode, reduced]);

  return <canvas ref={ref} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }} />;
}

/* ================= charts ================= */
function DomainProfile({ data }) {
  const k = useTween(1, 1000);
  const size = 220, cx = size / 2, cy = size / 2, rad = 78, n = data.length;
  const pt = (i, v) => {
    const a = (Math.PI * 2 * i) / n - Math.PI / 2;
    const r = (v / 100) * rad;
    return [cx + Math.cos(a) * r, cy + Math.sin(a) * r];
  };
  return (
    <svg viewBox={`0 0 ${size} ${size}`} width="100%" style={{ maxWidth: 260, display: "block", margin: "0 auto" }}>
      <defs>
        <radialGradient id="eras-rg" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#7B96D4" stopOpacity=".3" />
          <stop offset="100%" stopColor="#7B96D4" stopOpacity=".07" />
        </radialGradient>
      </defs>
      {[0.25, 0.5, 0.75, 1].map(f => (
        <polygon key={f} fill="none" stroke="#262C34" strokeWidth="1"
          points={data.map((_, i) => pt(i, 100 * f).join(",")).join(" ")} />
      ))}
      {data.map((_, i) => {
        const [x, y] = pt(i, 100);
        return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="#1C2129" strokeWidth="1" />;
      })}
      <polygon points={data.map((d, i) => pt(i, d.v * k).join(",")).join(" ")}
        fill="url(#eras-rg)" stroke="#7B96D4" strokeWidth="1.6" strokeLinejoin="round" />
      {data.map((d, i) => {
        const [x, y] = pt(i, d.v * k);
        return <circle key={i} cx={x} cy={y} r="2.8" fill="#6FC7BE" opacity={k} />;
      })}
      {data.map((d, i) => {
        const [x, y] = pt(i, 128);
        return (
          <text key={i} x={x} y={y} fill="#69727C" fontSize="8.5" fontFamily="IBM Plex Mono, monospace"
            textAnchor={Math.abs(x - cx) < 6 ? "middle" : x > cx ? "start" : "end"}
            dominantBaseline="middle" letterSpacing="0.8">{d.k}</text>
        );
      })}
    </svg>
  );
}

function Trend({ series }) {
  const k = useTween(1, 1250);
  const w = 560, h = 130, pad = 8;
  const max = Math.max(...series) * 1.25 || 1;
  const step = (w - pad * 2) / (series.length - 1);
  const all = series.map((v, i) => [pad + i * step, h - pad - (v / max) * (h - pad * 2)]);
  const cut = Math.max(2, Math.ceil(all.length * k));
  const pts = all.slice(0, cut);
  const line = pts.map((p, i) => (i ? `L${p[0]},${p[1]}` : `M${p[0]},${p[1]}`)).join(" ");
  const area = `${line} L${pts[pts.length - 1][0]},${h} L${pts[0][0]},${h} Z`;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" style={{ display: "block" }}>
      <defs>
        <linearGradient id="eras-tg" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#7B96D4" stopOpacity=".3" />
          <stop offset="100%" stopColor="#7B96D4" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill="url(#eras-tg)" />
      <path d={line} fill="none" stroke="#7B96D4" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      {pts.map((p, i) => (
        <circle key={i} cx={p[0]} cy={p[1]} r="2.4" fill="#0A0C10" stroke="#6FC7BE" strokeWidth="1.4" />
      ))}
    </svg>
  );
}

function Band({ value, muted }) {
  const reduced = useReduced();
  const filled = Math.round((value / 100) * 10);
  const [step, setStep] = useState(reduced ? 10 : 0);
  useEffect(() => {
    if (reduced) { setStep(10); return; }
    setStep(0);
    let i = 0;
    const t = setInterval(() => { i++; setStep(i); if (i >= 10) clearInterval(t); }, 42);
    return () => clearInterval(t);
  }, [reduced, value]);
  return (
    <div className="band" data-mute={muted ? "1" : "0"} title={`${value} of 100, uncalibrated`}>
      {Array.from({ length: 10 }, (_, i) => (
        <i key={i} data-on={i < filled && i < step ? "1" : "0"}
          style={{ height: `${5 + i * 1.15}px`, transform: i < step ? "scaleY(1)" : "scaleY(.4)" }} />
      ))}
    </div>
  );
}

/* ---------------- data ---------------- */
const ACCOUNTS = [
  { email: "r.mahmood@school.edu", pass: "screening2026", name: "Rabia Mahmood", role: "Counsellor" },
  { email: "admin@school.edu", pass: "screening2026", name: "Imran Qadri", role: "Administrator" },
];
const VERDICTS = {
  insufficient: { label: "Insufficient evidence", note: "Sample could not be analysed" },
  low: { label: "Few indicators", note: "No follow-up flagged" },
  some: { label: "Some indicators", note: "Consider a second sample" },
  multiple: { label: "Multiple indicators", note: "Referral discussion suggested" },
};
const SEED = [
  {
    id: "SCR-2418", ref: "Y4 / 11", submitted: "24 Aug, 09:12", by: "Rabia Mahmood",
    verdict: "multiple", score: 68, confidence: "moderate", reviewed: false,
    inputs: ["Handwriting image", "Written sample"], flags: [],
    domains: [{ k: "FORM", v: 74 }, { k: "SPACING", v: 68 }, { k: "REVERSALS", v: 81 }, { k: "SPELLING", v: 63 }, { k: "FLUENCY", v: 52 }],
    observations: [
      "Frequent letter reversals affecting b/d and p/q across the sample.",
      "Inconsistent spacing between words, with several running together.",
      "Spelling shows phonetically plausible but non-conventional forms.",
    ],
    limitations: [
      "Single sample from one sitting; day-to-day variation not captured.",
      "Handwriting captured at an angle, which may exaggerate slant measures.",
    ],
  },
  {
    id: "SCR-2417", ref: "Y3 / 07", submitted: "24 Aug, 08:47", by: "Rabia Mahmood",
    verdict: "insufficient", score: 0, confidence: "low", reviewed: false,
    inputs: ["Handwriting image"], flags: ["Image quality inadequate", "No handwritten text found"],
    domains: [{ k: "FORM", v: 0 }, { k: "SPACING", v: 0 }, { k: "REVERSALS", v: 0 }, { k: "SPELLING", v: 0 }, { k: "FLUENCY", v: 0 }],
    observations: ["No handwriting is present in the image. The image contains only printed digital text."],
    limitations: ["The image contains only digital typography, making handwriting analysis impossible."],
  },
  {
    id: "SCR-2416", ref: "Y5 / 22", submitted: "23 Aug, 15:30", by: "Imran Qadri",
    verdict: "some", score: 41, confidence: "moderate", reviewed: true,
    inputs: ["Written sample"], flags: [],
    domains: [{ k: "FORM", v: 0 }, { k: "SPACING", v: 0 }, { k: "REVERSALS", v: 22 }, { k: "SPELLING", v: 58 }, { k: "FLUENCY", v: 47 }],
    observations: [
      "Written sample is markedly shorter than typical for the year group.",
      "Sentence structure is simple and repetitive relative to reported spoken fluency.",
    ],
    limitations: [
      "No handwriting sample provided, so motor and formation signals are absent.",
      "Text length below the threshold at which language measures stabilise.",
    ],
  },
  {
    id: "SCR-2415", ref: "Y4 / 03", submitted: "23 Aug, 11:05", by: "Rabia Mahmood",
    verdict: "low", score: 12, confidence: "moderate", reviewed: true,
    inputs: ["Handwriting image", "Written sample"], flags: [],
    domains: [{ k: "FORM", v: 14 }, { k: "SPACING", v: 9 }, { k: "REVERSALS", v: 11 }, { k: "SPELLING", v: 18 }, { k: "FLUENCY", v: 8 }],
    observations: ["Letter formation and spacing fall within the expected range for the year group."],
    limitations: ["A result of this kind does not rule out a learning difficulty."],
  },
  {
    id: "SCR-2414", ref: "Y6 / 14", submitted: "22 Aug, 16:52", by: "Imran Qadri",
    verdict: "some", score: 38, confidence: "low", reviewed: true,
    inputs: ["Handwriting image"], flags: ["Low resolution"],
    domains: [{ k: "FORM", v: 44 }, { k: "SPACING", v: 31 }, { k: "REVERSALS", v: 29 }, { k: "SPELLING", v: 0 }, { k: "FLUENCY", v: 0 }],
    observations: ["Some irregularity in letter height, though image resolution limits confidence."],
    limitations: ["Image resolution below the recommended threshold; findings are provisional."],
  },
];
const TREND = [3, 5, 4, 8, 6, 11, 9, 14, 12, 17, 15, 21];

/* ================= analysis run ================= */
const STEPS = [
  { k: "Reading sample", ms: 850 },
  { k: "Checking image quality", ms: 780 },
  { k: "Segmenting letterforms", ms: 1050 },
  { k: "Comparing against year-group range", ms: 950 },
  { k: "Assembling observations", ms: 850 },
];
const STREAM = "Frequent letter reversals affecting b/d and p/q across the sample.";

function AnalysisRun({ onClose, onDone }) {
  const reduced = useReduced();
  const [i, setI] = useState(0);
  const [text, setText] = useState("");
  const [fin, setFin] = useState(false);
  const [inn, setInn] = useState(false);

  useEffect(() => { const t = setTimeout(() => setInn(true), 10); return () => clearTimeout(t); }, []);

  useEffect(() => {
    if (reduced) { setI(STEPS.length); setText(STREAM); setFin(true); return; }
    let dead = false;
    const timers = [];
    let acc = 0;
    STEPS.forEach((s, n) => {
      acc += s.ms;
      timers.push(setTimeout(() => { if (!dead) setI(n + 1); }, acc));
    });
    for (let c = 1; c <= STREAM.length; c++) {
      timers.push(setTimeout(() => {
        if (dead) return;
        setText(STREAM.slice(0, c));
        if (c === STREAM.length) setFin(true);
      }, acc + c * 16));
    }
    return () => { dead = true; timers.forEach(clearTimeout); };
  }, [reduced]);

  return (
    <>
      <div className="scrim" onClick={fin ? onClose : undefined}
        style={{ opacity: inn ? 1 : 0, transition: "opacity .2s" }} />
      <div className="modal" role="dialog" aria-label="Analysis in progress"
        style={{
          transform: inn ? "translate(-50%,-50%)" : "translate(-50%,-46%)",
          opacity: inn ? 1 : 0,
          transition: "opacity .3s cubic-bezier(.19,1,.22,1), transform .3s cubic-bezier(.19,1,.22,1)",
        }}>
        <div className="card-h">
          <div style={{ flex: 1 }}>
            <div className="eyebrow">Live run · SCR-2419</div>
            <div className="disp" style={{ fontSize: 17, marginTop: 5 }}>
              {fin ? "Analysis complete" : "Analysing sample"}
            </div>
          </div>
          {fin ? <span className="chip" data-tone="pulse"><IcCheck />Done</span> : <div className="spinner" />}
        </div>
        <div style={{ padding: "20px 22px" }}>
          {STEPS.map((s, n) => (
            <div key={s.k} className="stepline" data-state={n < i ? "done" : n === i ? "run" : "idle"}>
              <span className="stepdot" />
              <div style={{ fontSize: 14, color: n <= i ? "var(--ink)" : "var(--ink-3)" }}>{s.k}</div>
              {n < i && <div className="mono" style={{ fontSize: 11.5, color: "var(--ink-3)" }}>ok</div>}
            </div>
          ))}
          {i >= STEPS.length && (
            <div style={{ marginTop: 8, paddingTop: 16, borderTop: "1px solid var(--line-soft)" }}>
              <div className="eyebrow" style={{ marginBottom: 8 }}>First observation</div>
              <p style={{ fontSize: 13.5, color: "var(--ink-2)", lineHeight: 1.7, minHeight: 46 }}>
                {text}{!fin && <span className="caret" />}
              </p>
            </div>
          )}
        </div>
        <div style={{ padding: "0 22px 20px", display: "flex", gap: 8 }}>
          <button className="btn btn-primary" disabled={!fin} onClick={() => { onDone(); onClose(); }}>
            Open full result
          </button>
          <button className="btn btn-ghost" onClick={onClose}>{fin ? "Close" : "Cancel"}</button>
        </div>
      </div>
    </>
  );
}

/* ---------------- auth ---------------- */
function Auth({ onIn }) {
  const [tab, setTab] = useState("in");
  const [email, setEmail] = useState("");
  const [pass, setPass] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState("Teacher");
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  const strength = useMemo(() => {
    let s = 0;
    if (pass.length >= 8) s++;
    if (pass.length >= 12) s++;
    if (/[A-Z]/.test(pass) && /[a-z]/.test(pass)) s++;
    if (/[0-9]/.test(pass) || /[^A-Za-z0-9]/.test(pass)) s++;
    return s;
  }, [pass]);

  const go = t => { setTab(t); setErr(""); setSent(false); };
  const submit = () => {
    setErr("");
    if (tab === "reset") {
      if (!email.includes("@")) return setErr("Enter the email address on your account.");
      setBusy(true); setTimeout(() => { setBusy(false); setSent(true); }, 700); return;
    }
    if (!email.includes("@")) return setErr("Enter a valid email address.");
    if (tab === "up") {
      if (name.trim().length < 2) return setErr("Enter your full name.");
      if (strength < 3) return setErr("Choose a longer password with mixed case and a number.");
      if (!agree) return setErr("You need to accept the data handling terms to continue.");
      setBusy(true);
      setTimeout(() => { setBusy(false); onIn({ name: name.trim(), email, role }); }, 800);
      return;
    }
    setBusy(true);
    setTimeout(() => {
      setBusy(false);
      const hit = ACCOUNTS.find(a => a.email === email.toLowerCase().trim() && a.pass === pass);
      if (!hit) return setErr("That email and password do not match an account.");
      onIn({ name: hit.name, email: hit.email, role: hit.role });
    }, 700);
  };
  const key = e => { if (e.key === "Enter") submit(); };

  return (
    <div style={{ position: "relative", minHeight: "100vh", background: "var(--void)" }}>
      <div className="amb" style={{ position: "absolute" }}><Field mode="full" /></div>
      <div className="auth">
        <div className="auth-art">
          <Rv d={60}>
            <div className="brand-mark">
              <span style={{ color: "var(--sig)" }}><IcNode /></span>
              Early Risk Assessment System
            </div>
            <div className="brand-sub">Practitioner console</div>
          </Rv>
          <div style={{ maxWidth: 380 }}>
            <Rv d={180}>
              <p className="disp" style={{ fontSize: 32, marginBottom: 15 }}>A signal, not a&nbsp;verdict.</p>
            </Rv>
            <Rv d={300}>
              <p style={{ color: "var(--ink-2)", fontSize: 14.5, lineHeight: 1.78 }}>
                Results are preliminary indicators drawn from handwriting and writing samples.
                Each one exists to start a conversation with a qualified educational
                psychologist — never to replace it.
              </p>
            </Rv>
            <Rv d={420} style={{ marginTop: 22 }}>
              <span className="live"><b />Model idle · gemini-3.5-flash</span>
            </Rv>
          </div>
          <Rv d={520}><div className="eyebrow">Aligned with UN SDG 4 · Quality Education</div></Rv>
        </div>

        <div className="auth-form">
          <div className="auth-inner">
            <Rv d={40}>
              <h1 className="disp" style={{ fontSize: 27, marginBottom: 6 }}>
                {tab === "in" ? "Sign in" : tab === "up" ? "Request access" : "Reset password"}
              </h1>
              <p style={{ color: "var(--ink-3)", fontSize: 13.5, marginBottom: 24 }}>
                {tab === "in" ? "Screening records are restricted to named staff."
                  : tab === "up" ? "New accounts are reviewed by an administrator before activation."
                  : "We'll send a reset link if the address matches an account."}
              </p>
            </Rv>

            {tab !== "reset" && (
              <Rv d={110}>
                <div className="seg">
                  <button data-on={tab === "in" ? "1" : "0"} onClick={() => go("in")}>Sign in</button>
                  <button data-on={tab === "up" ? "1" : "0"} onClick={() => go("up")}>Request access</button>
                </div>
              </Rv>
            )}

            {sent ? (
              <div className="card" style={{ padding: 18 }}>
                <p style={{ fontSize: 14, marginBottom: 12 }}>
                  If <b>{email}</b> belongs to an account, a reset link is on its way. It expires in 30 minutes.
                </p>
                <button className="btn btn-block" onClick={() => go("in")}>Back to sign in</button>
              </div>
            ) : (
              <Rv d={170}>
                {tab === "up" && (
                  <div className="field">
                    <label className="lab" htmlFor="v3-name">Full name</label>
                    <input id="v3-name" className="inp" value={name} onKeyDown={key}
                      onChange={e => setName(e.target.value)} placeholder="Rabia Mahmood" />
                  </div>
                )}
                <div className="field">
                  <label className="lab" htmlFor="v3-mail">Work email</label>
                  <input id="v3-mail" className="inp" type="email" value={email} onKeyDown={key}
                    onChange={e => setEmail(e.target.value)} placeholder="name@school.edu" autoComplete="username" />
                </div>
                {tab !== "reset" && (
                  <div className="field">
                    <label className="lab" htmlFor="v3-pass">Password</label>
                    <input id="v3-pass" className="inp" type="password" value={pass} onKeyDown={key}
                      onChange={e => setPass(e.target.value)} placeholder="••••••••••"
                      autoComplete={tab === "up" ? "new-password" : "current-password"} />
                    {tab === "up" && (
                      <>
                        <div className="meter">{[0, 1, 2, 3].map(n => <i key={n} data-on={n < strength ? "1" : "0"} />)}</div>
                        <div className="hint">
                          {strength < 2 ? "Too short to be useful." : strength < 3 ? "Add mixed case or a number."
                            : strength < 4 ? "Acceptable." : "Strong."}
                        </div>
                      </>
                    )}
                  </div>
                )}
                {tab === "up" && (
                  <>
                    <div className="field">
                      <span className="lab">Your role</span>
                      <div className="roles">
                        {["Teacher", "Counsellor", "Administrator"].map(r => (
                          <button key={r} type="button" className="role" data-on={role === r ? "1" : "0"}
                            onClick={() => setRole(r)}>{r}</button>
                        ))}
                      </div>
                      <div className="hint">Administrators can manage staff accounts and export records.</div>
                    </div>
                    <label style={{ display: "flex", gap: 10, alignItems: "flex-start", fontSize: 13,
                      color: "var(--ink-2)", marginBottom: 16, cursor: "pointer", lineHeight: 1.6 }}>
                      <input type="checkbox" checked={agree} onChange={e => setAgree(e.target.checked)}
                        style={{ marginTop: 4, accentColor: "#7B96D4" }} />
                      <span>I understand results are preliminary screening signals, not diagnoses, and that
                        samples are handled under the school's data policy.</span>
                    </label>
                  </>
                )}
                {err && <div className="err"><IcAlert />{err}</div>}
                <button className="btn btn-primary btn-block" onClick={submit} disabled={busy} style={{ marginTop: 8 }}>
                  {busy && <div className="spinner" style={{ borderTopColor: "#070A0D" }} />}
                  {busy ? "Working…" : tab === "in" ? "Sign in" : tab === "up" ? "Send request" : "Send reset link"}
                </button>
                <div style={{ marginTop: 14, textAlign: "center" }}>
                  <button className="btn btn-ghost btn-sm" onClick={() => go(tab === "reset" ? "in" : "reset")}>
                    {tab === "reset" ? "Back to sign in" : "Forgot your password?"}
                  </button>
                </div>
              </Rv>
            )}

            {tab === "in" && !sent && (
              <Rv d={280}>
                <div className="demo-note">
                  <b style={{ color: "var(--ink-2)" }}>Demo credentials</b><br />
                  <code>r.mahmood@school.edu</code> — counsellor<br />
                  <code>admin@school.edu</code> — administrator<br />
                  password: <code>screening2026</code>
                </div>
              </Rv>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ---------------- drawer ---------------- */
function Detail({ row, onClose, onReview }) {
  const [inn, setInn] = useState(false);
  useEffect(() => { const t = setTimeout(() => setInn(true), 10); return () => clearTimeout(t); }, []);
  useEffect(() => {
    const k = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  const v = VERDICTS[row.verdict];

  return (
    <>
      <div className="scrim" onClick={onClose} style={{ opacity: inn ? 1 : 0, transition: "opacity .2s" }} />
      <aside className="drawer" role="dialog" aria-label={`Screening ${row.id}`}
        style={{
          transform: inn ? "none" : "translateX(28px)", opacity: inn ? 1 : 0,
          transition: "opacity .28s cubic-bezier(.19,1,.22,1), transform .28s cubic-bezier(.19,1,.22,1)",
        }}>
        <div className="drawer-h">
          <div style={{ flex: 1 }}>
            <div className="eyebrow">{row.id} · {row.ref}</div>
            <h2 className="disp" style={{ fontSize: 20, marginTop: 6 }}>{v.label}</h2>
            <div style={{ color: "var(--ink-3)", fontSize: 13, marginTop: 3 }}>{v.note}</div>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close"><IcX /></button>
        </div>
        <div className="drawer-b">
          <div style={{ display: "flex", gap: 26, flexWrap: "wrap", marginBottom: 24 }}>
            <div>
              <div className="eyebrow">Preliminary score</div>
              <div style={{ display: "flex", alignItems: "center", gap: 11, marginTop: 8 }}>
                <span className="mono" style={{ fontSize: 23 }}><CountUp to={row.score} /></span>
                <Band value={row.score} muted={row.verdict === "insufficient"} />
              </div>
              <div className="hint" style={{ maxWidth: 215 }}>
                Uncalibrated. Not a probability, and not comparable between pupils.
              </div>
            </div>
            <div>
              <div className="eyebrow">Model confidence</div>
              <div style={{ marginTop: 9, fontSize: 15, textTransform: "capitalize" }}>{row.confidence}</div>
            </div>
            <div>
              <div className="eyebrow">Inputs</div>
              <div style={{ marginTop: 9, display: "flex", gap: 6, flexWrap: "wrap" }}>
                {row.inputs.map(i => <span key={i} className="chip">{i}</span>)}
              </div>
            </div>
          </div>

          <div className="card" style={{ padding: "18px 16px 10px", marginBottom: 24 }}>
            <div className="eyebrow" style={{ textAlign: "center", marginBottom: 6 }}>Signal by domain</div>
            <DomainProfile data={row.domains} />
            <p className="hint" style={{ textAlign: "center", maxWidth: 300, margin: "4px auto 0" }}>
              Relative strength of each signal within this sample only. A domain at zero means the
              sample carried no information about it.
            </p>
          </div>

          {row.flags.length > 0 && (
            <div style={{ marginBottom: 24 }}>
              <div className="eyebrow" style={{ marginBottom: 8 }}>Quality flags</div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {row.flags.map(f => <span key={f} className="chip" data-tone="flag"><IcAlert />{f}</span>)}
              </div>
            </div>
          )}

          <div style={{ marginBottom: 24 }}>
            <div className="eyebrow" style={{ marginBottom: 9 }}>Observations</div>
            <ul className="lst">{row.observations.map((o, i) => <li key={i}>{o}</li>)}</ul>
          </div>
          <div style={{ marginBottom: 24 }}>
            <div className="eyebrow" style={{ marginBottom: 9 }}>Limitations</div>
            <ul className="lst">{row.limitations.map((o, i) => <li key={i}>{o}</li>)}</ul>
          </div>

          <div className="disclaim" style={{ marginBottom: 20 }}>
            This is an experimental, non-diagnostic screening signal generated by a general-purpose
            multimodal model, not a clinically validated tool. It is not a medical or clinical
            diagnosis and must not be treated as one. Please consult a qualified educational
            psychologist or medical professional for a formal evaluation.
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn btn-primary" onClick={() => { onReview(row.id); onClose(); }} disabled={row.reviewed}>
              {row.reviewed ? "Already reviewed" : "Mark as reviewed"}
            </button>
            <button className="btn">Export as PDF</button>
            <button className="btn">Add a note</button>
          </div>
          <div className="note" style={{ marginTop: 22 }}>
            Submitted {row.submitted} by {row.by}. Sample images are processed in memory and are not
            retained after the result is generated.
          </div>
        </div>
      </aside>
    </>
  );
}

/* ---------------- pages ---------------- */
function Overview({ rows, onOpen, onRun }) {
  const pending = rows.filter(r => !r.reviewed);
  const flagged = rows.filter(r => r.flags.length > 0).length;
  const follow = rows.filter(r => r.verdict === "multiple" || r.verdict === "some").length;

  return (
    <div className="page">
      <Rv>
        <div style={{ display: "flex", alignItems: "flex-end", gap: 16, marginBottom: 26, flexWrap: "wrap" }}>
          <div style={{ flex: 1, minWidth: 220 }}>
            <div className="eyebrow">This week</div>
            <h1 className="disp" style={{ fontSize: 28, marginTop: 8 }}>Screenings awaiting review</h1>
          </div>
          <button className="btn btn-primary" onClick={onRun}><IcPlus />Run a screening</button>
        </div>
      </Rv>

      <Rv d={70}>
        <div className="stat-row" style={{ marginBottom: 20 }}>
          {[
            ["Submitted", rows.length, "since Monday"],
            ["Awaiting review", pending.length, "assigned to you"],
            ["Suggest follow-up", follow, "one or more indicators"],
            ["Quality flags", flagged, "sample unusable or degraded"],
          ].map(([l, n, s]) => (
            <div className="stat" key={l}>
              <div className="eyebrow">{l}</div>
              <div className="stat-n"><CountUp to={n} /></div>
              <div style={{ color: "var(--ink-3)", fontSize: 12.5 }}>{s}</div>
            </div>
          ))}
        </div>
      </Rv>

      <div className="grid2" style={{ marginBottom: 20 }}>
        <Rv d={130}>
          <div className="card">
            <div className="card-h">
              <span style={{ fontWeight: 500 }}>Submissions over the term</span>
              <span className="live" style={{ marginLeft: "auto" }}><b />live</span>
            </div>
            <div style={{ padding: "18px 16px 12px" }}>
              <Trend series={TREND} />
              <div className="eyebrow" style={{ marginTop: 10 }}>Week 1 → Week 12</div>
            </div>
          </div>
        </Rv>
        <Rv d={190}>
          <div className="card" style={{ height: "100%" }}>
            <div className="card-h"><span style={{ fontWeight: 500 }}>Aggregate signal</span></div>
            <div style={{ padding: "16px 14px 14px" }}>
              <DomainProfile data={[
                { k: "FORM", v: 46 }, { k: "SPACING", v: 38 }, { k: "REVERSALS", v: 52 },
                { k: "SPELLING", v: 41 }, { k: "FLUENCY", v: 33 },
              ]} />
              <p className="hint" style={{ textAlign: "center", marginTop: 2 }}>
                Averaged across this week's samples. Descriptive only.
              </p>
            </div>
          </div>
        </Rv>
      </div>

      <Rv d={250}>
        <div className="card">
          <div className="card-h">
            <span style={{ fontWeight: 500 }}>Review queue</span>
            <span className="chip" style={{ marginLeft: "auto" }}>{pending.length} open</span>
          </div>
          {pending.length === 0 ? (
            <div className="empty">
              <p style={{ marginBottom: 4 }}>The queue is clear.</p>
              <p style={{ fontSize: 13 }}>New screenings appear here as staff submit them.</p>
            </div>
          ) : (
            <table>
              <thead><tr><th>Reference</th><th>Result</th><th>Indicator</th><th>Confidence</th><th>Submitted</th></tr></thead>
              <tbody>
                {pending.map(r => (
                  <tr key={r.id} tabIndex={0} onClick={() => onOpen(r)}
                    onKeyDown={e => { if (e.key === "Enter") onOpen(r); }}>
                    <td>
                      <div className="mono" style={{ fontSize: 13 }}>{r.id}</div>
                      <div style={{ color: "var(--ink-3)", fontSize: 12.5 }}>{r.ref}</div>
                    </td>
                    <td>
                      <span style={{ fontSize: 13.5 }}>{VERDICTS[r.verdict].label}</span>
                      {r.flags.length > 0 && (
                        <div style={{ marginTop: 5 }}>
                          <span className="chip" data-tone="flag"><IcAlert />{r.flags[0]}</span>
                        </div>
                      )}
                    </td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
                        <Band value={r.score} muted={r.verdict === "insufficient"} />
                        <span className="mono" style={{ fontSize: 13, color: "var(--ink-2)" }}>{r.score}</span>
                      </div>
                    </td>
                    <td style={{ textTransform: "capitalize", color: "var(--ink-2)" }}>{r.confidence}</td>
                    <td className="mono" style={{ fontSize: 13, color: "var(--ink-3)" }}>{r.submitted}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Rv>

      <Rv d={310}>
        <div className="note" style={{ marginTop: 22, maxWidth: 660 }}>
          Scores are uncalibrated and are not comparable between pupils. Treat a high indicator as a
          prompt to look more closely, and a low one as no evidence either way.
        </div>
      </Rv>
    </div>
  );
}

function Screenings({ rows, onOpen }) {
  const [q, setQ] = useState("");
  const [f, setF] = useState("all");
  const shown = rows.filter(r => {
    if (f === "pending" && r.reviewed) return false;
    if (f === "flagged" && r.flags.length === 0) return false;
    if (!q) return true;
    const s = q.toLowerCase();
    return r.id.toLowerCase().includes(s) || r.ref.toLowerCase().includes(s) || r.by.toLowerCase().includes(s);
  });

  return (
    <div className="page">
      <Rv>
        <div style={{ marginBottom: 22 }}>
          <div className="eyebrow">All records</div>
          <h1 className="disp" style={{ fontSize: 28, marginTop: 8 }}>Screenings</h1>
        </div>
      </Rv>
      <Rv d={60}>
        <div style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap" }}>
          <div style={{ position: "relative", flex: 1, minWidth: 210 }}>
            <span style={{ position: "absolute", left: 11, top: 11, color: "var(--ink-3)" }}><IcSearch /></span>
            <input className="inp" style={{ paddingLeft: 34 }} value={q} onChange={e => setQ(e.target.value)}
              placeholder="Search by reference, year group or staff member" />
          </div>
          <div className="seg" style={{ margin: 0, width: 290 }}>
            {[["all", "All"], ["pending", "Awaiting"], ["flagged", "Flagged"]].map(([k, l]) => (
              <button key={k} data-on={f === k ? "1" : "0"} onClick={() => setF(k)}>{l}</button>
            ))}
          </div>
        </div>
      </Rv>
      <Rv d={110}>
        <div className="card">
          {shown.length === 0 ? (
            <div className="empty">
              <p style={{ marginBottom: 4 }}>No screenings match that.</p>
              <p style={{ fontSize: 13 }}>Try a shorter search, or clear the filter.</p>
            </div>
          ) : (
            <table>
              <thead><tr><th>Reference</th><th>Result</th><th>Indicator</th><th>Status</th><th>Submitted by</th></tr></thead>
              <tbody>
                {shown.map(r => (
                  <tr key={r.id} tabIndex={0} onClick={() => onOpen(r)}
                    onKeyDown={e => { if (e.key === "Enter") onOpen(r); }}>
                    <td>
                      <div className="mono" style={{ fontSize: 13 }}>{r.id}</div>
                      <div style={{ color: "var(--ink-3)", fontSize: 12.5 }}>{r.ref}</div>
                    </td>
                    <td style={{ fontSize: 13.5 }}>{VERDICTS[r.verdict].label}</td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
                        <Band value={r.score} muted={r.verdict === "insufficient"} />
                        <span className="mono" style={{ fontSize: 13, color: "var(--ink-2)" }}>{r.score}</span>
                      </div>
                    </td>
                    <td><span className="chip" data-tone={r.reviewed ? "d" : "sig"}>
                      {r.reviewed ? "Reviewed" : "Awaiting"}</span></td>
                    <td style={{ color: "var(--ink-2)" }}>
                      {r.by}
                      <div className="mono" style={{ fontSize: 12, color: "var(--ink-3)" }}>{r.submitted}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Rv>
    </div>
  );
}

function Team({ user }) {
  const staff = [
    { n: "Rabia Mahmood", e: "r.mahmood@school.edu", r: "Counsellor", s: "Active", last: "Today, 09:12" },
    { n: "Imran Qadri", e: "admin@school.edu", r: "Administrator", s: "Active", last: "Yesterday, 16:52" },
    { n: "Sana Bilal", e: "s.bilal@school.edu", r: "Teacher", s: "Pending approval", last: "—" },
  ];
  return (
    <div className="page">
      <Rv>
        <div style={{ marginBottom: 22 }}>
          <div className="eyebrow">Access control</div>
          <h1 className="disp" style={{ fontSize: 28, marginTop: 8 }}>Staff accounts</h1>
        </div>
      </Rv>
      <Rv d={70}>
        <div className="card">
          <table>
            <thead><tr><th>Name</th><th>Role</th><th>Status</th><th>Last active</th><th /></tr></thead>
            <tbody>
              {staff.map(s => (
                <tr key={s.e} style={{ cursor: "default" }}>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <div className="avatar">{s.n.split(" ").map(x => x[0]).join("")}</div>
                      <div>{s.n}<div style={{ color: "var(--ink-3)", fontSize: 12.5 }}>{s.e}</div></div>
                    </div>
                  </td>
                  <td style={{ color: "var(--ink-2)" }}>{s.r}</td>
                  <td><span className="chip" data-tone={s.s === "Active" ? "d" : "sig"}>{s.s}</span></td>
                  <td className="mono" style={{ fontSize: 13, color: "var(--ink-3)" }}>{s.last}</td>
                  <td style={{ textAlign: "right" }}>
                    <button className="btn btn-sm btn-ghost">{s.s === "Active" ? "Manage" : "Approve"}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Rv>
      <Rv d={140}>
        <div className="note" style={{ marginTop: 18, maxWidth: 620 }}>
          Signed in as {user.name} ({user.role}). Only administrators can approve new accounts or
          change a colleague's role.
        </div>
      </Rv>
    </div>
  );
}

function Settings({ ambient, setAmbient }) {
  const [retain, setRetain] = useState("none");
  return (
    <div className="page" style={{ maxWidth: 720 }}>
      <Rv>
        <div style={{ marginBottom: 22 }}>
          <div className="eyebrow">Configuration</div>
          <h1 className="disp" style={{ fontSize: 28, marginTop: 8 }}>Settings</h1>
        </div>
      </Rv>
      <Rv d={70}>
        <div className="card" style={{ marginBottom: 18 }}>
          <div className="card-h"><span style={{ fontWeight: 500 }}>Sample retention</span></div>
          <div style={{ padding: 18 }}>
            <p style={{ color: "var(--ink-2)", fontSize: 14, marginBottom: 12 }}>
              Choose how long uploaded handwriting images are kept after a result is generated.
            </p>
            {[
              ["none", "Discard immediately", "Images exist only in memory during analysis. The default."],
              ["30", "Keep for 30 days", "Allows a second opinion on the same sample. Requires a lawful basis."],
            ].map(([k, t, d]) => (
              <label key={k} style={{ display: "flex", gap: 11, alignItems: "flex-start", padding: "10px 0", cursor: "pointer" }}>
                <input type="radio" checked={retain === k} onChange={() => setRetain(k)}
                  style={{ marginTop: 5, accentColor: "#7B96D4" }} />
                <span>
                  <span style={{ fontSize: 14.5 }}>{t}</span>
                  <span style={{ display: "block", color: "var(--ink-3)", fontSize: 13 }}>{d}</span>
                </span>
              </label>
            ))}
          </div>
        </div>
      </Rv>
      <Rv d={130}>
        <div className="card" style={{ marginBottom: 18 }}>
          <div className="card-h"><span style={{ fontWeight: 500 }}>Motion</span></div>
          <div style={{ padding: 18, display: "flex", justifyContent: "space-between", gap: 14, alignItems: "center" }}>
            <div>
              <div style={{ fontSize: 14.5 }}>Ambient background</div>
              <div style={{ color: "var(--ink-3)", fontSize: 13, maxWidth: 420 }}>
                The console already follows your system's reduced-motion setting. This turns the
                signal field off regardless, and lightens the load on older machines.
              </div>
            </div>
            <button className="btn btn-sm" onClick={() => setAmbient(a => !a)}>{ambient ? "On" : "Off"}</button>
          </div>
        </div>
      </Rv>
      <Rv d={190}>
        <div className="card">
          <div className="card-h"><span style={{ fontWeight: 500 }}>Model</span></div>
          <div style={{ padding: 18, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 14 }}>
            <div>
              <div style={{ fontSize: 14.5 }}>Analysis model</div>
              <div style={{ color: "var(--ink-3)", fontSize: 13 }}>
                A general-purpose multimodal model, not trained specifically on this task.
              </div>
            </div>
            <span className="chip mono">gemini-3.5-flash</span>
          </div>
        </div>
      </Rv>
    </div>
  );
}

/* ---------------- root ---------------- */
function Inner() {
  const [user, setUser] = useState(null);
  const [view, setView] = useState("overview");
  const [rows, setRows] = useState(SEED);
  const [open, setOpen] = useState(null);
  const [menu, setMenu] = useState(false);
  const [run, setRun] = useState(false);
  const [nonce, setNonce] = useState(0);
  const [ambient, setAmbient] = useState(true);

  useEffect(() => {
    try {
      const fid = "eras-v3-fonts";
      if (!document.getElementById(fid)) {
        const l = document.createElement("link");
        l.id = fid; l.rel = "stylesheet";
        l.href = "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;450;500;600&family=Space+Grotesk:wght@500;600;700&display=swap";
        document.head.appendChild(l);
      }
      const sid = "eras-v3-style";
      if (!document.getElementById(sid)) {
        const s = document.createElement("style");
        s.id = sid; s.textContent = CSS;
        document.head.appendChild(s);
      }
    } catch { /* styling is optional */ }
  }, []);

  const review = useCallback(id => setRows(rs => rs.map(r => r.id === id ? { ...r, reviewed: true } : r)), []);
  const nav = useCallback(v => { setView(v); setNonce(n => n + 1); }, []);

  if (!user) return <div className="eras"><Auth onIn={setUser} /></div>;

  const isAdmin = user.role === "Administrator";
  const pending = rows.filter(r => !r.reviewed).length;
  const items = [
    { k: "overview", l: "Overview", i: <IcGrid />, n: pending },
    { k: "screenings", l: "Screenings", i: <IcList />, n: rows.length },
    ...(isAdmin ? [{ k: "team", l: "Staff accounts", i: <IcUsers /> }] : []),
    { k: "settings", l: "Settings", i: <IcCog /> },
  ];
  const titles = { overview: "Overview", screenings: "Screenings", team: "Staff accounts", settings: "Settings" };
  const initials = user.name.split(" ").map(x => x[0]).join("").slice(0, 2);

  return (
    <div className="eras">
      {ambient && <div className="amb"><Field mode="soft" /></div>}
      <div className="shell">
        <nav className="side">
          <div className="brand">
            <div className="brand-mark"><span style={{ color: "var(--sig)" }}><IcNode /></span>ERAS</div>
            <div className="brand-sub">Practitioner console</div>
          </div>
          <div className="nav">
            <div className="nav-label eyebrow">Workspace</div>
            {items.map(it => (
              <button key={it.k} className="nav-item" data-on={view === it.k ? "1" : "0"} onClick={() => nav(it.k)}>
                {it.i}{it.l}
                {it.n !== undefined && <span className="nav-count">{it.n}</span>}
              </button>
            ))}
          </div>
          <div className="side-foot">
            <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "6px 8px" }}>
              <div className="avatar">{initials}</div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontSize: 13.5, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{user.name}</div>
                <div style={{ color: "var(--ink-3)", fontSize: 12 }}>{user.role}</div>
              </div>
            </div>
          </div>
        </nav>

        <div className="main">
          <header className="topbar">
            <div className="crumb">Screening&nbsp;/&nbsp;<b>{titles[view]}</b></div>
            <span className="live" style={{ marginLeft: 8 }}><b />model ready</span>
            <div style={{ marginLeft: "auto", position: "relative" }}>
              <button className="btn btn-sm btn-ghost" onClick={() => setMenu(m => !m)} aria-expanded={menu}>
                <div className="avatar" style={{ width: 24, height: 24, fontSize: 10 }}>{initials}</div>
                {user.name}
              </button>
              {menu && (
                <>
                  <div style={{ position: "fixed", inset: 0, zIndex: 25 }} onClick={() => setMenu(false)} />
                  <div className="menu">
                    <div style={{ padding: "8px 10px", borderBottom: "1px solid var(--line-soft)", marginBottom: 5 }}>
                      <div style={{ fontSize: 13.5 }}>{user.name}</div>
                      <div style={{ color: "var(--ink-3)", fontSize: 12 }}>{user.email}</div>
                    </div>
                    <button onClick={() => { nav("settings"); setMenu(false); }}><IcCog />Settings</button>
                    <button onClick={() => { setUser(null); setMenu(false); setView("overview"); }}><IcOut />Sign out</button>
                  </div>
                </>
              )}
            </div>
          </header>

          <div key={nonce}>
            {view === "overview" && <Overview rows={rows} onOpen={setOpen} onRun={() => setRun(true)} />}
            {view === "screenings" && <Screenings rows={rows} onOpen={setOpen} />}
            {view === "team" && isAdmin && <Team user={user} />}
            {view === "settings" && <Settings ambient={ambient} setAmbient={setAmbient} />}
          </div>
        </div>
      </div>

      {open && <Detail row={rows.find(r => r.id === open.id) || open} onClose={() => setOpen(null)} onReview={review} />}
      {run && <AnalysisRun onClose={() => setRun(false)} onDone={() => setOpen(SEED[0])} />}
    </div>
  );
}

export default function App() {
  return <Boundary><Inner /></Boundary>;
}