"use client";

import * as React from "react";

import { Orb } from "@/components/v2/Orb";
import { tickRingDrawer } from "@/components/v2/app/today/v6/OrbRing";
import { addScene } from "@/components/v2/site/home2/scene";

/**
 * The first screen's one moving thing (owner, 11 Dec 2026): the product's own voice orb, large, in its orange tick ring, speaking: the same orb the signed-in app talks with. Its box is sized in CSS (`.orb9`), so
 * nothing moves when this client-only chunk arrives; the orb takes 60% of the box it finds. The scene rests under reduced motion (components/v2/site/home2/scene.ts).
 */
export function HeroOrb() {
  const box = React.useRef<HTMLSpanElement>(null);
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const [px, setPx] = React.useState(0);
  React.useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setPx(Math.round(el.clientWidth * 0.6));
    measure();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, []);
  React.useEffect(() => {
    const el = canvas.current;
    return el ? addScene(el, tickRingDrawer(() => ({ motion: "speaking" }))) : undefined;
  }, []);
  return (
    <span ref={box} className="orb9-in">
      <canvas ref={canvas} aria-hidden="true" />
      {px > 0 ? <Orb px={px} state="speak" /> : null}
    </span>
  );
}
