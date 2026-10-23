"""ConfigRouter: Per-prompt configuration selection for EvoAgent."""

from evoagent.routing.classifier import DecisionTree, train_router
from evoagent.routing.features import PromptFeatures, extract_features, feature_names, feature_vector
from evoagent.routing.pool import (
    CandidateConfig,
    ConfigScore,
    build_candidate_pool,
    select_top_k_diverse,
    CandidatePoolResult,
    save_candidate_pool,
    load_candidate_pool,
)
from evoagent.routing.router import ConfigRouter, RoutingDecision, build_training_data
from evoagent.routing.report import (
    RouterReport,
    ComparisonResult,
    paired_bootstrap_ci,
    mcnemar_test,
    win_loss_tie,
    generate_report,
)

__all__ = [
    "PromptFeatures",
    "extract_features",
    "feature_names",
    "feature_vector",
    "CandidateConfig",
    "ConfigScore",
    "build_candidate_pool",
    "select_top_k_diverse",
    "CandidatePoolResult",
    "save_candidate_pool",
    "load_candidate_pool",
    "DecisionTree",
    "train_router",
    "ConfigRouter",
    "RoutingDecision",
    "build_training_data",
    "RouterReport",
    "ComparisonResult",
    "paired_bootstrap_ci",
    "mcnemar_test",
    "win_loss_tie",
    "generate_report",
]