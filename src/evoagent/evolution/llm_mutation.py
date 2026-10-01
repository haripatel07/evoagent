"""
LLM-guided mutation path (A2).

Requires:
- an injected LLMClient (never constructed at import time)
- authorized=True (fail-closed before any network call when missing)
- budget accounting: LLM-guided mutation calls count against the
  ExecutionBudget of the composed client chain

On LLM/parse/validation failure: falls back to seeded GenomeMutator
(INDEPENDENT), increments llm_guided_mutation_fallbacks, and does NOT
silently retry through another LLM path.

DO NOT EXECUTE A REAL LLM in this module's tests — use stubs only.
"""

import json

from evoagent.agents.genome import AgentGenome
from evoagent.evolution.mutation import GenomeMutator, MutationStrategy
from evoagent.llm.budget import BudgetExhaustedError
from evoagent.llm.client import LLMClient, LLMError


class LLGuidedMutator:
    """
    LLM-guided genome mutation with budget accounting and honest fallback.

    Budget lives on the composed client chain (Retry -> Cache -> Budget ->
    raw client). This mutator never keeps a parallel budget: exhaustion
    raised by BudgetedLLMClient propagates unchanged.
    """

    def __init__(
        self,
        client: LLMClient,
        *,
        authorized: bool = False,
        seed: int | None = None,
        model: str = "mock-model",
        system_prompt: str | None = None,
        max_tokens: int = 512,
        temperature: float = 0.7,
        frozen_genes: dict | None = None,
    ) -> None:
        if not authorized:
            raise ValueError(
                "LLGuidedMutator requires authorized=True. "
                "Fail-closed: no network call is made without explicit "
                "authorization."
            )
        if client is None:
            raise ValueError(
                "LLGuidedMutator requires an injected LLMClient."
            )

        self.client = client
        self.authorized = authorized
        self.model = model
        self.system_prompt = system_prompt or (
            "You are a genome mutation assistant. Respond with a JSON "
            "object containing the mutated genome fields only."
        )
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.frozen_genes = dict(frozen_genes) if frozen_genes else {}

        self.llm_guided_mutation_calls = 0
        self.llm_guided_mutation_fallbacks = 0
        self.random_mutation_calls = 0

        self._fallback = GenomeMutator(
            mutation_rate=1.0,
            seed=seed,
            strategy=MutationStrategy.INDEPENDENT,
            frozen_genes=self.frozen_genes,
        )

    def mutate(self, genome: AgentGenome) -> AgentGenome:
        """
        Attempt LLM-guided mutation; fall back to seeded random mutation
        on provider/parse/schema failure. Budget exhaustion propagates
        (never swallowed by the fallback path).
        """
        self.llm_guided_mutation_calls += 1

        try:
            prompt = self._build_prompt(genome)
            raw = self.client.complete(
                model=self.model,
                system_prompt=self.system_prompt,
                user_prompt=prompt,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            data = self._parse_response(raw)
            data = self._apply_frozen(data, genome)
            mutated = AgentGenome.model_validate(data)
            return mutated
        except BudgetExhaustedError:
            # Propagate: budget is shared with the composed chain.
            raise
        except (LLMError, json.JSONDecodeError, ValueError, KeyError):
            self.llm_guided_mutation_fallbacks += 1
            self.random_mutation_calls += 1
            return self._fallback.mutate(genome)

    def _apply_frozen(self, data: dict, genome: AgentGenome) -> dict:
        """Force frozen genes back to their fixed values after LLM output."""
        if not self.frozen_genes:
            return data
        parent = genome.model_dump()
        for key, value in self.frozen_genes.items():
            if key in parent:
                data[key] = parent[key]
        return data

    def _build_prompt(self, genome: AgentGenome) -> str:
        return (
            "Mutate this agent genome JSON. Keep values within domains:\n"
            "planning_strategy: direct|plan_first\n"
            "reasoning_strategy: concise|structured\n"
            "verification_strategy: none|self_check\n"
            "temperature: 0.0-2.0\n"
            f"Current genome:\n{genome.model_dump_json()}"
        )

    def _parse_response(self, raw: str) -> dict:
        text = raw.strip()
        if text.startswith("```"):
            # Strip markdown fences if present.
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("LLM response is not a JSON object.")
        return data

    def stats(self) -> dict:
        return {
            "llm_guided_mutation_calls": self.llm_guided_mutation_calls,
            "llm_guided_mutation_fallbacks": (
                self.llm_guided_mutation_fallbacks
            ),
            "random_mutation_calls": self.random_mutation_calls,
        }
