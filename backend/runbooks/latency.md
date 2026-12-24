# Slow requests

## Find where the time is spent
Compare the latency of each service. A caller is slow whenever something it calls is slow, so follow the chain to the deepest slow service. Then compare time spent in database steps with time spent in calls to others.

## Slow database queries
A query whose average time jumped usually lost an index or was rewritten so the index cannot be used. Look at the query plan. SCAN means every row is read and SEARCH means an index is used. If an index was dropped, create it again. If a new release wraps the indexed column in a function or cast, roll the release back.

## Slow external providers
If one external step takes seconds or reaches its timeout, the provider is the cause. Use the fallback when the service has one. Raising the timeout only makes callers wait longer.
