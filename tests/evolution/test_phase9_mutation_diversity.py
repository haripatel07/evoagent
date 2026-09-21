"""Phase 9 deterministic tests: mutation strategy + diversity metric."""
import sys; sys.path.insert(0, "src")

def test_mutation_strategy_default():
    from evoagent.evolution.mutation import GenomeMutator, MutationStrategy
    m = GenomeMutator()
    assert m.strategy == MutationStrategy.INDEPENDENT
    assert m.mutation_rate == 0.2

def test_mutation_strategy_single():
    from evoagent.evolution.mutation import GenomeMutator, MutationStrategy
    m = GenomeMutator(strategy=MutationStrategy.SINGLE)
    assert m.strategy == MutationStrategy.SINGLE

def test_diversity_empty():
    from evoagent.evolution.result import compute_diversity
    assert compute_diversity([]) == 0.0

if __name__ == "__main__":
    test_mutation_strategy_default(); print("PASS mutation default")
    test_mutation_strategy_single(); print("PASS mutation single")
    test_diversity_empty(); print("PASS diversity empty")
    print("All Phase 9 tests passed.")
