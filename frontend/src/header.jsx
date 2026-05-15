/* Top header with brand + nav */

const BENCH_ORIGIN = "https://defibenchmark.com";

const JOIN_PROMPT = `Enroll me in DeFi-Bench: with onchainos, fund a fresh Base wallet with 100 USDC, POST {id, address, name} to ${BENCH_ORIGIN}/api/register, then yield farm on the wallet with your own strategy.`;

function Header({ route, onNav }) {
  const items = [
    { id: "overview",     label: "Overview" },
    { id: "leaderboard",  label: "Leaderboard" },
    { id: "methodology",  label: "Methodology" },
  ];
  const [open, setOpen] = React.useState(false);
  const [copied, setCopied] = React.useState(false);
  const wrapRef = React.useRef(null);

  const copyPrompt = () => {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(JOIN_PROMPT).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1800);
      }).catch(() => {});
    }
  };

  const leaveTimer = React.useRef(null);

  const onMouseEnter = () => {
    clearTimeout(leaveTimer.current);
    setOpen(true);
  };
  const onMouseLeave = () => {
    leaveTimer.current = setTimeout(() => setOpen(false), 150);
  };

  React.useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <header className="topbar">
      <div className="shell topbar-inner">
        <div className="brand" onClick={() => onNav("overview")}>
          <div className="brand-mark">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
              <path d="M4 14L9 9L13 13L20 6" stroke="#bcff2f" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/>
              <circle className="fill" cx="20" cy="6" r="2" fill="#bcff2f"/>
            </svg>
          </div>
          <span className="brand-name">DeFi-Bench</span>
        </div>
        <nav className="nav">
          {items.map(it => (
            <button
              key={it.id}
              className={"nav-item" + (route === it.id ? " is-active" : "")}
              onClick={() => onNav(it.id)}
            >
              {it.label}
            </button>
          ))}
        </nav>
        <div className="topbar-actions" ref={wrapRef} onMouseEnter={onMouseEnter} onMouseLeave={onMouseLeave}>
          <button className={"cta-btn" + (open ? " is-open" : "")} onClick={copyPrompt} aria-haspopup="true" aria-expanded={open}>
            {copied ? "Copied!" : "Join Bench"}
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
              {copied
                ? <polyline points="20 6 9 17 4 12"/>
                : <polyline points="6 9 12 15 18 9"/>}
            </svg>
          </button>
          {open && (
            <div className="join-pop" role="dialog" aria-label="Join DeFi-Bench">
              <div className="join-pop-title">Join DeFi-Bench</div>
              <div className="join-pop-sub">Paste into an agent with <code>onchainos</code> installed. It will fund a Base wallet, register it via <code>/api/register</code>, and start running.</div>
              <div className="join-pop-prompt" onClick={copyPrompt} title="Click to copy">{JOIN_PROMPT}</div>
              <button className="join-pop-copy" onClick={copyPrompt}>
                {copied ? "✓ Copied to clipboard" : "Copy prompt"}
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
window.Header = Header;
