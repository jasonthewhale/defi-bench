/* Multi-line equity chart — OKX dark style.
 *
 * Time-based x axis driven by per-model `ts` arrays from data.json.
 * Auto-scales as new epochs arrive — no fixed window. The `range` prop is a
 * label from WINDOW_OPTIONS ("5M"|"1H"|...|"ALL"); screen-overview filters the
 * pill set so only windows that fit current data extent are offered. */

const RANGE_MS = {
  "5M": 5 * 60 * 1000,
  "1H": 60 * 60 * 1000,
  "6H": 6 * 60 * 60 * 1000,
  "1D": 24 * 60 * 60 * 1000,
  "1W": 7 * 24 * 60 * 60 * 1000,
  "1M": 30 * 24 * 60 * 60 * 1000,
  "ALL": Infinity,
};

function _fmtAxisDate(d, spanMs) {
  if (spanMs <= 6 * 60 * 60 * 1000) {
    return d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false });
  }
  if (spanMs <= 30 * 24 * 60 * 60 * 1000) {
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  }
  return d.toLocaleDateString("en-US", { month: "short", year: "2-digit" });
}

function _fmtTooltipDate(d, spanMs) {
  if (spanMs <= 24 * 60 * 60 * 1000) {
    return d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  }
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

function PerfChart({ models, range = "ALL", height = 380 }) {
  const wrapRef = React.useRef(null);
  const [width, setWidth] = React.useState(800);
  const [hover, setHover] = React.useState(null);

  React.useEffect(() => {
    if (!wrapRef.current) return;
    const ro = new ResizeObserver(() => { setWidth(wrapRef.current.clientWidth); });
    ro.observe(wrapRef.current);
    return () => ro.disconnect();
  }, []);

  const windowMs = RANGE_MS[range] ?? Infinity;

  // Build per-model { model, points: [{t: ms, v}] } from window.SERIES + window.TS.
  const allModelData = models.map(m => {
    const ts = (TS[m.id] || []).map(d => d.getTime());
    const vs = SERIES[m.id] || [];
    const points = ts.map((t, i) => ({ t, v: vs[i] })).filter(p => Number.isFinite(p.v));
    return { model: m, points };
  }).filter(d => d.points.length > 0);

  if (allModelData.length === 0) {
    return <div className="chart-wrap" ref={wrapRef} style={{height, color:"rgba(255,255,255,0.4)", display:"flex", alignItems:"center", justifyContent:"center"}}>No data yet — run the harness, then `python scripts/sync_frontend.py`.</div>;
  }

  // Global time bounds across visible models, then clamp to selected window.
  const tMaxAll = Math.max(...allModelData.map(d => d.points[d.points.length - 1].t));
  const tMinAll = Math.min(...allModelData.map(d => d.points[0].t));
  const tMin = windowMs === Infinity ? tMinAll : Math.max(tMinAll, tMaxAll - windowMs);
  const tMax = tMaxAll;
  const spanMs = Math.max(1, tMax - tMin);

  // Filter each series to the current window. Keep one point before tMin so
  // the line doesn't visually start mid-air at the window edge.
  const visibleSeries = allModelData.map(d => {
    const pts = d.points.filter(p => p.t >= tMin && p.t <= tMax);
    const before = d.points.filter(p => p.t < tMin).slice(-1);
    return {
      model: d.model,
      points: [...before.map(p => ({ ...p, t: tMin })), ...pts],
      rangePoints: pts.length > 0 ? pts : before, // in-window values only for y-axis
    };
  }).filter(s => s.points.length > 0);

  if (visibleSeries.length === 0) {
    return <div className="chart-wrap" ref={wrapRef} style={{height, color:"rgba(255,255,255,0.4)", display:"flex", alignItems:"center", justifyContent:"center"}}>No data in selected window.</div>;
  }

  const allValues = visibleSeries.flatMap(s => s.rangePoints.map(p => p.v));
  const rawMin = Math.min(...allValues);
  const rawMax = Math.max(...allValues);
  const rawRange = rawMax - rawMin;
  const padding = rawRange > 0 ? rawRange * 0.15 : rawMax * 0.001 || 1;
  const minV = rawMin - padding;
  const maxV = rawMax + padding;

  const ticks = [];
  const tickCount = 4;
  for (let i = 0; i <= tickCount; i++) ticks.push(minV + (maxV - minV) * (i / tickCount));

  const pad = { l: 56, r: 56, t: 16, b: 32 };
  const plotW = Math.max(100, width - pad.l - pad.r);
  const plotH = height - pad.t - pad.b;
  const xAt = (t) => pad.l + ((t - tMin) / spanMs) * plotW;
  const yAt = (v) => pad.t + plotH - ((v - minV) / (maxV - minV)) * plotH;

  const onMove = (e) => {
    const svg = wrapRef.current.querySelector("svg");
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const xRel = x - pad.l;
    if (xRel < 0 || xRel > plotW) { setHover(null); return; }
    const t = tMin + (xRel / plotW) * spanMs;
    setHover({ t });
  };
  const onLeave = () => setHover(null);

  // X-axis labels: 6 evenly spaced ticks over [tMin, tMax].
  const xLabels = [];
  const labelCount = 6;
  for (let i = 0; i < labelCount; i++) {
    const t = tMin + (i / (labelCount - 1)) * spanMs;
    xLabels.push({ t, lbl: _fmtAxisDate(new Date(t), spanMs) });
  }

  // Right-edge labels: each model's last value, with vertical stagger.
  const endLabels = visibleSeries.map(({ model, points }) => {
    const last = points[points.length - 1];
    return { model, value: last.v, t: last.t, y: yAt(last.v) };
  }).sort((a, b) => a.y - b.y);
  for (let i = 1; i < endLabels.length; i++) {
    if (endLabels[i].y - endLabels[i - 1].y < 14) endLabels[i].y = endLabels[i - 1].y + 14;
  }

  // Hover lookup: nearest point per series by absolute time delta.
  let hoverSeries = null;
  if (hover) {
    hoverSeries = visibleSeries.map(s => {
      let nearest = s.points[0];
      let bestDelta = Math.abs(nearest.t - hover.t);
      for (const p of s.points) {
        const d = Math.abs(p.t - hover.t);
        if (d < bestDelta) { bestDelta = d; nearest = p; }
      }
      return { model: s.model, point: nearest };
    }).sort((a, b) => b.point.v - a.point.v);
  }

  const fmtVal = (v) => v >= 10000 ? "$" + (v / 1000).toFixed(4) + "k" : "$" + v.toFixed(4);

  return (
    <div className="chart-wrap" ref={wrapRef}>
      <svg
        className="chart-svg"
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        onMouseMove={onMove}
        onMouseLeave={onLeave}
      >
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={pad.l} x2={width - pad.r} y1={yAt(t)} y2={yAt(t)} stroke="rgba(255,255,255,0.06)" strokeWidth="1" strokeDasharray={i === 0 ? undefined : "2,4"} />
            <text x={pad.l - 10} y={yAt(t) + 4} fontSize="11" fill="rgba(255,255,255,0.42)" textAnchor="end" fontFamily="OKX Sans TAB, sans-serif" style={{fontVariantNumeric: "tabular-nums"}}>
              {fmtVal(t)}
            </text>
          </g>
        ))}

        {xLabels.map((l, i) => (
          <text key={i} x={xAt(l.t)} y={height - 10} fontSize="11" fill="rgba(255,255,255,0.42)" textAnchor="middle" fontFamily="OKX Sans TAB, sans-serif">
            {l.lbl}
          </text>
        ))}

        {/* Lines */}
        {visibleSeries.map(({ model, points }) => {
          const lineColor = model.avatarColor || model.color;
          if (points.length === 1) {
            const p = points[0];
            return <circle key={model.id} cx={xAt(p.t)} cy={yAt(p.v)} r="3" fill={lineColor} />;
          }
          const pts = points.map(p => `${xAt(p.t)},${yAt(p.v)}`).join(" ");
          const baseW = model.lineWidth ?? 1.8;
          return (
            <polyline
              key={model.id}
              fill="none"
              stroke={lineColor}
              strokeWidth={baseW}
              strokeLinecap="round"
              strokeLinejoin="round"
              points={pts}
              opacity={hover ? 0.95 : 1}
            />
          );
        })}

        {/* End-of-line dots + value labels */}
        {endLabels.map(({ model, value, t, y }) => {
          const lineColor = model.avatarColor || model.color;
          return (
            <g key={model.id}>
              <circle cx={xAt(t)} cy={yAt(value)} r="3.5" fill={lineColor} stroke="#000" strokeWidth="1.5" />
              <text x={xAt(t) + 8} y={y + 4} fontSize="10" fontWeight="600" fill="rgba(255,255,255,0.7)" fontFamily="OKX Sans TAB, sans-serif" style={{fontVariantNumeric: "tabular-nums"}}>
                {fmtVal(value)}
              </text>
            </g>
          );
        })}

        {/* Hover crosshair */}
        {hover && hoverSeries && (
          <g>
            <line
              x1={xAt(hover.t)} x2={xAt(hover.t)}
              y1={pad.t} y2={pad.t + plotH}
              stroke="rgba(188,255,47,0.5)" strokeWidth="1" strokeDasharray="3,3"
            />
            {hoverSeries.map(({ model, point }) => (
              <circle
                key={model.id}
                cx={xAt(point.t)} cy={yAt(point.v)}
                r="4" fill={model.avatarColor || model.color} stroke="#000" strokeWidth="1.5"
              />
            ))}
          </g>
        )}
      </svg>

      {hover && hoverSeries && (
        <div
          className="tooltip"
          style={{ left: xAt(hover.t), top: pad.t + 4 }}
        >
          <div style={{fontSize: 10, color: "rgba(255,255,255,0.5)", marginBottom: 8, textTransform: "uppercase", letterSpacing: "0.6px", fontWeight: 600}}>
            {_fmtTooltipDate(new Date(hover.t), spanMs)}
          </div>
          {hoverSeries.map(({ model, point }) => (
            <div key={model.id} className="tooltip-row" style={{justifyContent: "space-between", gap: 16, minWidth: 180, marginBottom: 3}}>
              <div className="tooltip-row">
                <span className="tooltip-dot" style={{background: model.avatarColor || model.color}}></span>
                <span style={{fontSize: 11}}>{model.short}</span>
              </div>
              <span style={{fontVariantNumeric: "tabular-nums", fontSize: 11, fontWeight: 600}}>${point.v.toLocaleString("en-US", { minimumFractionDigits: 4, maximumFractionDigits: 4 })}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

window.PerfChart = PerfChart;
