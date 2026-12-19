import { useLayoutEffect, useState } from "react";

/** Animate the displayed value toward the saved reading, without changing the snapshot. */
export function StageNumber({ text, from = 0, delay = 0 }: {text: string; from?: number; delay?: number}) {
  const numeric = Number(text.replace(/,/g, "").replace("−", "-"));
  const digits = text.split(".")[1]?.length ?? 0;
  const [shown, setShown] = useState(text);

  useLayoutEffect(() => {
    if (!Number.isFinite(numeric) || from === numeric ||
        window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setShown(text);
      return;
    }
    const start = performance.now() + delay;
    const format = new Intl.NumberFormat("en-US", {
      useGrouping: text.includes(","), minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
    const prefix = text.startsWith("+") ? "+" : "";
    const render = (value: number) => {
      const formatted = format.format(value);
      return prefix + (text.startsWith("−") ? formatted.replace("-", "−") : formatted);
    };
    setShown(render(from));
    let request = 0;
    const update = (now: number) => {
      const t = Math.max(0, Math.min(1, (now - start) / 460));
      setShown(t === 1 ? text : render(from + (numeric - from) * (1 - (1 - t) ** 3)));
      if (t < 1) request = requestAnimationFrame(update);
    };
    request = requestAnimationFrame(update);
    return () => cancelAnimationFrame(request);
  }, [text, numeric, digits, from, delay]);

  return <span className="gs-number">
    <span className="gs-number-anchor">{text}</span>
    <span aria-hidden="true">{shown}</span>
  </span>;
}
