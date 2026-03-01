(function (global) {
  // Säilytetään kaavio-instanssit, jotta piirto voidaan uusia siististi
  const chartRegistry = {};

  function destroyIfExists(canvasId) {
    if (chartRegistry[canvasId]) {
      chartRegistry[canvasId].destroy();
      delete chartRegistry[canvasId];
    }
  }

  function renderROIChart(canvasId, bets) {
    if (!global.Chart) return null;
    const canvas = document.getElementById(canvasId);
    if (!canvas) return null;
    destroyIfExists(canvasId);

    const settled = (Array.isArray(bets) ? bets : [])
      .filter((b) => b.status === 'won' || b.status === 'lost')
      .sort((a, b) => new Date(a.settled_at || a.created_at) - new Date(b.settled_at || b.created_at));

    let cumulativeStake = 0;
    let cumulativePnl = 0;
    const labels = [];
    const roiValues = [];

    settled.forEach((bet, idx) => {
      const stake = Number(bet.stake_eur) || 0;
      const pnl = Number.isFinite(Number(bet.pnl_eur)) ? Number(bet.pnl_eur) : bet.status === 'won'
        ? stake * (Number(bet.total_odds) || 0) - stake
        : -stake;

      cumulativeStake += stake;
      cumulativePnl += pnl;
      labels.push(`Veto ${idx + 1}`);
      roiValues.push(cumulativeStake > 0 ? Number(((cumulativePnl / cumulativeStake) * 100).toFixed(2)) : 0);
    });

    chartRegistry[canvasId] = new Chart(canvas, {
      type: 'line',
      data: {
        labels,
        datasets: [{
          label: 'Kumulatiivinen ROI (%)',
          data: roiValues,
          borderColor: '#2563eb',
          backgroundColor: 'rgba(37,99,235,0.2)',
          tension: 0.25,
        }],
      },
      options: {
        responsive: true,
        plugins: { legend: { display: true } },
      },
    });

    return chartRegistry[canvasId];
  }

  function renderWinLossChart(canvasId, bets) {
    if (!global.Chart) return null;
    const canvas = document.getElementById(canvasId);
    if (!canvas) return null;
    destroyIfExists(canvasId);

    const list = Array.isArray(bets) ? bets : [];
    const wins = list.filter((b) => b.status === 'won').length;
    const losses = list.filter((b) => b.status === 'lost').length;

    chartRegistry[canvasId] = new Chart(canvas, {
      type: 'doughnut',
      data: {
        labels: ['Voitot', 'Tappiot'],
        datasets: [{
          data: [wins, losses],
          backgroundColor: ['#16a34a', '#dc2626'],
        }],
      },
      options: {
        responsive: true,
        plugins: { legend: { position: 'bottom' } },
      },
    });

    return chartRegistry[canvasId];
  }

  global.NHLCharts = { renderROIChart, renderWinLossChart };
  global.renderROIChart = renderROIChart;
  global.renderWinLossChart = renderWinLossChart;
})(window);
