"""Central, serializable run configuration — the single source of truth for every
seed and hyperparameter the pipeline uses.

Reproducibility rests on this: a run records the exact RunConfig it used (in
reports/manifest.json and marts.run_manifest), and re-running with the same
RunConfig reproduces the same dataset splits, model fits and metrics. Nothing
here is a secret, so the whole object is safe to log and persist.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field

# Base-learner hyperparameters shared by every meta-learner (see liftlab/uplift.py).
# random_state is what makes the gradient-boosting fit deterministic.
HGB_PARAMS: dict = {"max_iter": 200, "learning_rate": 0.1, "max_leaf_nodes": 31, "random_state": 0}


@dataclass
class RunConfig:
    """Every knob that affects a result. Defaults match the values hard-wired in
    liftlab/uplift.py so existing verified numbers are reproduced exactly."""

    criteo_sample_n: int = 2_000_000       # rows sampled from the 14M to fit uplift models
    sample_seed: int = 7                   # reservoir-sample seed (uplift.sample)
    split_seed: int = 0                    # train/test split + model random_state
    test_frac: float = 0.4                 # held-out fraction for policy evaluation
    n_boot: int = 200                      # bootstrap resamples for Qini / uplift CIs
    top_k: float = 0.3                     # targeting fraction headline metrics report
    hgb_params: dict = field(default_factory=lambda: dict(HGB_PARAMS))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "RunConfig":
        known = {f: d[f] for f in cls.__dataclass_fields__ if f in d}
        return cls(**known)

    def fingerprint(self) -> str:
        """Short stable hash of the whole config — the identity used in version ids."""
        blob = json.dumps(self.to_dict(), sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]


DEFAULT = RunConfig()
