import random
from collections.abc import Sequence

from evoagent.evolution.individual import Individual
from evoagent.evolution.scoring import IndividualScore


class TournamentSelector:
    """
    Selects individuals using tournament selection.
    """

    def __init__(
        self,
        tournament_size: int = 3,
        seed: int | None = None,
    ) -> None:
        if tournament_size < 2:
            raise ValueError(
                "Tournament size must be at least 2."
            )

        self.tournament_size = tournament_size
        self._random = random.Random(seed)

    def select(
        self,
        individuals: Sequence[Individual],
        scores: Sequence[IndividualScore],
        count: int,
    ) -> list[Individual]:
        """
        Select individuals using tournament selection.
        """

        if not individuals:
            raise ValueError("Cannot select from an empty population.")

        if count < 1:
            raise ValueError("Selection count must be at least 1.")

        if len(scores) != len(individuals):
            raise ValueError(
                "Number of scores must match number of individuals."
            )

        score_map = {
            score.individual_id: score.fitness
            for score in scores
        }

        selected: list[Individual] = []

        for _ in range(count):
            tournament = self._random.sample(
                list(individuals),
                min(self.tournament_size, len(individuals)),
            )

            winner = max(
                tournament,
                key=lambda individual: score_map[individual.id],
            )

            selected.append(winner)

        return selected