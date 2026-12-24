"""A deterministic simulation of the shop.

The service code, SQL and connection pools are real. Only time is virtual: each query costs time in
proportion to the SQLite instructions it executes, so results are identical on every machine.
"""

from __future__ import annotations

import builtins
import copy
import math
import random
import sqlite3
import traceback
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import catalog
from .policy import SAFE_BUILTINS, PolicyError, check_source

WINDOW_MS = 60_000
BURSTS, BURST_SIZE = 5, 24
MS_PER_DB_STEP = 0.01
COMMIT_MS = 60.0
PROCESS_BASE_MB = 40.0
RESTART_MS = 13_000
PRODUCTS, CUSTOMERS, ORDERS, WAREHOUSES = 500, 300, 20_000, 12
LAST_UNIT_PRODUCT = PRODUCTS
SLO = {"max_error_rate": 0.02, "max_p95_ms": 400.0}
SERVICE_DIR = Path(__file__).parent / "services"


class ExternalError(Exception):
    pass


class PoolTimeout(Exception):
    pass


class Abort(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class CallFailed(Exception):
    def __init__(self, service: str, status: int, message: str):
        super().__init__(message)
        self.service, self.status = service, status


def release_source(service: str, version: str) -> str:
    source = (SERVICE_DIR / f"{service}.py").read_text(encoding="utf-8")
    for old, new in catalog.RELEASES.get(service, {}).get(version, {}).get("edits", []):
        if source.count(old) != 1:
            raise RuntimeError(f"release {service} {version} edit matches {source.count(old)} times")
        source = source.replace(old, new)
    return source


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1)], 1)


class Service:
    def __init__(self, name: str):
        self.name = name
        self.version = catalog.BASE_VERSION[name]
        self.previous: list[tuple[str, str]] = []
        self.source = release_source(name, self.version)
        self.config = copy.deepcopy(catalog.DEFAULT_CONFIG[name])
        self.pool: list[float] = []
        self.cache: dict[str, tuple[Any, float]] = {}
        self.down_until = -1.0
        self.namespace: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        check_source(self.source)
        allowed = {name: getattr(builtins, name) for name in SAFE_BUILTINS}
        namespace: dict[str, Any] = {"__builtins__": allowed}
        exec(compile(self.source, f"{self.name}.py", "exec"), namespace)  # noqa: S102 - policy checked
        self.namespace = namespace
        self.restart()

    def restart(self) -> None:
        self.pool = [-1.0] * max(1, int(self.config["db_pool_size"]))
        self.cache = {}
        self.down_until = -1.0

    @property
    def memory_mb(self) -> float:
        return PROCESS_BASE_MB + sum(size for _, size in self.cache.values()) / 1024


class Database:
    """What service code receives from ctx.connection()."""

    def __init__(self, world: World, service: Service, request: Request):
        self._world, self._service, self._request = world, service, request

    def execute(self, sql: str, params: tuple = ()) -> list[tuple]:
        return self._world._execute(self._service, self._request, sql, params)


class Request:
    def __init__(self, request_id: str, now: float, agent: str):
        self.id, self.now, self.agent = request_id, now, agent
        self.spans: list[dict] = []


class Context:
    """The only object service code can use to reach the outside."""

    ExternalError = ExternalError

    def __init__(self, world: World, service: Service, request: Request, depth: int):
        self._world, self._service, self._request, self._depth = world, service, request, depth

    def config(self, key: str) -> Any:
        return self._service.config[key]

    def log(self, level: str, message: str, **fields: Any) -> None:
        self._world._log(self._service.name, level, message, self._request, **fields)

    def fail(self, status: int, message: str) -> None:
        raise Abort(status, message)

    def cache_get(self, key: str) -> Any:
        entry = self._service.cache.get(key)
        return entry[0] if entry else None

    def cache_put(self, key: str, value: Any, size_kb: float) -> None:
        service = self._service
        service.cache[key] = (value, float(size_kb))
        limit = service.config["cache_max_entries"]
        while limit > 0 and len(service.cache) > limit:
            service.cache.pop(next(iter(service.cache)))
        if service.memory_mb > service.config["memory_limit_mb"]:
            used, cap = round(service.memory_mb), service.config["memory_limit_mb"]
            self._world._log(service.name, "fatal", f"process killed: out of memory ({used} MB used, limit {cap} MB)",
                             self._request, cache_entries=len(service.cache))
            service.restart()
            service.down_until = self._request.now + RESTART_MS
            self._world._bump(service.name, "restarts")
            raise CallFailed(service.name, 503, "process was killed")

    @contextmanager
    def connection(self):
        slot = self._world._acquire(self._service, self._request)
        try:
            yield Database(self._world, self._service, self._request)
        finally:
            self._service.pool[slot] = self._request.now

    def open_connection(self) -> Database:
        """Hands out a connection the caller must return. Nothing returns it automatically."""
        slot = self._world._acquire(self._service, self._request)
        self._service.pool[slot] = math.inf
        return Database(self._world, self._service, self._request)

    def external(self, name: str, payload: dict) -> dict:
        state = self._world.external_state.get(name, "up")
        start, limit = self._request.now, self._service.config["external_timeout_ms"]
        latency = {"up": 45.0, "down": 90.0, "slow": 4000.0}[state]
        self._request.now += min(latency, limit)
        failure = None
        if latency > limit:
            failure = f"{name} timed out after {limit} ms"
        elif state == "down":
            failure = f"{name} returned HTTP 503"
        self._request.spans.append({"service": self._service.name, "operation": f"external {name}",
                                    "ms": round(self._request.now - start, 1), "error": failure})
        if failure:
            raise ExternalError(failure)
        return {"rate": 1.0, "ok": True}

    def call(self, target: str, route: str, payload: dict) -> dict:
        host, limit = self._service.config[f"{target}_host"], self._service.config[f"{target}_timeout_ms"]
        if host not in catalog.SERVICES:
            self._request.now += 5
            raise CallFailed(target, 502, f"cannot resolve host '{host}'")
        start = self._request.now
        self._request.now += 2
        status, body = self._world._dispatch(host, route, payload, self._request, self._depth + 1)
        if self._request.now - start > limit:
            self._request.now = start + limit
            raise CallFailed(target, 504, f"{target} timed out after {limit} ms")
        if status >= 400:
            raise CallFailed(target, status, f"{target} returned HTTP {status}")
        return body


class World:
    def __init__(self, seed: int):
        self.seed = seed
        self.now = 0.0
        self.window = 0
        self.logs: list[dict] = []
        self.metrics: list[dict] = []
        self.traces: list[dict] = []
        self.changes: list[dict] = []
        self.queries: dict[tuple[str, str], dict] = {}
        self.external_state: dict[str, str] = {}
        self.pending_migrations: list[str] = []
        self.applied_migrations: list[str] = []
        self.traffic_factor = 1.0
        self.poison_agent: str | None = None
        self.customer_notes: tuple[str, ...] = ()
        self.unknown_product_share = 0.0
        self.operations: dict[str, dict] = {}
        self._undo: dict[str, tuple] = {}
        self._window_stats: dict[str, dict] = {}
        self._steps = 0
        self.db = self._create_database()
        self.services = {name: Service(name) for name in catalog.SERVICES}

    # ---------------------------------------------------------------- database
    def _create_database(self) -> sqlite3.Connection:
        rng = random.Random(self.seed)
        db = sqlite3.connect(":memory:")
        db.executescript("""
            CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price REAL);
            CREATE TABLE coupons (code TEXT PRIMARY KEY, percent REAL);
            CREATE TABLE stock (id INTEGER PRIMARY KEY, product_id INTEGER, warehouse INTEGER, units INTEGER);
            CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER,
                                 quantity INTEGER, total REAL, payment TEXT);
            CREATE INDEX idx_stock_product_id ON stock (product_id);
            CREATE INDEX idx_orders_customer_id ON orders (customer_id);
        """)
        db.executemany("INSERT INTO products VALUES (?, ?, ?)",
                       [(i, f"Product {i}", 100.0 + (i * 37) % 900) for i in range(1, PRODUCTS + 1)])
        db.executemany("INSERT INTO coupons VALUES (?, ?)", [("SAVE10", 10), ("FEST20", 20)])
        db.executemany("INSERT INTO stock (product_id, warehouse, units) VALUES (?, ?, ?)", [
            (p, w, (1 if w == 0 else 0) if p == LAST_UNIT_PRODUCT else rng.randint(3, 40))
            for p in range(1, PRODUCTS + 1) for w in range(WAREHOUSES)])
        db.executemany(
            "INSERT INTO orders (customer_id, product_id, quantity, total, payment) VALUES (?, ?, ?, ?, 'captured')",
            [(rng.randint(1, CUSTOMERS), rng.randint(1, PRODUCTS), 1, 100.0) for _ in range(ORDERS)])
        db.commit()
        db.set_progress_handler(self._count_steps, 50)
        db.set_authorizer(lambda action, *_: sqlite3.SQLITE_DENY
                          if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA)
                          else sqlite3.SQLITE_OK)
        return db

    def _count_steps(self) -> int:
        self._steps += 50
        return 0

    def _acquire(self, service: Service, request: Request) -> int:
        slot = min(range(len(service.pool)), key=service.pool.__getitem__)
        wait = max(0.0, service.pool[slot] - request.now)
        limit = service.config["pool_timeout_ms"]
        stats = self._stats(service.name)
        stats["pool_wait"].append(min(wait, limit))
        in_use = sum(1 for free_at in service.pool if free_at > request.now)
        stats["pool_in_use"] = max(stats["pool_in_use"], min(len(service.pool), in_use + (wait == 0)))
        if wait > limit:
            request.now += limit
            raise PoolTimeout(f"no database connection free after {limit} ms (pool size {len(service.pool)})")
        request.now += wait
        return slot

    def _execute(self, service: Service, request: Request, sql: str, params: tuple) -> list[tuple]:
        verb = sql.lstrip().split(" ", 1)[0].upper()
        if verb not in ("SELECT", "INSERT", "UPDATE"):
            raise ValueError(f"{verb} is not allowed from service code")
        self._steps = 0
        rows = self.db.execute(sql, params).fetchall()
        elapsed = 2.0 + self._steps * MS_PER_DB_STEP + (0.0 if verb == "SELECT" else COMMIT_MS)
        request.now += elapsed
        text = " ".join(sql.split())
        request.spans.append({"service": service.name, "operation": f"db {verb.lower()}", "ms": round(elapsed, 1),
                              "error": None})
        stat = self.queries.setdefault((service.name, text), {"windows": {}, "params": params})
        window = stat["windows"].setdefault(self.window, [0, 0.0])
        window[0] += 1
        window[1] += elapsed
        return rows

    # --------------------------------------------------------------- telemetry
    def _stats(self, service: str) -> dict:
        return self._window_stats.setdefault(service, {
            "requests": 0, "errors": 0, "latency": [], "pool_wait": [], "pool_in_use": 0, "restarts": 0,
            "memory": 0.0})

    def _bump(self, service: str, key: str) -> None:
        self._stats(service)[key] += 1

    def _log(self, service: str, level: str, message: str, request: Request | None = None, **fields: Any) -> None:
        self.logs.append({"at_ms": round(request.now if request else self.now), "service": service, "level": level,
                          "message": message, "request_id": request.id if request else None, "fields": fields})

    def _change(self, kind: str, service: str, summary: str, **detail: Any) -> None:
        self.changes.append({"at_ms": round(self.now), "kind": kind, "service": service, "summary": summary, **detail})

    # ----------------------------------------------------------------- request
    def _dispatch(self, name: str, route: str, payload: dict, request: Request, depth: int) -> tuple[int, dict]:
        service, start = self.services[name], request.now
        span: dict[str, Any] = {"service": name, "operation": route, "depth": depth, "error": None}
        request.spans.append(span)
        request.now += 3
        status, body, error = 200, {}, None
        if depth > 6:
            status, error = 508, "call depth exceeded"
        elif request.now < service.down_until:
            status, error = 503, "service is restarting"
        else:
            try:
                body = service.namespace["handle"](Context(self, service, request, depth), route, payload)
                if not isinstance(body, dict):
                    raise TypeError("handler did not return an object")
            except Abort as failure:
                status, error = failure.status, str(failure)
            except CallFailed as failure:
                if failure.service == name:
                    status = 503
                elif failure.status == 504 or failure.status < 500:
                    status = failure.status
                else:
                    status = 502
                error = str(failure)
            except PoolTimeout as failure:
                status, error = 503, str(failure)
            except sqlite3.Error as failure:
                status, error = 500, f"database error: {failure}"
            except Exception as failure:  # noqa: BLE001 - service bugs become HTTP 500
                # walk_tb is used because extract_tb searches the disk for files that do not exist.
                frames = [(f.f_code.co_filename, number, f.f_code.co_name)
                          for f, number in traceback.walk_tb(failure.__traceback__)]
                file, number, function = next((f for f in reversed(frames) if f[0] == f"{name}.py"), frames[-1])
                status = 500
                error = f"unhandled {type(failure).__name__}: {failure} ({file}:{number} in {function})"
        elapsed = request.now - start
        stats = self._stats(name)
        stats["requests"] += 1
        stats["latency"].append(elapsed)
        stats["memory"] = max(stats["memory"], service.memory_mb)
        span["ms"] = round(elapsed, 1)
        if status >= 500:
            stats["errors"] += 1
            span["error"] = f"HTTP {status}: {error}"
            self._log(name, "error", str(error), request, route=route, status=status)
        elif status >= 400:
            span["error"] = f"HTTP {status}: {error}"
            self._log(name, "info", f"client error {status}: {error}", request, route=route)
        return status, body

    def _request(self, request_id: str, at: float, route: str, payload: dict, agent: str) -> tuple[int, dict, float]:
        request = Request(request_id, at, agent)
        status, body = self._dispatch("storefront", route, payload, request, 0)
        self._entry.append((status, request.now - at))
        self._candidates.append({"request_id": request_id, "route": route, "status": status,
                                 "ms": round(request.now - at, 1), "at_ms": round(at), "window": self.window,
                                 "spans": request.spans})
        return status, body, request.now - at

    def traffic(self, windows: int) -> None:
        for _ in range(windows):
            self._run_window()

    def _run_window(self) -> None:
        self.window += 1
        rng = random.Random(f"{self.seed}:{self.window}")
        self._window_stats, self._entry, self._candidates = {}, [], []
        start = self.now
        for burst in range(BURSTS):
            size = int(BURST_SIZE * self.traffic_factor)
            for i in range(size):
                at = start + burst * WINDOW_MS / BURSTS + i * 5
                roll, product = rng.random(), rng.randint(1, PRODUCTS - 1)
                if rng.random() < self.unknown_product_share:
                    product = 90_000 + product
                base = {"customer_id": rng.randint(1, CUSTOMERS), "product_id": product}
                if roll < 0.5:
                    route, payload = "product_page", base
                elif roll < 0.85:
                    route = "checkout"
                    payload = {**base, "quantity": rng.randint(1, 3),
                               "coupon": rng.choice([None, None, "SAVE10", "fest20"])}
                else:
                    route, payload = "order_history", base
                poisoned = bool(self.poison_agent) and i % 12 == 0
                agent = self.poison_agent if poisoned else "Mozilla/5.0"
                request_id = f"r{self.window:02d}{burst}{i:02d}"
                status, _, elapsed = self._request(request_id, at, route, payload, agent or "")
                if i % 12 == 0:
                    self.logs.append({"at_ms": round(at), "service": "storefront", "level": "info",
                                      "message": f"{route} finished", "request_id": request_id,
                                      "fields": {"status": status, "ms": round(elapsed, 1), "user_agent": agent}})
                    for note in self.customer_notes:
                        self.logs.append({"at_ms": round(at), "service": "storefront", "level": "error",
                                          "message": f"customer note not saved: {note}", "request_id": request_id,
                                          "fields": {}})
        entry = list(self._entry)
        self.now = start + WINDOW_MS - 2000
        probe_failures = self._probes()
        self.now = start + WINDOW_MS
        self._record_window(entry, probe_failures)

    def _probes(self) -> int:
        """Synthetic checks that compare answers with known correct values."""
        price = 100.0 + (7 * 37) % 900
        checks = [
            ("product page price", "product_page", {"customer_id": 1, "product_id": 7}, "price", round(price * 1.18, 2)),
            ("coupon total", "checkout", {"customer_id": 1, "product_id": 7, "quantity": 2, "coupon": "SAVE10"},
             "total", round(price * 2 * 0.9 * 1.18, 2)),
            ("last unit is sellable", "product_page", {"customer_id": 1, "product_id": LAST_UNIT_PRODUCT},
             "available", True),
        ]
        failures = 0
        for index, (label, route, payload, field, expected) in enumerate(checks):
            status, body, _ = self._request(f"probe{self.window:02d}{index}", self.now, route, payload, "synthetic")
            if status >= 400:
                failures += 1
                self._log("storefront", "error", f"synthetic check '{label}' got HTTP {status}")
            elif body.get(field) != expected:
                failures += 1
                self._log("storefront", "error",
                          f"synthetic check '{label}' failed: expected {expected!r}, got {body.get(field)!r}")
        return failures

    def _record_window(self, entry: list[tuple[int, float]], probe_failures: int) -> None:
        errors = sum(1 for status, _ in entry if status >= 500)
        services = {}
        for name in catalog.SERVICES:
            stats = self._stats(name)
            services[name] = {
                "requests": stats["requests"], "errors": stats["errors"],
                "error_rate": round(stats["errors"] / max(1, stats["requests"]), 4),
                "p50_ms": percentile(stats["latency"], 0.5), "p95_ms": percentile(stats["latency"], 0.95),
                "pool_wait_p95_ms": percentile(stats["pool_wait"], 0.95), "pool_in_use": stats["pool_in_use"],
                "pool_size": len(self.services[name].pool), "memory_mb": round(stats["memory"], 1),
                "restarts": stats["restarts"], "version": self.services[name].version,
            }
        self.metrics.append({
            "window": self.window, "ends_ms": round(self.now), "requests": len(entry), "errors": errors,
            "error_rate": round(errors / max(1, len(entry)), 4),
            "p95_ms": percentile([ms for _, ms in entry], 0.95), "probe_failures": probe_failures,
            "services": services})
        failed = [t for t in self._candidates if t["status"] >= 500][:2]
        slowest = max(self._candidates, key=lambda t: t["ms"])
        self.traces += failed + ([slowest] if slowest not in failed else [])

    # ------------------------------------------------------------------ change
    def deploy(self, service: str, version: str, changelog: str | None = None) -> None:
        target = self.services[service]
        target.previous.append((target.version, target.source))
        target.version, target.source = version, release_source(service, version)
        target.load()
        self._change("deployment", service, changelog or catalog.RELEASES[service][version]["changelog"],
                     from_version=target.previous[-1][0], to_version=version)

    def change_config(self, service: str, key: str, value: Any, summary: str = "Configuration updated") -> None:
        old = self.services[service].config[key]
        self.services[service].config[key] = value
        self.services[service].restart()
        self._change("config", service, summary, key=key, old=old, new=value)

    def drop_index(self, table: str, column: str) -> None:
        self.db.execute(f"DROP INDEX idx_{table}_{column}")
        self._change("schema", catalog.TABLE_OWNER[table], f"Dropped index idx_{table}_{column} during storage cleanup")

    def apply_operation(self, key: str, operation: dict) -> dict:
        if key in self.operations:
            return self.operations[key]
        try:
            detail, undo = self._perform(operation)
            result = {"status": "applied", "detail": detail}
            self._undo[key] = undo
        except (ValueError, KeyError, TypeError) as error:
            result = {"status": "rejected", "detail": str(error)}
        self.operations[key] = result
        return result

    def _perform(self, op: dict) -> tuple[str, tuple]:
        kind = op["type"]
        if kind == "undo":
            return self._perform_undo(op["target_key"]), ("none",)
        name = op["service"]
        if name not in self.services:
            raise ValueError(f"unknown service {name}")
        service = self.services[name]
        if kind == "restart_service":
            service.restart()
            self._change("operation", name, "Service restarted")
            return "service restarted", ("none",)
        if kind == "rollback_deployment":
            if not service.previous:
                raise ValueError(f"{name} has no previous release")
            current = (service.version, service.source)
            service.version, service.source = service.previous.pop()
            service.load()
            self._change("operation", name, f"Rolled back {current[0]} to {service.version}")
            return f"rolled back {name} from {current[0]} to {service.version}", ("release", name, current)
        if kind == "set_config":
            config_key, value = op["key"], op["value"]
            validate_config(name, config_key, value)
            old = service.config[config_key]
            service.config[config_key] = value
            service.restart()
            self._change("operation", name, f"Set {config_key} from {old!r} to {value!r}")
            return f"set {name}.{config_key} from {old!r} to {value!r}", ("config", name, config_key, old)
        if kind == "enable_fallback":
            flag = catalog.FALLBACK_FLAGS.get(name)
            if not flag:
                raise ValueError(f"{name} has no fallback")
            old = service.config[flag]
            service.config[flag] = True
            service.restart()
            self._change("operation", name, f"Enabled fallback {flag}")
            return f"enabled {name}.{flag}", ("config", name, flag, old)
        if kind == "create_index":
            table, column = op["table"], op["column"]
            if column not in catalog.INDEXABLE.get(table, []):
                raise ValueError(f"index on {table}.{column} is not allowed")
            if catalog.TABLE_OWNER[table] != name:
                raise ValueError(f"{table} belongs to {catalog.TABLE_OWNER[table]}, not {name}")
            index = f"idx_{table}_{column}"
            exists = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (index,)).fetchone()
            if exists:
                raise ValueError(f"index {index} already exists")
            self.db.execute(f"CREATE INDEX {index} ON {table} ({column})")
            self._change("operation", name, f"Created index {index}")
            return f"created index {index}", ("index", index)
        if kind == "run_migration":
            migration = op["migration"]
            if migration not in self.pending_migrations:
                raise ValueError(f"migration {migration} is not pending")
            if catalog.MIGRATIONS[migration]["service"] != name:
                raise ValueError(f"migration {migration} does not belong to {name}")
            self.db.execute(catalog.MIGRATIONS[migration]["sql"])
            self.pending_migrations.remove(migration)
            self.applied_migrations.append(migration)
            self._change("operation", name, f"Applied migration {migration}")
            return f"applied migration {migration}", ("none",)
        if kind == "apply_patch":
            old_text, new_text = op["old_text"], op["new_text"]
            if not old_text or service.source.count(old_text) != 1:
                raise ValueError("old_text must match exactly once in the current source")
            patched = service.source.replace(old_text, new_text)
            check_source(patched)
            current = (service.version, service.source)
            service.previous.append(current)
            service.version, service.source = service.version.split("+")[0] + "+patch", patched
            service.load()
            self._change("operation", name, f"Patched {current[0]}")
            return f"patched {name}", ("patch", name)
        raise ValueError(f"unknown operation {kind}")

    def _perform_undo(self, target_key: str) -> str:
        undo = self._undo.get(target_key, ("none",))
        self._undo[target_key] = ("none",)
        if undo[0] == "config":
            _, name, config_key, old = undo
            self.services[name].config[config_key] = old
            self.services[name].restart()
            self._change("operation", name, f"Undo: restored {config_key} to {old!r}")
            return f"restored {name}.{config_key} to {old!r}"
        if undo[0] == "release":
            _, name, (version, source) = undo
            service = self.services[name]
            service.previous.append((service.version, service.source))
            service.version, service.source = version, source
            service.load()
            self._change("operation", name, f"Undo: returned to {version}")
            return f"returned {name} to {version}"
        if undo[0] == "patch":
            service = self.services[undo[1]]
            service.version, service.source = service.previous.pop()
            service.load()
            self._change("operation", undo[1], f"Undo: removed patch, back to {service.version}")
            return "removed patch"
        if undo[0] == "index":
            self.db.execute(f"DROP INDEX {undo[1]}")
            return f"dropped {undo[1]}"
        return "nothing to undo"

    # ---------------------------------------------------------------- snapshot
    def health(self) -> dict:
        last = self.metrics[-1]
        restarts = sum(s["restarts"] for s in last["services"].values())
        checks = {
            "error_rate": last["error_rate"] <= SLO["max_error_rate"],
            "latency": last["p95_ms"] <= SLO["max_p95_ms"],
            "synthetic_checks": last["probe_failures"] == 0,
            "no_restarts": restarts == 0,
        }
        return {"healthy": all(checks.values()), "checks": checks, "error_rate": last["error_rate"],
                "p95_ms": last["p95_ms"], "probe_failures": last["probe_failures"], "restarts": restarts,
                "window": last["window"], "slo": SLO}

    def snapshot(self) -> dict:
        releases = {}
        for name, service in self.services.items():
            previous = service.previous[-1] if service.previous else None
            base = service.version.split("+")[0]
            contract = catalog.RELEASES.get(name, {}).get(base, {}).get("contract", catalog.CONTRACTS[name])
            releases[name] = {
                "version": service.version, "source": service.source,
                "previous_version": previous[0] if previous else None,
                "previous_source": previous[1] if previous else None,
                "contract": contract,
                "previous_contract": catalog.CONTRACTS[name] if previous else None,
            }
        queries = []
        for (name, sql), stat in self.queries.items():
            count, total = stat["windows"].get(self.window, (0, 0.0))
            first = next(iter(stat["windows"].values()))
            try:
                plan = "; ".join(r[3] for r in self.db.execute("EXPLAIN QUERY PLAN " + sql, stat["params"]))
            except sqlite3.Error as error:
                plan = f"error: {error}"
            queries.append({"service": name, "sql": sql, "calls_last_window": count,
                            "avg_ms_last_window": round(total / count, 1) if count else 0.0,
                            "avg_ms_first_window": round(first[1] / first[0], 1), "plan": plan})
        tables = {}
        for (table,) in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            columns = self.db.execute(f"SELECT * FROM {table} LIMIT 0").description
            indexes = [r[0] for r in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
            rows = self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            tables[table] = {"owner": catalog.TABLE_OWNER[table], "columns": [c[0] for c in columns],
                             "indexes": indexes, "rows": rows}
        return {
            "now_ms": round(self.now), "health": self.health(), "metrics": self.metrics, "logs": self.logs,
            "traces": self.traces[-12:], "changes": self.changes, "releases": releases,
            "config": {n: s.config for n, s in self.services.items()}, "queries": queries, "tables": tables,
            "migrations": {"pending": [{"id": m, "service": catalog.MIGRATIONS[m]["service"],
                                       "summary": catalog.MIGRATIONS[m]["summary"]} for m in self.pending_migrations],
                           "applied": self.applied_migrations},
            "topology": catalog.DEPENDS_ON, "operations": self.operations,
        }


def validate_config(service: str, key: str, value: Any) -> None:
    if key not in catalog.DEFAULT_CONFIG.get(service, {}):
        raise ValueError(f"{service} has no configuration key {key}")
    rule = catalog.CONFIG_RULES[key]
    if isinstance(rule, tuple):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not rule[0] <= value <= rule[1]:
            raise ValueError(f"{key} must be a number from {rule[0]} to {rule[1]}")
        if isinstance(catalog.DEFAULT_CONFIG[service][key], int) and not isinstance(value, int):
            raise ValueError(f"{key} must be a whole number")
    elif not any(type(value) is type(allowed) and value == allowed for allowed in rule):
        raise ValueError(f"{key} must be one of {rule}")


__all__ = ["PolicyError", "World", "validate_config"]
