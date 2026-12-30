import { Database, BrainCircuit, ChartPie } from "lucide-react";

// Project each column onto the same isometric grid as the glass plates.
const bars = [54, 86, 72, 124, 154].map((height, i) => ({
  x: 212 + i * 49,
  y: 286 - i * 22,
  height,
}));
export function Illustration() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 640 520"
      className="w-full overflow-visible"
    >
      <defs>
        {[
          ["glass", "#e7f6ff", "#9cc7ff", "#6085ff"],
          ["edge", "#92ceff", "#3063fe", "#233ad5"],
          ["base", "#d2eaff", "#718aff", "#574cff"],
          ["bar", "#81d6ff", "#397dff", "#234bea"],
          ["side", "#458dff", "#2949f7", "#2329c0"],
          ["top", "#c3f7ff", "#90ceff", "#65a4ff"],
          ["tile", "#fff", "#f4faff", "#dce8ff"],
        ].map(([id, a, b, c]) => (
          <linearGradient
            key={id}
            id={id}
            x1="0"
            y1="0"
            x2={id === "bar" || id === "side" ? "0" : "1"}
            y2={id === "edge" ? "0" : "1"}
          >
            <stop stopColor={a} />
            <stop offset=".58" stopColor={b} />
            <stop offset="1" stopColor={c} />
          </linearGradient>
        ))}
        <filter id="shadow" x="-60%" y="-60%" width="220%" height="250%">
          <feDropShadow
            dx="0"
            dy="13"
            stdDeviation="14"
            floodColor="#2851c8"
            floodOpacity=".24"
          />
        </filter>
        <filter id="glow">
          <feGaussianBlur stdDeviation="19" />
        </filter>
        <path
          id="plate"
          d="M110 254Q94 246 110 238L302 144Q320 135 338 144L530 238Q546 246 530 254L338 350Q320 359 302 350Z"
        />
        <pattern id="grid" patternUnits="userSpaceOnUse" width="56" height="28">
          <path d="M0 0L56 28M56 0L0 28" stroke="white" opacity=".42" />
        </pattern>
      </defs>
      <ellipse
        cx="327"
        cy="414"
        rx="161"
        ry="39"
        fill="#426cff"
        opacity=".26"
        filter="url(#glow)"
      />
      <g fill="none" stroke="#789fff" strokeWidth="1.5">
        <path
          d="M98 161V222L170 258M468 213L558 167V106M533 382L475 353M192 385L101 430L11 385M509 277L577 246L643 278M152 320L67 278L-4 315"
          strokeDasharray="5 5"
        />
        <path
          d="M11 350L92 392L165 356M457 404L506 430L626 370M405 138L493 93V49M256 166L182 128V80"
          opacity=".55"
        />
      </g>
      {[
        [11, 350],
        [92, 392],
        [101, 430],
        [67, 278],
        [506, 430],
        [626, 370],
        [577, 246],
        [493, 49],
        [182, 80],
        [558, 167],
      ].map(([x, y]) => (
        <circle
          key={x}
          cx={x}
          cy={y}
          r="4.5"
          fill="#568cff"
          stroke="white"
          strokeWidth="1.8"
        />
      ))}
      {[90, 45, 0].map((dy, i) => (
        <g key={dy} transform={"translate(0," + dy + ")"} filter="url(#shadow)">
          <path
            d="M102 246V263Q102 269 110 273L302 369Q320 378 338 369L530 273Q538 269 538 263V246Z"
            fill="url(#edge)"
            opacity={i === 2 ? 1 : 0.74}
          />
          <use
            href="#plate"
            fill={i === 0 ? "url(#base)" : "url(#glass)"}
            stroke="#eefbff"
            strokeWidth="2"
          />
          <use href="#plate" fill="url(#grid)" />
          <path
            d="M118 253L304 346Q320 354 336 346L522 253"
            stroke="#fff"
            opacity=".85"
            fill="none"
          />
        </g>
      ))}
      <g stroke="#c4eaff" strokeWidth="1">
        {bars.map(({ x, y, height: h }) => (
          <g key={x} transform={"translate(" + x + " " + (y - h) + ")"}>
            <path d={"M-24 0L0 12v" + h + "l-24 -12Z"} fill="url(#bar)" />
            <path d={"M24 0L0 12v" + h + "l24 -12Z"} fill="url(#side)" />
            <path d="M-24 0L0 -12L24 0L0 12Z" fill="url(#top)" />
          </g>
        ))}
      </g>
      <path
        d="M172 204L227 146L283 141L342 77L411 36"
        stroke="#3866ff"
        strokeLinejoin="round"
        fill="none"
        strokeLinecap="round"
        strokeWidth="4"
      />
      {[
        [172, 204],
        [227, 146],
        [283, 141],
        [342, 77],
        [411, 36],
      ].map(([x, y]) => (
        <circle
          key={x}
          cx={x}
          cy={y}
          r="7"
          fill="white"
          stroke="#3866ff"
          strokeWidth="4"
        />
      ))}
      {[
        { Icon: Database, x: 95, y: 136, r: -9, color: "#326bfb" },
        { Icon: BrainCircuit, x: 557, y: 102, r: 9, color: "#714aff" },
        { Icon: ChartPie, x: 552, y: 371, r: 8, color: "#2a68fb" },
      ].map(({ Icon, x, y, r, color }) => (
        <g
          key={x}
          filter="url(#shadow)"
          transform={"translate(" + x + " " + y + ") rotate(" + r + ")"}
        >
          <rect x="-39" y="-34" width="78" height="78" rx="20" fill="#aec8ff" />
          <rect
            x="-39"
            y="-39"
            width="78"
            height="78"
            rx="20"
            fill="url(#tile)"
            stroke="white"
            strokeWidth="2"
          />
          <Icon x="-21" y="-21" size={42} strokeWidth={1.8} color={color} />
        </g>
      ))}
    </svg>
  );
}
