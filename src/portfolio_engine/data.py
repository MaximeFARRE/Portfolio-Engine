"""Public access to the separate Financial Data Engine and its local database.

The imported functions retain the source package's parameters, return values,
warnings and errors. Synchronization returns a result for each attempted series.
"""

from financial_data import (
    ensure,
    get,
    get_prices,
    metadata,
    register_catalog,
    search,
    search_catalog,
    status,
    sync as refresh,
    sync_vintage,
)

__all__ = [
    "ensure",
    "get",
    "get_prices",
    "metadata",
    "register_catalog",
    "search",
    "search_catalog",
    "status",
    "refresh",
    "sync_vintage",
]
