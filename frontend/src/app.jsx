/* Root app */

function App() {
  const [route, setRoute] = React.useState("overview"); // overview | leaderboard | model | market | methodology
  const [selectedModelId, setSelectedModelId] = React.useState(SUMMARY[0]?.id || "");
  const [selectedMarketId, setSelectedMarketId] = React.useState(PROTOCOLS[0].id);

  // data.jsx polls /api/data every 60s; this hook re-renders on refresh.
  const [, setDataTick] = React.useState(0);
  React.useEffect(() => {
    const handler = () => setDataTick(t => t + 1);
    window.addEventListener("defi-bench:data-updated", handler);
    return () => window.removeEventListener("defi-bench:data-updated", handler);
  }, []);

  const goModel = (id) => { setSelectedModelId(id); setRoute("model"); window.scrollTo(0,0); };
  const goMarket = (id) => { setSelectedMarketId(id); setRoute("market"); window.scrollTo(0,0); };
  const goNav = (r) => { setRoute(r); window.scrollTo(0,0); };

  return (
    <div className="app">
      <Header route={route} onNav={goNav} />
      {route === "overview"    && <ScreenOverview onSelectModel={goModel} onSelectMarket={goMarket} />}
      {route === "leaderboard" && <ScreenLeaderboard onSelectModel={goModel} />}
      {route === "model"       && <ScreenModel modelId={selectedModelId} onBack={() => goNav("leaderboard")} onSelectMarket={goMarket} />}
      {route === "market"      && <ScreenMarket protocolId={selectedMarketId} onBack={() => goNav("overview")} onSelectModel={goModel} />}
      {route === "methodology" && <ScreenMethodology />}
    </div>
  );
}

window.DATA_READY
  .then(() => ReactDOM.createRoot(document.getElementById("root")).render(<App />))
  .catch(e => {
    const root = document.getElementById("root");
    root.style.cssText = "padding:64px;color:#a3a3a3;font-family:OKX Sans,sans-serif";
    root.textContent = `Failed to load /api/data: ${e.message}. Is the defi-bench server running?`;
  });
