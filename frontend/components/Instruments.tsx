/** A simplified primary flight display: speed on the left, attitude centred, height right. */
export function Instruments(p: {
  speed: number; height: number; pitch: number; roll: number; heading: number;
  vs: number; reference: number;
}) {
  const clampPitch = Math.max(-25, Math.min(25, p.pitch));
  const tape = (value: number, step: number, px: number, mid: number) => {
    const first = Math.ceil((value - 100 / px) / step) * step;
    return Array.from({ length: Math.floor(200 / px / step) + 1 }, (_, i) => first + i * step)
      .filter((v) => v >= 0)
      .map((v) => ({ v, y: mid - (v - value) * px }));
  };
  const text = { fill: "#fff", fontSize: 12 } as const;
  return (
    <svg
      className="pfd" viewBox="0 0 360 270" role="img"
      aria-label={`Airspeed ${Math.round(p.speed)} knots, height ${Math.round(p.height)} feet, pitch ${p.pitch.toFixed(0)} degrees, bank ${p.roll.toFixed(0)} degrees`}
    >
      <rect width="360" height="270" fill="#1b2733" />
      <clipPath id="att"><rect x="80" y="20" width="200" height="200" rx="14" /></clipPath>
      <g clipPath="url(#att)">
        <g transform={`rotate(${-p.roll} 180 120) translate(0 ${clampPitch * 4})`}>
          <rect x="-120" y="-280" width="600" height="400" fill="#2f7fc1" />
          <rect x="-120" y="120" width="600" height="400" fill="#80572f" />
          <line x1="-120" x2="480" y1="120" y2="120" stroke="#fff" strokeWidth="1.5" />
          {[-20, -10, 10, 20].map((d) => (
            <g key={d}>
              <line x1="155" x2="205" y1={120 - d * 4} y2={120 - d * 4} stroke="#fff" />
              <text x="212" y={124 - d * 4} {...text} fontSize={11}>{Math.abs(d)}</text>
            </g>
          ))}
        </g>
        <path d={`M180 26l-6 10h12z`} fill="#fff" />
        <path d="M180 38l-5 9h10z" fill="#ffd34d" transform={`rotate(${-p.roll} 180 120)`} />
      </g>
      <path d="M130 120h30l8 9M230 120h-30l-8 9" stroke="#ffd34d" strokeWidth="4" fill="none" />
      <rect x="178" y="118" width="4" height="4" fill="#ffd34d" />

      <clipPath id="ias"><rect x="8" y="20" width="62" height="200" /></clipPath>
      <rect x="8" y="20" width="62" height="200" fill="#2c3b4a" />
      <g clipPath="url(#ias)">
        {tape(p.speed, 10, 2, 120).map(({ v, y }) => (
          <g key={v}>
            <line x1="62" x2="70" y1={y} y2={y} stroke="#fff" />
            {v % 20 === 0 && <text x="56" y={y + 4} textAnchor="end" {...text}>{v}</text>}
          </g>
        ))}
        <path d={`M70 ${120 - (p.reference - p.speed) * 2}l-9 -6v12z`} fill="#ec74c4" />
      </g>
      <rect x="8" y="107" width="54" height="26" fill="#0b1218" stroke="#fff" />
      <text x="56" y="126" textAnchor="end" fill="#fff" fontSize="17">{Math.round(p.speed)}</text>

      <clipPath id="alt"><rect x="290" y="20" width="62" height="200" /></clipPath>
      <rect x="290" y="20" width="62" height="200" fill="#2c3b4a" />
      <g clipPath="url(#alt)">
        {tape(p.height, 100, 0.2, 120).map(({ v, y }) => (
          <g key={v}>
            <line x1="290" x2="298" y1={y} y2={y} stroke="#fff" />
            {v % 200 === 0 && <text x="302" y={y + 4} {...text}>{v}</text>}
          </g>
        ))}
      </g>
      <rect x="296" y="107" width="60" height="26" fill="#0b1218" stroke="#fff" />
      <text x="351" y="126" textAnchor="end" fill="#fff" fontSize="17">{Math.round(p.height / 10) * 10}</text>

      <text x="39" y="244" textAnchor="middle" {...text}>Speed, kt</text>
      <text x="180" y="244" textAnchor="middle" {...text}>
        Heading {String(Math.round((p.heading + 360) % 360)).padStart(3, "0")}°
      </text>
      <text x="321" y="244" textAnchor="middle" {...text}>Height, ft</text>
      <text x="180" y="261" textAnchor="middle" {...text}>
        {Math.abs(p.vs) < 100 ? "Level" : `${p.vs > 0 ? "Climbing" : "Descending"} ${Math.round(Math.abs(p.vs) / 50) * 50} ft/min`}
      </text>
    </svg>
  );
}
