from pydantic import BaseModel, Field

from evoagent.evolution.individual import Individual


class Population(BaseModel):
    """
    Collection of candidate agents belonging to one generation.
    """

    generation: int = Field(ge=0)
    individuals: list[Individual] = Field(min_length=1)

    def size(self) -> int:
        """Return the number of individuals in the population."""

        return len(self.individuals)

    def get(self, individual_id: str) -> Individual:
        """
        Retrieve an individual by ID.

        Raises:
            KeyError: If no individual with the requested ID exists.
        """

        for individual in self.individuals:
            if individual.id == individual_id:
                return individual

        raise KeyError(f"Individual not found: {individual_id}")