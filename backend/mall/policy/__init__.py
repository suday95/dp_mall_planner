from mall.policy.base import Policy
from mall.policy.baselines import InventoryOnlyPolicy, ShelfFirstPolicy


def get_policy(name: str) -> Policy:
    from mall.policy.dp import DPOptimalPolicy  # local import keeps numpy planning code off the import path of baselines

    policies = {c.name: c for c in (DPOptimalPolicy, ShelfFirstPolicy, InventoryOnlyPolicy)}
    if name not in policies:
        raise ValueError(f"unknown policy {name!r}; choose from {sorted(policies)}")
    return policies[name]()
