"""Ten harder faults, separate from the 26 core scenarios so that the main benchmark stays comparable.

In the core set one look at metrics, error logs and the list of changes is often enough. Here it is not:
the most suspicious change is innocent, or two things are broken at once. There are five kinds of difficulty.
Each has one dev and one holdout case. The answers are for scoring and must never reach the agent.
"""

from __future__ import annotations

from .scenarios import Scenario, _all, _config, _deploy, _external, _index, _rollback
from .world import World


def _unused_index(world: World) -> None:
    """Drops an index that no query uses. It looks guilty and changes nothing."""
    world.db.execute("CREATE INDEX idx_orders_product_id ON orders (product_id)")
    world.drop_index("orders", "product_id")


FALLBACK = {"type": "enable_fallback", "service": "orders"}
STOCK_INDEX = {"type": "create_index", "service": "inventory", "table": "stock", "column": "product_id"}
ORDERS_INDEX = {"type": "create_index", "service": "orders", "table": "orders", "column": "customer_id"}

HARD: tuple[Scenario, ...] = (
    # The release that mentions the broken thing only renames a variable. The bug is in another service.
    Scenario("hard-price", "Product pages show wrong prices", "dev", "hard", "storefront", "code_bug",
             _all(_deploy("storefront", "4.2.0"), _deploy("orders", "3.4.1"), _deploy("pricing", "2.3.1")),
             _rollback("storefront"), tags=("wrong suspect",)),
    Scenario("hard-coupon", "Order totals with a coupon are wrong", "holdout", "hard", "pricing", "code_bug",
             _all(_deploy("pricing", "2.6.0"), _deploy("orders", "3.6.1"), _deploy("inventory", "1.8.1")),
             _rollback("pricing"), tags=("wrong suspect",)),
    # An index was dropped, but nothing used it. A release rewrote the query so that it cannot use its index.
    Scenario("hard-history", "Order history is slow after a clean-up", "dev", "hard", "orders", "slow_query",
             _all(_deploy("orders", "3.7.0"), _unused_index, _deploy("pricing", "2.3.1")),
             _rollback("orders"), (("orders", "code_bug"),), tags=("innocent index",)),
    Scenario("hard-stock", "The shop is slow after a clean-up", "holdout", "hard", "inventory", "slow_query",
             _all(_deploy("inventory", "1.9.6"), _unused_index,
                  _config("storefront", "inventory_timeout_ms", 900, "Tune timeouts")),
             _rollback("inventory"), (("inventory", "code_bug"),), tags=("innocent index",)),
    # A setting of the right kind changed, but restoring it does not help. A release needs far more of the resource.
    Scenario("hard-memory", "Prices fail again and again", "dev", "hard", "pricing", "resource_limit",
             _all(_deploy("pricing", "2.7.0"), _config("pricing", "cache_max_entries", 110, "Tune cache")),
             _rollback("pricing"), (("pricing", "code_bug"),), tags=("innocent memory setting",)),
    Scenario("hard-session", "The storefront restarts again and again", "holdout", "hard", "storefront",
             "resource_limit",
             _all(_deploy("storefront", "4.3.0"), _config("storefront", "memory_limit_mb", 240, "Save some memory")),
             _rollback("storefront"), (("storefront", "code_bug"),), tags=("innocent memory setting",)),
    Scenario("hard-pool", "Orders stop working after a while", "dev", "hard", "orders", "pool_exhaustion",
             _all(_deploy("orders", "3.8.0"), _config("orders", "db_pool_size", 7, "Reduce database connections")),
             _rollback("orders"), (("orders", "code_bug"),), tags=("innocent pool setting",)),
    Scenario("hard-leak", "Prices stop loading after a while", "holdout", "hard", "pricing", "pool_exhaustion",
             _all(_deploy("pricing", "2.8.0"), _config("pricing", "db_pool_size", 6, "Reduce database connections")),
             _rollback("pricing"), (("pricing", "code_bug"),), tags=("innocent pool setting",)),
    # Two independent faults. Each needs its own fix and its own approval.
    Scenario("hard-double-payment", "The shop is slow and payments fail", "dev", "hard", "orders",
             "dependency_failure", _all(_index("stock", "product_id"), _external("paygate", "down")),
             FALLBACK, (("inventory", "slow_query"),), tags=("two faults",), second_fix=STOCK_INDEX),
    Scenario("hard-double-coupon", "Order history is slow and totals are wrong", "holdout", "hard", "pricing",
             "code_bug", _all(_deploy("pricing", "2.5.0"), _index("orders", "customer_id")),
             _rollback("pricing"), (("orders", "slow_query"),), tags=("two faults",), second_fix=ORDERS_INDEX),
)
HARD_BY_ID = {scenario.id: scenario for scenario in HARD}
