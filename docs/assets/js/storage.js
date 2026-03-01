(function (global) {
  // localStorage-avain vedoille
  const STORAGE_KEY = 'nhl.betslip.v1';

  const round2 = (value) => Math.round((Number(value) + Number.EPSILON) * 100) / 100;

  function getBets() {
    try {
      const raw = global.localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch (_error) {
      return [];
    }
  }

  function saveBets(bets) {
    const safeBets = Array.isArray(bets) ? bets : [];
    global.localStorage.setItem(STORAGE_KEY, JSON.stringify(safeBets));
  }

  function addBet(bet) {
    const bets = getBets();
    bets.push(bet);
    saveBets(bets);
  }

  function updateBet(id, updates) {
    const bets = getBets().map((bet) => (bet.id === id ? { ...bet, ...updates } : bet));
    saveBets(bets);
  }

  function deleteBet(id) {
    saveBets(getBets().filter((bet) => bet.id !== id));
  }

  function getPortfolioSummary() {
    const bets = getBets();
    const summary = {
      total_staked: 0,
      total_won: 0,
      total_pnl: 0,
      roi: 0,
      win_count: 0,
      loss_count: 0,
      pending_count: 0,
    };

    bets.forEach((bet) => {
      const stake = Number(bet.stake_eur) || 0;
      summary.total_staked += stake;
      if (bet.status === 'won') {
        summary.win_count += 1;
        summary.total_won += (Number(bet.total_odds) || 0) * stake;
        summary.total_pnl += Number.isFinite(Number(bet.pnl_eur)) ? Number(bet.pnl_eur) : 0;
      } else if (bet.status === 'lost') {
        summary.loss_count += 1;
        summary.total_pnl += Number.isFinite(Number(bet.pnl_eur)) ? Number(bet.pnl_eur) : -stake;
      } else {
        summary.pending_count += 1;
      }
    });

    summary.total_staked = round2(summary.total_staked);
    summary.total_won = round2(summary.total_won);
    summary.total_pnl = round2(summary.total_pnl);
    summary.roi = summary.total_staked > 0 ? round2((summary.total_pnl / summary.total_staked) * 100) : 0;
    return summary;
  }

  function exportBets() {
    const payload = JSON.stringify(getBets(), null, 2);
    const blob = new Blob([payload], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const date = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `nhl-vedot-${date}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function importBets(jsonString) {
    try {
      const parsed = JSON.parse(jsonString);
      const imported = Array.isArray(parsed) ? parsed : Array.isArray(parsed?.bets) ? parsed.bets : null;
      if (!imported) return { success: false, count: 0, message: 'Virheellinen JSON-rakenne' };
      const valid = imported.filter((bet) => bet && typeof bet === 'object' && bet.id);
      saveBets(valid);
      return { success: true, count: valid.length, message: 'Vedot tuotu onnistuneesti' };
    } catch (_error) {
      return { success: false, count: 0, message: 'Virheellinen JSON' };
    }
  }

  global.NHLStorage = {
    STORAGE_KEY,
    getBets,
    saveBets,
    addBet,
    updateBet,
    deleteBet,
    getPortfolioSummary,
    exportBets,
    importBets,
  };
})(window);
