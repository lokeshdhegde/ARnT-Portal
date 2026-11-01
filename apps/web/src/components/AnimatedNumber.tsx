"use client";

import React, { useEffect, useState } from "react";
import { useSettings } from "@/context/SettingsContext";

interface AnimatedNumberProps {
  value: number;
  duration?: number;
  suffix?: string;
  prefix?: string;
}

const AnimatedNumber = React.memo(function AnimatedNumber({
  value,
  duration = 800,
  suffix = "",
  prefix = "",
}: AnimatedNumberProps) {
  const { settings } = useSettings();
  const [displayValue, setDisplayValue] = useState(settings.animations ? 0 : value);

  useEffect(() => {
    if (!settings.animations) {
      setDisplayValue(value);
      return;
    }

    let start = 0;
    const end = value;
    if (start === end) {
      setDisplayValue(end);
      return;
    }

    const startTime = performance.now();
    let rafId: number;

    const update = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      // Ease out cubic
      const easeProgress = 1 - Math.pow(1 - progress, 3);
      const current = Math.floor(start + (end - start) * easeProgress);

      setDisplayValue(current);

      if (progress < 1) {
        rafId = requestAnimationFrame(update);
      } else {
        setDisplayValue(end);
      }
    };

    rafId = requestAnimationFrame(update);

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [value, duration, settings.animations]);

  return (
    <span>
      {prefix}
      {displayValue.toLocaleString()}
      {suffix}
    </span>
  );
});

export default AnimatedNumber;
