(function (global) {
  // Pieni pyöristysapu euroille
  const round2 = (value) => Math.round((Number(value) + Number.EPSILON) * 100) / 100;

  function extractGames(payload) {
    if (Array.isArray(payload)) return payload;
    if (Array.isArray(payload?.games)) return payload.games;
    if (Array.isArray(payload?.results)) return payload.results;
    return [];
  }

  function getWinner(game) {
    // JA/VL-peleissä moneyline-tulos on tasapeli (1X2-logiikka)
    const periodType = game.period_type || game.periodType || 'REG';
    if (periodType === 'OT' || periodType === 'SO') return 'draw';

    if (game.winner) return game.winner;
    if (game.winner_abbr) return game.winner_abbr;
    const homeScore = Number(game.home_score ?? game.homeGoals ?? game.home_goals);
    const awayScore = Number(game.away_score ?? game.awayGoals ?? game.away_goals);
    if (!Number.isFinite(homeScore) || !Number.isFinite(awayScore) || homeScore === awayScore) return null;
    return homeScore > awayScore ? game.home : game.away;
  }

  function getTotalGoals(game) {
    const total = Number(game.total_goals ?? game.totalGoals);
    if (Number.isFinite(total)) return total;
    const home = Number(game.home_score ?? game.homeGoals ?? game.home_goals);
    const away = Number(game.away_score ?? game.awayGoals ?? game.away_goals);
    return Number.isFinite(home) && Number.isFinite(away) ? home + away : null;
  }

  async function fetchResultsByDate(gameDate) {
    const paths = [`data/results/${gameDate}.json`, `./data/results/${gameDate}.json`, `docs/data/results/${gameDate}.json`];
    for (const path of paths) {
      try {
        const response = await fetch(path);
        if (!response.ok) continue;
        return extractGames(await response.json());
      } catch (_error) {
        // jatka seuraavaan polkuun
      }
    }
    return null;
  }

  async function settlePendingBets() {
    if (!global.NHLStorage) return 0;
    const bets = global.NHLStorage.getBets();
    const cache = new Map();
    let settledCount = 0;
    let changed = false;

    for (const bet of bets) {
      if (bet.status !== 'pending' || !Array.isArray(bet.legs) || bet.legs.length === 0) continue;

      let hasLost = false;
      let allResolved = true;

      for (const leg of bet.legs) {
        const gameDate = leg.game_date;
        if (!gameDate) {
          allResolved = false;
          continue;
        }

        if (!cache.has(gameDate)) {
          cache.set(gameDate, await fetchResultsByDate(gameDate));
        }
        const games = cache.get(gameDate);
        if (!games) {
          allResolved = false;
          continue;
        }

        const game = games.find((g) => String(g.game_id ?? g.id) === String(leg.game_id));
        if (!game) {
          allResolved = false;
          continue;
        }

        let legResult = null;
        if (leg.bet_type === 'moneyline') {
          const winner = getWinner(game);
          if (!winner) {
            allResolved = false;
            continue;
          }
          // Tasapeli (JA/VL) → moneyline-veto häviää (1X2-logiikka)
          legResult = winner === 'draw' ? 'lost' : (winner === leg.selection ? 'won' : 'lost');
        } else if (leg.bet_type === 'over_under') {
          const goals = getTotalGoals(game);
          if (!Number.isFinite(goals)) {
            allResolved = false;
            continue;
          }
          const actual = goals > 5 ? 'over' : 'under';
          legResult = actual === leg.selection ? 'won' : 'lost';
        }

        if (!legResult) {
          allResolved = false;
          continue;
        }

        leg.result = legResult;
        if (legResult === 'lost') hasLost = true;
      }

      if (!allResolved) continue;
      bet.status = hasLost ? 'lost' : 'won';
      bet.settled_at = new Date().toISOString();
      bet.pnl_eur = bet.status === 'won'
        ? round2((Number(bet.stake_eur) || 0) * (Number(bet.total_odds) || 0) - (Number(bet.stake_eur) || 0))
        : round2(-(Number(bet.stake_eur) || 0));

      settledCount += 1;
      changed = true;
    }

    if (changed) {
      global.NHLStorage.saveBets(bets);
    }
    return settledCount;
  }

  global.NHLBetSettlement = { settlePendingBets };
  global.settlePendingBets = settlePendingBets;
})(window);
