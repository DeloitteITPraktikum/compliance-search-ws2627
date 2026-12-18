function Paper({ color }: { color: string }) {
  return (
    <g>
      <path d="M56 202L260 94L464 202V208L260 317L56 208Z" stroke="#719885" fill="#d0dfd6" />
      <path d="M56 202L260 94L464 202L260 312Z" stroke="#8eb39e" fill="#fcfffa" />
      <g transform="matrix(.69 .37 -.69 .37 260 111)">
        <path d="M0 0h248" stroke="#bbd0c3" strokeWidth="2" />
        <rect x="7" y="12" width="72" height="13" fill={color} />
        <rect x="8" y="43" width="218" height="4" fill="#6b8f82" />
        {[181, 216, 199, 112, 215, 189, 208, 175, 148, 220, 114].map((w, n) => (
          <path
            key={n}
            d={`M8 ${62 + 15 * n}h${w}`}
            stroke={n === 6 ? "#86ac99" : "#b0c6bb"}
            strokeWidth={n === 6 ? 8 : 4}
          />
        ))}

        <rect x="9" y="101" width="102" height="14" fill="#ffe4a0" opacity=".92" />
      </g>
    </g>
  );
}

// The cut edges share a vanishing direction with the printed material inside.
function Glass({ edge, fill, logo = false }: { edge: string; fill: string; logo?: boolean }) {
  return (
    <>
      <path
        d="M14 202 L259 331 506 202V216L260 348 14 216Z"
        fill="url(#rl-green)"
        stroke={edge}
        strokeWidth="1.3"
      />
      <path d="M14 202 L259 331 260 348 14 216Z" fill="url(#rl-edge)" stroke={edge} strokeWidth="1.2" />
      <path d="M14 202L260 70 506 202 260 334Z" fill={fill} stroke={edge} strokeWidth="1.4" />
      <path
        d="M20 202l240 128 240-128M19 210l241 129 240-129"
        fill="none"
        stroke="#f8fff8"
        strokeOpacity=".92"
        strokeWidth="1.7"
      />
      <path
        d="M30 202L260 79 490 202 260 324Z"
        fill="none"
        stroke={edge}
        strokeOpacity=".35"
        strokeWidth="1"
      />
      <path d="M31 211l8 4m5 3 8 4m5 3 8 4" stroke={edge} fill="none" strokeWidth="2" />
      {logo && (
        <>
          <path d="M82 170L160 128 402 258 323 300Z" fill="white" opacity=".20" />
          <g transform="matrix(.9 .48 -.9 .48 260 201)">
            <rect
              x="-67"
              y="-67"
              width="134"
              height="134"
              rx="8"
              fill="#ecfbe9"
              stroke="#3b8660"
              strokeWidth="2"
            />
            <rect x="-61" y="-61" width="122" height="122" rx="6" fill="#114739" />
            <text x="0" y="36" fontFamily="Georgia,serif" textAnchor="middle" fill="#b8f46c" fontSize="110">
              §
            </text>
          </g>
          <path d="M369 157l87 46-17 9M76 191l-20 11 86 46" stroke="#539673" fill="none" strokeWidth="1.8" />
        </>
      )}
    </>
  );
}

export function GlassStack() {
  return (
    <svg viewBox="0 0 520 520" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="rl-green" x1="0" x2="1" y1="0" y2="0">
          <stop stopColor="#b5dac0" stopOpacity=".85" />
          <stop offset=".48" stopColor="#579775" />
          <stop offset=".6" stopColor="#b0d7b6" />
          <stop offset="1" stopColor="#87b69f" />
        </linearGradient>
        <linearGradient id="rl-edge" x1="0" x2="1" y1="0" y2="0">
          <stop stopColor="#c1dfba" />
          <stop offset=".35" stopColor="#f8fff8" />
          <stop offset=".8" stopColor="#9cc8a2" />
          <stop offset="1" stopColor="#e9fbe1" />
        </linearGradient>
        <linearGradient id="rl-pane" x1="0" x2="1" y1=".95" y2=".32">
          <stop stopColor="#94d5ac" stopOpacity=".75" />
          <stop offset=".3" stopColor="#dcf2d0" stopOpacity=".8" />
          <stop offset=".6" stopColor="#f6fff8" stopOpacity=".82" />
          <stop offset="1" stopColor="#9aceaf" stopOpacity=".73" />
        </linearGradient>
        <linearGradient id="rl-sheet" x1="0" x2=".95" y1="0" y2="1">
          <stop stopColor="#bfe7d2" stopOpacity=".68" />
          <stop offset=".5" stopColor="#deefd3" stopOpacity=".46" />
          <stop offset="1" stopColor="#95bba2" stopOpacity=".75" />
        </linearGradient>
        <filter id="rl-soft" x="-35%" y="-70%" width="180%" height="230%">
          <feGaussianBlur stdDeviation="17" />
        </filter>
      </defs>
      <path
        transform="translate(-8 144)"
        d="M14 202L260 70 506 202 260 334Z"
        filter="url(#rl-soft)"
        fill="#347459"
        opacity=".26"
      />
      <g stroke="#55977a" strokeDasharray="3 5" strokeWidth="1.2" strokeOpacity=".55">
        <path d="M14 135v190M506 135v190M260 1v480" />
      </g>
      <g transform="translate(0 117)">
        <Glass edge="#5d937a" fill="url(#rl-pane)" />
      </g>
      <g className="rl-bottom-page">
        <Paper color="#cab4f3" />
      </g>
      <g transform="translate(0 26)">
        <Glass edge="#6da089" fill="url(#rl-sheet)" />
      </g>
      <g className="rl-top-page">
        <Paper color="#78c5ee" />
      </g>
      <g className="rl-lid">
        <Glass edge="#417d69" fill="url(#rl-pane)" logo />
      </g>
      <path
        className="rl-edge-light"
        d="M14 203L260 335 506 203"
        fill="none"
        stroke="#91dd31"
        strokeWidth="4"
        pathLength="1"
      />
    </svg>
  );
}
