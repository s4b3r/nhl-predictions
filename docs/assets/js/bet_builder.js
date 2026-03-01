(function (global) {
  // Yhteiset apufunktiot
  const round2 = (value) => Math.round((Number(value) + Number.EPSILON) * 100) / 100;
  const fmtEur = (value) => `${round2(value).toFixed(2)} €`;

  function calculateOdds(prob) {
    const p = Number(prob);
    if (!Number.isFinite(p) || p <= 0) return 0;
    return round2(1 / p);
  }

  function submitBet(legData, stakeEur) {
    if (!global.NHLStorage) throw new Error('Storage-puuttuu');
    const stake = Number(stakeEur);
    if (!Number.isFinite(stake) || stake <= 0) {
      throw new Error('Virheellinen panos');
    }

    const odds = Number(legData.odds) || calculateOdds(legData.predicted_prob);
    const bet = {
      id: `bet_${Date.now()}_${Math.random().toString(36).substr(2, 4)}`,
      created_at: new Date().toISOString(),
      stake_eur: round2(stake),
      status: 'pending',
      settled_at: null,
      pnl_eur: null,
      legs: [{ ...legData, odds, result: null }],
      total_odds: round2(odds),
      potential_payout: round2(stake * odds),
    };

    global.NHLStorage.addBet(bet);
    return bet;
  }

  function ensureModal() {
    let modal = document.getElementById('nhl-bet-modal');
    if (modal) return modal;
    modal = document.createElement('dialog');
    modal.id = 'nhl-bet-modal';
    document.body.appendChild(modal);
    return modal;
  }

  function showBetModal(gameData) {
    const modal = ensureModal();
    const homeOdds = calculateOdds(gameData.pHomeWin);
    const awayOdds = calculateOdds(gameData.pAwayWin);
    const overOdds = calculateOdds(gameData.over5Prob);
    const underOdds = calculateOdds(1 - Number(gameData.over5Prob || 0));
    let selected = null;

    modal.innerHTML = `
      <article>
        <header><strong>Veto: ${gameData.away} @ ${gameData.home}</strong></header>
        <label>Voittaja</label>
        <div class="grid">
          <button type="button" data-type="moneyline" data-selection="${gameData.home}" data-prob="${gameData.pHomeWin}" data-odds="${homeOdds}">${gameData.home} (Kerroin ${homeOdds.toFixed(2)})</button>
          <button type="button" data-type="moneyline" data-selection="${gameData.away}" data-prob="${gameData.pAwayWin}" data-odds="${awayOdds}">${gameData.away} (Kerroin ${awayOdds.toFixed(2)})</button>
        </div>
        <label>Yli/alle 5</label>
        <div class="grid">
          <button type="button" data-type="over_under" data-selection="over" data-prob="${gameData.over5Prob}" data-odds="${overOdds}">Yli (Kerroin ${overOdds.toFixed(2)})</button>
          <button type="button" data-type="over_under" data-selection="under" data-prob="${Math.max(0, 1 - Number(gameData.over5Prob || 0))}" data-odds="${underOdds}">Alle (Kerroin ${underOdds.toFixed(2)})</button>
        </div>
        <label for="bet-stake">Panos (€)</label>
        <input id="bet-stake" type="number" min="1" step="0.5" value="10" />
        <p id="bet-payout">Mahdollinen voitto: 0.00 €</p>
        <footer>
          <button type="button" id="place-bet-btn" disabled>Aseta veto</button>
          <button type="button" id="close-bet-btn" class="secondary">Sulje</button>
        </footer>
      </article>`;

    const payoutEl = modal.querySelector('#bet-payout');
    const stakeEl = modal.querySelector('#bet-stake');
    const placeBtn = modal.querySelector('#place-bet-btn');

    const updatePayout = () => {
      const stake = Number(stakeEl.value) || 0;
      const payout = selected ? round2(stake * selected.odds) : 0;
      payoutEl.textContent = `Mahdollinen voitto: ${fmtEur(payout)}`;
      placeBtn.disabled = !(selected && stake > 0);
    };

    modal.querySelectorAll('button[data-type]').forEach((btn) => {
      btn.addEventListener('click', () => {
        modal.querySelectorAll('button[data-type]').forEach((b) => b.removeAttribute('aria-current'));
        btn.setAttribute('aria-current', 'true');
        selected = {
          game_id: gameData.gameId,
          game_date: gameData.gameDate,
          home: gameData.home,
          away: gameData.away,
          bet_type: btn.dataset.type,
          selection: btn.dataset.selection,
          predicted_prob: Number(btn.dataset.prob),
          odds: Number(btn.dataset.odds),
        };
        updatePayout();
      });
    });

    stakeEl.addEventListener('input', updatePayout);
    modal.querySelector('#close-bet-btn').addEventListener('click', () => modal.close());
    placeBtn.addEventListener('click', () => {
      try {
        submitBet(selected, stakeEl.value);
        showNotification('Veto lisätty kupongille.', 'success');
        modal.close();
      } catch (error) {
        showNotification(error.message || 'Vedon tallennus epäonnistui.', 'error');
      }
    });

    updatePayout();
    modal.showModal();
  }

  function createBetFromGame(gameId, gameDate, home, away, pHomeWin, pAwayWin, predTotal, over5Prob) {
    showBetModal({ gameId, gameDate, home, away, pHomeWin, pAwayWin, predTotal, over5Prob });
  }

  function renderActiveBets(containerId) {
    if (!global.NHLStorage) return;
    const el = document.getElementById(containerId);
    if (!el) return;
    const bets = global.NHLStorage.getBets().filter((bet) => bet.status === 'pending');
    if (bets.length === 0) {
      el.innerHTML = '<p>Ei aktiivisia vetoja. Odottaa tulosta.</p>';
      return;
    }

    el.innerHTML = bets
      .map((bet) => {
        const leg = bet.legs[0] || {};
        return `<article>
          <strong>${leg.away || '?'} @ ${leg.home || '?'}</strong><br>
          Tyyppi: ${leg.bet_type === 'moneyline' ? 'Voittaja' : 'Yli/alle 5'} | Valinta: ${leg.selection || '-'}<br>
          Panos: ${fmtEur(bet.stake_eur)} | Kerroin: ${Number(bet.total_odds || 0).toFixed(2)}<br>
          Mahdollinen voitto: ${fmtEur(bet.potential_payout)}
        </article>`;
      })
      .join('');
  }

  function renderPortfolioSummary(containerId) {
    if (!global.NHLStorage) return;
    const el = document.getElementById(containerId);
    if (!el) return;
    const s = global.NHLStorage.getPortfolioSummary();
    el.innerHTML = `<article>
      <strong>Vedonlyöntisalkku</strong><br>
      Panostettu: ${fmtEur(s.total_staked)} | Voitot: ${fmtEur(s.total_won)}<br>
      P/L: ${fmtEur(s.total_pnl)} | ROI: ${s.roi.toFixed(2)} %<br>
      Voitot: ${s.win_count} | Tappiot: ${s.loss_count} | Odottaa tulosta: ${s.pending_count}
    </article>`;
  }

  function showNotification(message, type) {
    let root = document.getElementById('nhl-toast-root');
    if (!root) {
      root = document.createElement('div');
      root.id = 'nhl-toast-root';
      root.style.cssText = 'position:fixed;top:1rem;right:1rem;z-index:9999;display:grid;gap:.5rem;';
      document.body.appendChild(root);
    }

    const toast = document.createElement('div');
    const bg = type === 'error' ? '#b91c1c' : type === 'warning' ? '#a16207' : '#166534';
    toast.style.cssText = `background:${bg};color:#fff;padding:.6rem .8rem;border-radius:.5rem;max-width:320px;`;
    toast.textContent = message;
    root.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
  }

  global.createBetFromGame = createBetFromGame;
  global.showBetModal = showBetModal;
  global.calculateOdds = calculateOdds;
  global.submitBet = submitBet;
  global.renderActiveBets = renderActiveBets;
  global.renderPortfolioSummary = renderPortfolioSummary;
  global.showNotification = showNotification;
})(window);
