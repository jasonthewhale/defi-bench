/* Atoms: dot, pnl pill, sparkline, tag, etc. */

function ModelDot({ model, size = 20 }) {
  const [imgFailed, setImgFailed] = React.useState(false);
  const c = model.avatarColor || model.color;

  const dot = model.logo && !imgFailed ? (
    <img
      src={model.logo}
      alt={model.name}
      width={size}
      height={size}
      onError={() => setImgFailed(true)}
      style={{ borderRadius: "50%", display: "block", objectFit: "cover", flexShrink: 0, boxShadow: `0 0 0 2px ${c}` }}
    />
  ) : (
    <span
      className="agent-dot"
      style={{
        width: size, height: size,
        background: `linear-gradient(135deg, ${c}, ${c}cc)`,
        fontSize: size * 0.5,
      }}
    >
      {model.initial}
    </span>
  );

  if (model.url) {
    return (
      <a
        href={model.url}
        target="_blank"
        rel="noopener"
        style={{ display: "inline-flex", lineHeight: 0, width: size, height: size, flexShrink: 0 }}
      >
        {dot}
      </a>
    );
  }
  return dot;
}

function PnlPill({ value, suffix = "%", showSign = true, kind }) {
  const k = kind || (value > 0.001 ? "up" : value < -0.001 ? "down" : "flat");
  const cls = k === "up" ? "pnl pnl-up" : k === "down" ? "pnl pnl-down" : "pnl pnl-flat";
  const sign = showSign && value > 0 ? "+" : "";
  const arrow = k === "up" ? "▲" : k === "down" ? "▼" : "·";
  return (
    <span className={cls}>
      <span style={{ fontSize: 9, marginRight: 4 }}>{arrow}</span>
      {sign}{value.toFixed(2)}{suffix}
    </span>
  );
}

function Sparkline({ series, color = "", width = 80, height = 28 }) {
  if (!series || series.length < 2) return null;
  const min = Math.min(...series);
  const max = Math.max(...series);
  const range = max - min || 1;
  const pts = series.map((v, i) => {
    const x = (i / (series.length - 1)) * width;
    const y = height - ((v - min) / range) * height;
    return `${x},${y}`;
  }).join(" ");
  const isUp = series[series.length - 1] >= series[0];
  return (
    <svg className="spark" width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
      <polyline
        fill="none"
        stroke={color || (isUp ? "#4ad36b" : "#ff5474")}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={pts}
      />
    </svg>
  );
}

function ProtocolIcon({ protocol, size = 32 }) {
  const p = typeof protocol === "string" ? PROTOCOL_BY_ID[protocol] : protocol;
  const [failed, setFailed] = React.useState(false);
  if (!p) return null;
  if (p.logo && !failed) {
    return (
      <img
        className="protocol-icon protocol-icon-img"
        src={p.logo}
        alt={p.name}
        width={size}
        height={size}
        onError={() => setFailed(true)}
      />
    );
  }
  return (
    <span
      className="protocol-icon"
      style={{
        width: size, height: size,
        background: `linear-gradient(135deg, ${p.color}, ${p.color}cc)`,
        fontSize: size * 0.32,
      }}
    >
      {p.short.slice(0, 4)}
    </span>
  );
}

function fmtUSD(n, opts = {}) {
  const { compact = false, decimals = 2 } = opts;
  if (compact && Math.abs(n) >= 1000) {
    if (Math.abs(n) >= 1e6) return `$${(n/1e6).toFixed(2)}M`;
    return `$${(n/1000).toFixed(1)}k`;
  }
  return "$" + n.toLocaleString("en-US", { maximumFractionDigits: decimals, minimumFractionDigits: decimals });
}
function fmtUSDshort(n) {
  return "$" + n.toLocaleString("en-US", { maximumFractionDigits: 0 });
}
function fmtRelTime(d) {
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return `${Math.floor(diff)}s ago`;
  if (diff < 3600) return `${Math.floor(diff/60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff/3600)}h ago`;
  return `${Math.floor(diff/86400)}d ago`;
}

Object.assign(window, { ModelDot, PnlPill, Sparkline, ProtocolIcon, fmtUSD, fmtUSDshort, fmtRelTime });
