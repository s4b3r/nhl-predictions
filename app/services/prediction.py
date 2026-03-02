"""Ennustusmoottori — laskee voittotodennäköisyydet ja yli/alle-ennusteet."""

from __future__ import annotations

import math

import numpy as np
from scipy.stats import poisson

from app.models.game import Game, GamePrediction, HeadToHead, PlayerScorer, PlayerStats, TeamStats

# Kotietu NHL:ssä (historiallinen ~54%)
HOME_ADVANTAGE = 0.08

# Vieraskiertue-vaikutus
ROAD_TRIP_PENALTY_SHORT = 0.03  # 3-4 peräkkäistä vierasottelua
ROAD_TRIP_PENALTY_LONG = 0.06  # 5+ peräkkäistä vierasottelua

# Peräkkäiset pelit (back-to-back, 3-in-4)
BACK_TO_BACK_PENALTY = 0.04  # pelasi eilen
THREE_IN_FOUR_PENALTY = 0.02  # 3 ottelua 4 päivässä


def predict_game(
    game: Game,
    home_stats: TeamStats | None,
    away_stats: TeamStats | None,
    home_players: list[PlayerStats] | None = None,
    away_players: list[PlayerStats] | None = None,
    h2h: HeadToHead | None = None,
    league_avg_gpg: float = 3.1,
) -> GamePrediction:
    """Ennusta ottelun lopputulos tilastojen perusteella."""

    if home_stats is None or away_stats is None:
        return _default_prediction(game)

    # -- Voittotodennäköisyys (koti/vieras-konteksti + road trip) --
    home_strength = _team_strength_contextual(home_stats, is_home=True)
    away_strength = _team_strength_contextual(away_stats, is_home=False)

    # Vieraskiertue-vaikutus
    away_road_penalty = _road_trip_penalty(away_stats.road_trip_games)
    away_strength -= away_road_penalty

    # Peräkkäiset pelit (back-to-back) -vaikutus
    home_strength -= _schedule_fatigue_penalty(home_stats)
    away_strength -= _schedule_fatigue_penalty(away_stats)

    # Keskinäiset ottelut (H2H) -vaikutus
    h2h_bonus = _h2h_adjustment(h2h, game.home_team_abbrev)
    home_strength += h2h_bonus

    # Logistinen ero + kotietu
    strength_diff = home_strength - away_strength + HOME_ADVANTAGE
    home_win_prob = _sigmoid(strength_diff * 2.5)
    away_win_prob = 1.0 - home_win_prob

    # -- Maalimääräennuste (Poisson, koti/vieras-painotettu) --
    lambda_home = _expected_goals_contextual(
        home_stats, away_stats, is_home=True, league_avg=league_avg_gpg
    )
    lambda_away = _expected_goals_contextual(
        away_stats, home_stats, is_home=False, league_avg=league_avg_gpg
    )

    # Vieraskiertue vaikuttaa myös maalintekoon
    if away_stats.road_trip_games >= 3:
        lambda_away *= 0.95  # -5% maalintekoteho pitkällä kiertuella

    predicted_total = lambda_home + lambda_away
    over_5_prob = _over_under_probability(lambda_home, lambda_away, threshold=5.5)

    # -- Luottamustaso --
    confidence = _confidence_level(home_stats, away_stats, abs(home_win_prob - 0.5))

    # -- Avaintekijät --
    factors = _generate_factors(home_stats, away_stats, home_win_prob, predicted_total, h2h=h2h)

    # -- Top scorers --
    home_top = predict_top_scorers(home_players, is_home=True) if home_players else []
    away_top = predict_top_scorers(away_players, is_home=False) if away_players else []

    # -- Koti/vieras record -tekstit --
    home_record = f"{home_stats.home_wins}-{home_stats.home_losses}-{home_stats.home_ot_losses}"
    away_record = f"{away_stats.away_wins}-{away_stats.away_losses}-{away_stats.away_ot_losses}"

    return GamePrediction(
        game=game,
        home_win_prob=round(home_win_prob, 3),
        away_win_prob=round(away_win_prob, 3),
        predicted_total_goals=round(predicted_total, 1),
        over_5_prob=round(over_5_prob, 3),
        under_5_prob=round(1.0 - over_5_prob, 3),
        predicted_home_goals=round(lambda_home, 1),
        predicted_away_goals=round(lambda_away, 1),
        confidence=confidence,
        factors=factors,
        home_top_scorers=home_top,
        away_top_scorers=away_top,
        home_home_record=home_record,
        away_away_record=away_record,
        home_home_gf=home_stats.home_gf_per_game,
        away_away_gf=away_stats.away_gf_per_game,
        home_road_trip=home_stats.road_trip_games,
        away_road_trip=away_stats.road_trip_games,
        h2h=h2h,
    )


def predict_top_scorers(
    players: list[PlayerStats] | None,
    is_home: bool,
    top_n: int = 3,
) -> list[PlayerScorer]:
    """Ennusta todennäköisimmät pisteentekijät kontekstin mukaan."""
    if not players:
        return []

    scored = []
    for p in players:
        # Käytä koti/vieras-kohtaista pisteentekotahtia
        ctx_ppg = p.home_points_per_game if is_home else p.away_points_per_game
        # Jos kontekstidata puuttuu, käytä kauden keskiarvoa
        if ctx_ppg == 0.0 and p.points_per_game > 0:
            ctx_ppg = p.points_per_game

        scored.append(
            PlayerScorer(
                name=p.name,
                team_abbrev=p.team_abbrev,
                points_per_game=p.points_per_game,
                context_pts_per_game=ctx_ppg,
                goals_per_game=p.goals_per_game,
                position=p.position,
            )
        )

    # Järjestä konteksti-pisteillä
    scored.sort(key=lambda s: s.context_pts_per_game, reverse=True)
    return scored[:top_n]


def _default_prediction(game: Game) -> GamePrediction:
    """Oletusennuste kun tilastoja ei ole saatavilla."""
    return GamePrediction(
        game=game,
        home_win_prob=0.5,
        away_win_prob=0.5,
        predicted_total_goals=5.5,
        over_5_prob=0.5,
        under_5_prob=0.5,
        predicted_home_goals=2.8,
        predicted_away_goals=2.7,
        confidence="low",
        factors=["Tilastoja ei saatavilla — oletusennuste"],
    )


def _team_strength_contextual(stats: TeamStats, is_home: bool) -> float:
    """Laske joukkueen vahvuusindeksi koti/vieras-kontekstissa."""
    # Käytä kontekstikohtaista pisteet-%
    ctx_pts_pct = stats.home_points_pct if is_home else stats.away_points_pct
    if ctx_pts_pct == 0.0:
        ctx_pts_pct = stats.points_pct  # fallback kauden keskiarvo

    # Kontekstikohtainen maalisuhde
    ctx_gf = stats.home_gf_per_game if is_home else stats.away_gf_per_game
    ctx_ga = stats.home_ga_per_game if is_home else stats.away_ga_per_game
    if ctx_gf == 0.0:
        ctx_gf = stats.goals_for_per_game
    if ctx_ga == 0.0:
        ctx_ga = stats.goals_against_per_game

    goal_ratio = ctx_gf / max(ctx_ga, 0.5)
    goal_factor = min(goal_ratio / 2.0, 1.0)

    # Erikoistilanteet
    special_teams = (stats.pp_pct + stats.pk_pct) / 200.0

    # Viimeaikainen vire: L10 maalit + voitot yhdistettynä
    l10_record = stats.last_10_wins / 10.0
    l10_goal_ratio = 0.5  # oletus
    if stats.l10_gf_per_game > 0 or stats.l10_ga_per_game > 0:
        l10_goal_ratio = stats.l10_gf_per_game / max(stats.l10_ga_per_game, 0.5)
        l10_goal_ratio = min(l10_goal_ratio / 2.0, 1.0)
    recent_form = l10_record * 0.5 + l10_goal_ratio * 0.5

    # Putken suunta: voittoputki nostaa, tappioputki laskee
    streak_adj = 0.0
    if stats.streak_count >= 3:
        if stats.streak == "W":
            streak_adj = min(stats.streak_count * 0.005, 0.02)
        elif stats.streak == "L":
            streak_adj = -min(stats.streak_count * 0.005, 0.02)

    # Maalivahti (save% normalisoitu: .920 = hyvä, .900 = huono)
    goalie_factor = 0.5  # oletus jos dataa ei ole
    if stats.starter_save_pct > 0:
        goalie_factor = (stats.starter_save_pct - 0.880) / 0.040
        goalie_factor = max(0.0, min(goalie_factor, 1.0))

    # Painotettu yhdistelmä
    strength = (
        ctx_pts_pct * 0.25
        + goal_factor * 0.20
        + recent_form * 0.20
        + special_teams * 0.10
        + goalie_factor * 0.15
        + stats.points_pct * 0.10  # kauden kokonaisvahvuus
    )
    strength += streak_adj
    return strength


# Yhteensopivuus vanhojen testien kanssa
def _team_strength(stats: TeamStats) -> float:
    """Laske joukkueen vahvuusindeksi (yleinen, ei koti/vieras-kontekstia)."""
    return _team_strength_contextual(stats, is_home=True)


def _road_trip_penalty(road_trip_games: int) -> float:
    """Laske vieraskiertue-rangaistus vahvuusindeksille."""
    if road_trip_games >= 5:
        return ROAD_TRIP_PENALTY_LONG
    if road_trip_games >= 3:
        return ROAD_TRIP_PENALTY_SHORT
    return 0.0


def _schedule_fatigue_penalty(stats: TeamStats) -> float:
    """Laske peräkkäisten pelien aiheuttama väsymysrangaistus."""
    penalty = 0.0
    if stats.is_back_to_back:
        penalty += BACK_TO_BACK_PENALTY
    elif stats.games_last_4_days >= 3:
        penalty += THREE_IN_FOUR_PENALTY
    return penalty


H2H_DOMINANCE_THRESHOLD = 0.70  # 70% voitto-osuus = dominanssi
H2H_BONUS = 0.02  # vahvuusbonus H2H-dominanssista


def _h2h_adjustment(h2h: HeadToHead | None, home_team: str) -> float:
    """Laske H2H-dominanssista johtuva vahvuusmuutos kotijoukkueelle."""
    if not h2h or h2h.games_played < 2:
        return 0.0

    total = h2h.team1_wins + h2h.team2_wins
    if total == 0:
        return 0.0

    # Laske kotijoukkueen voitto-osuus keskinäisissä
    if h2h.team1 == home_team:
        home_h2h_pct = h2h.team1_wins / total
    else:
        home_h2h_pct = h2h.team2_wins / total

    if home_h2h_pct >= H2H_DOMINANCE_THRESHOLD:
        return H2H_BONUS
    elif home_h2h_pct <= (1.0 - H2H_DOMINANCE_THRESHOLD):
        return -H2H_BONUS
    return 0.0


def _expected_goals_contextual(
    attack_stats: TeamStats,
    defense_stats: TeamStats,
    is_home: bool,
    league_avg: float = 3.1,
) -> float:
    """Laske odotettu maalimäärä koti/vieras-kontekstissa."""
    # Käytä kontekstikohtaisia maalikeskiarvoja
    if is_home:
        attack = attack_stats.home_gf_per_game or attack_stats.goals_for_per_game
        defense = defense_stats.away_ga_per_game or defense_stats.goals_against_per_game
    else:
        attack = attack_stats.away_gf_per_game or attack_stats.goals_for_per_game
        defense = defense_stats.home_ga_per_game or defense_stats.goals_against_per_game

    lambda_goals = (attack / league_avg) * (defense / league_avg) * league_avg

    # Maalivahdin save% vaikuttaa odotettuihin maaleihin
    if defense_stats.starter_save_pct > 0:
        # Korjaa vastustajan maalivahdin tason mukaan (liigan keskiarvo ~.905)
        sv_pct_adj = 0.905 / max(defense_stats.starter_save_pct, 0.880)
        lambda_goals *= sv_pct_adj

    if is_home:
        lambda_goals += 0.15

    return max(lambda_goals, 0.5)


# Säilytetään vanha funktio yhteensopivuuden vuoksi
def _expected_goals(
    attack_stats: TeamStats,
    defense_stats: TeamStats,
    is_home: bool,
) -> float:
    return _expected_goals_contextual(attack_stats, defense_stats, is_home, league_avg=3.1)


def _over_under_probability(
    lambda_home: float,
    lambda_away: float,
    threshold: float = 5.5,
) -> float:
    """Laske P(yhteismaalit > threshold) Poisson-jakaumalla."""
    max_goals = 15
    p_home = poisson.pmf(np.arange(max_goals + 1), mu=lambda_home)
    p_away = poisson.pmf(np.arange(max_goals + 1), mu=lambda_away)
    joint = np.outer(p_home, p_away)

    prob_over = 0.0
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            if i + j > threshold:
                prob_over += joint[i, j]

    return prob_over


def _sigmoid(x: float) -> float:
    """Logistinen sigmoidi-funktio."""
    return 1.0 / (1.0 + math.exp(-x))


def _confidence_level(
    home: TeamStats, away: TeamStats, prob_distance: float
) -> str:
    """Arvioi ennusteen luottamustaso."""
    total_games = home.games_played + away.games_played
    if total_games < 20:
        return "low"
    if prob_distance > 0.2:
        return "high"
    if prob_distance > 0.1:
        return "medium"
    return "low"


def _generate_factors(
    home: TeamStats,
    away: TeamStats,
    home_win_prob: float,
    predicted_total: float,
    h2h: HeadToHead | None = None,
) -> list[str]:
    """Luo ihmisluettavat avaintekijät ennusteelle."""
    factors = []

    # Koti/vieras-pisteet-%
    if home.home_points_pct > 0 and away.away_points_pct > 0:
        factors.append(
            f"Koti/vieras P%: {home.team_abbrev} kotona {home.home_points_pct:.3f}, "
            f"{away.team_abbrev} vieraissa {away.away_points_pct:.3f}"
        )
    elif home.points_pct > away.points_pct + 0.05:
        factors.append(f"{home.team_abbrev} vahvempi pisteet-%: {home.points_pct:.3f} vs {away.points_pct:.3f}")
    elif away.points_pct > home.points_pct + 0.05:
        factors.append(f"{away.team_abbrev} vahvempi pisteet-%: {away.points_pct:.3f} vs {home.points_pct:.3f}")

    # Koti/vieras-maalit
    if home.home_gf_per_game > 0 and away.away_gf_per_game > 0:
        factors.append(
            f"Maalit kontekstissa: {home.team_abbrev} kotona {home.home_gf_per_game:.1f} M/O, "
            f"{away.team_abbrev} vieraissa {away.away_gf_per_game:.1f} M/O"
        )
    else:
        factors.append(
            f"Maalit/ottelu: {home.team_abbrev} {home.goals_for_per_game:.1f} tehty, "
            f"{away.team_abbrev} {away.goals_for_per_game:.1f} tehty"
        )

    # Kotietu
    if home.home_wins > 0:
        factors.append(
            f"Kotietu: {home.team_abbrev} {home.home_wins}-{home.home_losses}-{home.home_ot_losses} kotona"
        )
    else:
        factors.append(f"Kotietu: {home.team_abbrev} pelaa kotona")

    # Vieraskiertue
    if away.road_trip_games >= 3:
        factors.append(
            f"⚠️ {away.team_abbrev} {away.road_trip_games}. peräkkäinen vierasottelu"
        )
    if away.days_since_home_game >= 7:
        factors.append(
            f"⚠️ {away.team_abbrev} ei ole pelannut kotona {away.days_since_home_game} päivään"
        )

    # Peräkkäiset pelit (back-to-back)
    for team in (home, away):
        if team.is_back_to_back:
            factors.append(f"⚠️ {team.team_abbrev} pelasi eilen (back-to-back)")
        elif team.games_last_4_days >= 3:
            factors.append(f"⚠️ {team.team_abbrev} {team.games_last_4_days} ottelua 4 päivässä")

    # Viimeaikainen vire
    if home.last_10_wins >= 7:
        factors.append(f"{home.team_abbrev} kuumassa vireessä: {home.last_10_wins}-{home.last_10_losses} (L10)")
    if away.last_10_wins >= 7:
        factors.append(f"{away.team_abbrev} kuumassa vireessä: {away.last_10_wins}-{away.last_10_losses} (L10)")

    # Voitto-/tappioputki
    for team in (home, away):
        if team.streak_count >= 4 and team.streak == "W":
            factors.append(f"🔥 {team.team_abbrev} {team.streak_count} voiton putki")
        elif team.streak_count >= 4 and team.streak == "L":
            factors.append(f"📉 {team.team_abbrev} {team.streak_count} tappion putki")

    # Erikoistilanteet
    if home.pp_pct > 0 and away.pp_pct > 0:
        if abs(home.pp_pct - away.pp_pct) > 3.0:
            better = home if home.pp_pct > away.pp_pct else away
            factors.append(f"YV: {better.team_abbrev} {better.pp_pct:.1f}%")
    if home.pk_pct > 0 and away.pk_pct > 0:
        if abs(home.pk_pct - away.pk_pct) > 3.0:
            better = home if home.pk_pct > away.pk_pct else away
            factors.append(f"AV: {better.team_abbrev} {better.pk_pct:.1f}%")

    # Maalivahdit
    for team in (home, away):
        if team.starter_save_pct >= 0.920:
            factors.append(f"🧤 {team.team_abbrev} vahti sv% {team.starter_save_pct:.3f}")
        elif 0 < team.starter_save_pct < 0.895:
            factors.append(f"⚠️ {team.team_abbrev} vahti sv% {team.starter_save_pct:.3f}")

    # Keskinäiset ottelut
    if h2h and h2h.games_played >= 1:
        factors.append(
            f"Keskinäiset: {h2h.team1} {h2h.team1_wins}-{h2h.team2_wins} {h2h.team2} "
            f"(maalit {h2h.team1_goals}-{h2h.team2_goals})"
        )

    return factors
