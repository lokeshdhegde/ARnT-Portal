"use client";

import { useEffect, useRef } from "react";
import { useSettings } from "@/context/SettingsContext";

export default function CinematicBackground() {
  const { settings } = useSettings();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const backgroundRef = useRef<HTMLDivElement>(null);
  const interactingRef = useRef(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const syncVisibility = () => {
      backgroundRef.current?.classList.toggle("effects-paused", document.hidden || interactingRef.current);
    };
    const prioritizeInteraction = () => {
      interactingRef.current = true;
      syncVisibility();
      clearTimeout(timer);
      timer = setTimeout(() => {
        interactingRef.current = false;
        syncVisibility();
      }, 180);
    };
    document.addEventListener("visibilitychange", syncVisibility);
    window.addEventListener("scroll", prioritizeInteraction, { passive: true });
    window.addEventListener("wheel", prioritizeInteraction, { passive: true });
    window.addEventListener("touchmove", prioritizeInteraction, { passive: true });
    window.addEventListener("keydown", prioritizeInteraction);
    syncVisibility();
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", syncVisibility);
      window.removeEventListener("scroll", prioritizeInteraction);
      window.removeEventListener("wheel", prioritizeInteraction);
      window.removeEventListener("touchmove", prioritizeInteraction);
      window.removeEventListener("keydown", prioritizeInteraction);
    };
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx || !settings.animations || settings.reducedMotion || settings.background !== "particles") return;
    const accent = "250,204,21";
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0, height = 0, frame = 0, previous = 0;
    const glowCanvas = document.createElement("canvas");
    glowCanvas.width = glowCanvas.height = 420;
    const glowContext = glowCanvas.getContext("2d");
    if (glowContext) {
      const glow = glowContext.createRadialGradient(210, 210, 0, 210, 210, 210);
      glow.addColorStop(0, `rgba(${accent},0.04)`);
      glow.addColorStop(1, "transparent");
      glowContext.fillStyle = glow;
      glowContext.fillRect(0, 0, 420, 420);
    }
    const mouse = { x: -1000, y: -1000, targetX: -1000, targetY: -1000 };
    const particles = Array.from({ length: window.innerWidth < 768 ? 8 : 12 }, () => ({
      x: Math.random(), y: Math.random(),
      vx: (Math.random() - 0.5) * 11,
      vy: (Math.random() - 0.5) * 11,
      size: Math.random() * 1.4 + 0.6,
      alpha: Math.random() * 0.35 + 0.1,
    }));
    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      const ratio = 1;
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    };
    const move = (event: PointerEvent) => {
      if (mouse.x === -1000) { mouse.x = event.clientX; mouse.y = event.clientY; }
      mouse.targetX = event.clientX;
      mouse.targetY = event.clientY;
    };
    const render = (now: number) => {
      frame = requestAnimationFrame(render);
      if (interactingRef.current || (previous && now - previous < 1000 / 24)) return;
      const delta = previous ? Math.min((now - previous) / 1000, 0.05) : 0;
      previous = now;
      ctx.clearRect(0, 0, width, height);
      mouse.x += (mouse.targetX - mouse.x) * 0.06;
      mouse.y += (mouse.targetY - mouse.y) * 0.06;
      if (mouse.x >= 0) {
        ctx.drawImage(glowCanvas, mouse.x - 210, mouse.y - 210);
      }
      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.x = (p.x + p.vx * delta / width + 1) % 1;
        p.y = (p.y + p.vy * delta / height + 1) % 1;
        ctx.beginPath();
        ctx.arc(p.x * width, p.y * height, p.size, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${accent},${p.alpha * 0.5})`;
        ctx.fill();
        for (let j = i + 1; j < particles.length; j++) {
          const other = particles[j];
          const dx = (p.x - other.x) * width, dy = (p.y - other.y) * height;
          const squared = dx * dx + dy * dy;
          if (squared >= 10000) continue;
          const distance = Math.sqrt(squared);
          ctx.beginPath();
          ctx.moveTo(p.x * width, p.y * height);
          ctx.lineTo(other.x * width, other.y * height);
          ctx.strokeStyle = `rgba(${accent},${(1 - distance / 100) * 0.045})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
      }
    };
    const sync = () => {
      cancelAnimationFrame(frame);
      previous = 0;
      if (!document.hidden && !motion.matches) frame = requestAnimationFrame(render);
      else ctx.clearRect(0, 0, width, height);
    };
    resize();
    sync();
    window.addEventListener("resize", resize, { passive: true });
    window.addEventListener("pointermove", move, { passive: true });
    document.addEventListener("visibilitychange", sync);
    motion.addEventListener("change", sync);
    return () => {
      cancelAnimationFrame(frame);
      ctx.clearRect(0, 0, width, height);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", move);
      document.removeEventListener("visibilitychange", sync);
      motion.removeEventListener("change", sync);
    };
  }, [settings.animations, settings.reducedMotion, settings.background, settings.theme]);

  return (
    <div ref={backgroundRef} className="portal-background fixed inset-0 pointer-events-none z-[-1] overflow-hidden" aria-hidden="true">
      <div className="absolute inset-0 bg-[var(--bg-primary)]" />
      <div className="ambient-orb ambient-orb-1" />
      <div className="ambient-orb ambient-orb-2" />
      {settings.background === "particles" && <>
        <div className="cinematic-grid" />
        <canvas ref={canvasRef} className="absolute inset-0 w-full h-full opacity-70" />
      </>}
      {settings.background === "orbit" && <div className="orbital-scene">
        <div className="orbital-sphere">
          {[0, 30, 60, 90, 120, 150].map(angle => <div key={angle} className="orbital-ring" style={{ transform: `rotateY(${angle}deg)` }} />)}
          <div className="orbital-equator" />
          <div className="orbital-equator orbital-equator-upper" />
          <div className="orbital-equator orbital-equator-lower" />
        </div>
      </div>}
      {settings.background === "aurora" && <div className="aurora-scene">
        <div className="aurora-ribbon" /><div className="aurora-ribbon aurora-ribbon-secondary" />
      </div>}
      {settings.background === "perspective" && <div className="perspective-scene"><div className="perspective-floor" /><div className="perspective-horizon" /></div>}
      {settings.background === "eclipse" && <div className="eclipse-scene"><div className="eclipse-halo" /><div className="eclipse-light" /></div>}
      {settings.background === "contours" && <div className="contour-scene"><div className="contour-lines">{[0,1,2,3,4,5].map(line => <span key={line} style={{inset: `${line * 32}px`}} />)}</div></div>}
      {settings.background === "prism" && <div className="prism-scene"><div className="prism-facet" /><div className="prism-facet prism-facet-second" /><div className="prism-facet prism-facet-third" /></div>}
      {settings.background === "starlight" && <div className="starlight-scene"><div className="starlight-field" /><div className="starlight-field starlight-field-secondary" /></div>}
      <div className="cinematic-grain" />
    </div>
  );
}
