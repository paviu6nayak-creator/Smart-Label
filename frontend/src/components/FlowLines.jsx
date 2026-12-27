import { useEffect, useRef, useState } from "react";

const COLOURS = ["#3b6fd4", "#d9483b", "#3e9b63", "#e99a2c"]; // blue, red, green, orange

// Four parallel lines: down one side of the page, across in the gaps between sections.
function buildPaths(page) {
  const width = page.clientWidth;
  const wide = width > 720;
  const gutter = parseFloat(getComputedStyle(page).paddingLeft);
  const spacing = wide ? 8 : 4;
  const radius = wide ? 40 : 16;
  const left = wide ? Math.max(gutter / 2, 32) : 16;
  const right = width - left;
  const [hero, ...sections] = page.querySelectorAll(":scope > section");
  if (!hero) return [];
  // The statistics row belongs with the hero; lines cross after each later section.
  const gaps = sections
    .filter((section) => section.id)
    .slice(0, -1)
    .map((section) => section.offsetTop + section.offsetHeight + 64);
  const end = page.scrollHeight;

  return COLOURS.map((_, i) => {
    const off = (i - 1.5) * spacing;
    const bottom = hero.offsetTop + hero.offsetHeight;
    let side = right;
    // A loose sweep through the empty half of the hero
    let d = wide
      ? `M ${width * 0.68 + off * 3} 0 C ${width * 0.62 + off * 3} ${bottom * 0.45}, ${width * 0.96 + off} ${bottom * 0.4}, ${right + off} ${bottom}`
      : `M ${right + off} 0 V ${bottom}`;
    for (const gap of gaps) {
      const next = side === right ? left : right;
      const towards = next > side ? 1 : -1;
      const y = gap - towards * off;
      d +=
        ` V ${y - radius} Q ${side + off} ${y}, ${side + off + towards * radius} ${y}` +
        ` H ${next + off - towards * radius} Q ${next + off} ${y}, ${next + off} ${y + radius}`;
      side = next;
    }
    return `${d} V ${end}`;
  });
}

function FlowLines() {
  const svgRef = useRef(null);
  const [paths, setPaths] = useState([]);

  useEffect(() => {
    const page = svgRef.current.parentElement;
    const observer = new ResizeObserver(() => setPaths(buildPaths(page)));
    observer.observe(page);
    return () => observer.disconnect();
  }, []);

  // Draw each line down to a point a little below the middle of the screen
  useEffect(() => {
    const svg = svgRef.current;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const lines = [...svg.querySelectorAll("path")].map((path) => {
      const length = path.getTotalLength();
      const samples = Array.from({ length: 601 }, (_, i) => {
        const at = (length * i) / 600;
        return [at, path.getPointAtLength(at).y];
      });
      path.style.strokeDasharray = `${length}`;
      return { path, length, samples };
    });

    let frame = 0;
    const draw = () => {
      frame = 0;
      const reach = window.scrollY - svg.parentElement.offsetTop + window.innerHeight * 0.75;
      const atEnd = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 8;
      lines.forEach(({ path, length, samples }, i) => {
        const hit = samples.find(([, y]) => y > reach - i * 24);
        const drawn = still || atEnd || !hit ? length : hit[0];
        path.style.strokeDashoffset = `${length - drawn}`;
      });
    };
    const onScroll = () => {
      frame ||= requestAnimationFrame(draw);
    };
    draw();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  }, [paths]);

  return (
    <svg className="flow-lines" ref={svgRef} aria-hidden="true">
      {paths.map((d, i) => (
        <path key={COLOURS[i]} d={d} stroke={COLOURS[i]} />
      ))}
    </svg>
  );
}

export default FlowLines;
