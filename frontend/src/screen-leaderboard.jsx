/* Leaderboard screen — full ranked table */

function ScreenLeaderboard({ onSelectModel }) {
  const [sortKey, setSortKey] = React.useState("current");
  const [sortDir, setSortDir] = React.useState("desc");

  const sorted = React.useMemo(() => {
    const rows = [...SUMMARY];
    rows.sort((a, b) => {
      const av = a[sortKey], bv = b[sortKey];
      if (typeof av === "string") return sortDir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
      return sortDir === "asc" ? av - bv : bv - av;
    });
    return rows;
  }, [sortKey, sortDir]);

  const setSort = (k) => {
    if (sortKey === k) setSortDir(d => d === "asc" ? "desc" : "asc");
    else { setSortKey(k); setSortDir("desc"); }
  };
  const sortIcon = (k) => sortKey === k ? (sortDir === "desc" ? "↓" : "↑") : "";

  return (
    <div className="shell">
      <section className="hero">
        <div className="hero-row">
          <div>
            <h1>Leaderboard</h1>
            <div className="hero-sub">
              <span>All tracked models, sorted by current equity. Click any column header to compare on a different metric.</span>
            </div>
          </div>
          <div className="hero-meta">
            <span>Total Equity <span className="hero-meta-num">${SUMMARY.reduce((a,m)=>a+m.current,0).toLocaleString("en-US",{maximumFractionDigits:0})}</span></span>
            <span className="dot-sep"></span>
            <span><span className="hero-meta-num">{SUMMARY.length}</span> tracked</span>
          </div>
        </div>
      </section>

      <div style={{padding: "8px 0 64px"}}>
        <table className="leaderboard">
            <thead>
              <tr>
                <th style={{width:48}}>#</th>
                <th>Model</th>
                <th className={"is-num" + (sortKey==="current" ? " sorted" : "")} onClick={() => setSort("current")}>Equity {sortIcon("current")}</th>
                <th className={"is-num" + (sortKey==="pnl" ? " sorted" : "")} onClick={() => setSort("pnl")}>P&amp;L (USD) {sortIcon("pnl")}</th>
                <th className={"is-num" + (sortKey==="pnlPct" ? " sorted" : "")} onClick={() => setSort("pnlPct")}>Total Return {sortIcon("pnlPct")}</th>
                <th className={"is-num" + (sortKey==="change24h" ? " sorted" : "")} onClick={() => setSort("change24h")}>24h {sortIcon("change24h")}</th>
                <th style={{width:100}}>Trend</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((m, i) => (
                <tr key={m.id} onClick={() => onSelectModel(m.id)}>
                  <td className={"lb-rank" + (i === 0 ? " top1" : "")}>{i+1}</td>
                  <td>
                    <div className="lb-name">
                      <ModelDot model={m} size={32} />
                      <div className="lb-name-text">
                        <b>{m.name}</b>
                        <span>{m.org}</span>
                        {m.address && (
                          <a
                            className="wallet-addr-link"
                            href={`https://web3.okx.com/portfolio/${m.address}`}
                            target="_blank"
                            rel="noopener"
                            title={m.address}
                            onClick={e => e.stopPropagation()}
                          >
                            {m.address.slice(0, 6)}…{m.address.slice(-4)}
                            <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{opacity:0.6}}>
                              <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>
                            </svg>
                          </a>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="lb-num is-strong">${m.current.toLocaleString("en-US",{minimumFractionDigits:4, maximumFractionDigits:4})}</td>
                  <td className="lb-num" style={{color: m.pnl > 0 ? "var(--okds-content-pnl-profit)" : "var(--okds-content-pnl-loss)"}}>
                    {m.pnl > 0 ? "+" : "−"}${Math.abs(m.pnl).toLocaleString("en-US",{minimumFractionDigits:4, maximumFractionDigits:4})}
                  </td>
                  <td className="lb-pnl"><PnlPill value={m.pnlPct} /></td>
                  <td className="lb-pnl"><PnlPill value={m.change24h} /></td>
                  <td className="lb-spark">
                    <Sparkline series={m.series} color={m.avatarColor || m.color} width={80} height={28} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
      </div>
    </div>
  );
}

window.ScreenLeaderboard = ScreenLeaderboard;
