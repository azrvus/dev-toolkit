import time

from dev_toolkit.cache import ttl_cache


def test_ttl_cache_hit_and_miss():
    calls = 0

    @ttl_cache(ttl=10.0, maxsize=10)
    def add(a: int, b: int) -> int:
        nonlocal calls
        calls += 1
        return a + b

    assert add(1, 2) == 3
    assert calls == 1
    assert add(1, 2) == 3
    assert calls == 1  # Cache hit

    info = add.cache_info()
    assert info.hits == 1
    assert info.misses == 1
    assert info.currsize == 1


def test_ttl_cache_expiration():
    calls = 0

    @ttl_cache(ttl=0.1, maxsize=10)
    def getValue() -> int:
        nonlocal calls
        calls += 1
        return 42

    assert getValue() == 42
    assert calls == 1

    time.sleep(0.15)

    assert getValue() == 42
    assert calls == 2  # Expired, recalculated


def test_ttl_cache_maxsize_eviction():
    @ttl_cache(ttl=10.0, maxsize=2)
    def identity(x: int) -> int:
        return x

    identity(1)
    identity(2)
    assert identity.cache_info().currsize == 2

    identity(3)  # Evicts 1
    assert identity.cache_info().currsize == 2

    identity.cache_clear()
    assert identity.cache_info().currsize == 0
    assert identity.cache_info().hits == 0


def test_slow_computation_receives_full_ttl(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr("dev_toolkit.cache.time.monotonic", lambda: clock[0])
    calls = []

    @ttl_cache(ttl=5.0)
    def slow_value():
        calls.append(1)
        clock[0] += 10.0
        return len(calls)

    assert slow_value() == 1
    # Computation took longer than the TTL, but its fresh result remains cached.
    clock[0] = 14.9
    assert slow_value() == 1
    assert len(calls) == 1
    # The entry expires exactly five seconds after the computation completed.
    clock[0] = 15.0
    assert slow_value() == 2
    assert len(calls) == 2
    assert slow_value.cache_info().hits == 1
    assert slow_value.cache_info().misses == 2
