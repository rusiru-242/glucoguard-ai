"""Hypothesis fuzzing of the request schemas (Modules A, B, C and combined).

Each case starts from a valid example and mutates fields: drops them, swaps in values of the
wrong type, out-of-range or extreme numbers, odd strings, nested containers, unknown keys. The
API must answer either 200 with a known status or 422 problem+json with field errors; never a
500, and never a response that echoes a stack trace.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from backend.app.schemas import examples as ex
from backend.app.services.registry import ModelRegistry, ModulePaths
from tests.backend.conftest import make_client
from tests.backend.helpers import API

STATUSES = {"ok", "not_applicable", "insufficient_data", "invalid"}

scalars = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(10**20), max_value=10**20),
    st.floats(allow_nan=False, allow_infinity=False),
    st.sampled_from([0, -1, 1e308, -1e-308, 999999, 0.5, 20, 80, 120]),
    st.text(max_size=40),
    st.sampled_from(["", " ", "NaN", "None", "NULL", "=1+1", "Ω", "\x00", "1e400", "true"]),
)
values = st.one_of(
    scalars,
    st.lists(scalars, max_size=3),
    st.dictionaries(st.text(max_size=5), scalars, max_size=3),
)


def _mutate(base: dict[str, Any], draw: Any, depth: int = 0) -> Any:
    out = copy.deepcopy(base)
    keys = list(out)
    for k in draw(st.lists(st.sampled_from(keys), max_size=len(keys), unique=True)):
        action = draw(st.sampled_from(["drop", "replace", "recurse"]))
        if action == "drop":
            out.pop(k)
        elif action == "recurse" and isinstance(out[k], dict) and depth < 2:
            out[k] = _mutate(out[k], draw, depth + 1)
        else:
            out[k] = draw(values)
    if draw(st.booleans()):
        out[draw(st.text(min_size=1, max_size=8))] = draw(scalars)
    return out


@st.composite
def bodies(draw: Any, base: dict[str, Any]) -> Any:
    # mostly mutated examples; sometimes an entirely arbitrary JSON value
    if draw(st.integers(0, 9)) == 0:
        return draw(values)
    return _mutate(base, draw)


@pytest.fixture(scope="module")
def fuzz_client(
    tmp_path_factory: pytest.TempPathFactory,
    module_paths: dict[str, ModulePaths],
    registry: ModelRegistry,
) -> Iterator[TestClient]:
    tmp: Path = tmp_path_factory.mktemp("fuzz")
    with make_client(tmp, module_paths, registry) as c:
        yield c


def _check(client: TestClient, path: str, body: Any) -> None:
    r = client.post(
        f"{API}{path}",
        content=json.dumps(body),
        headers={"content-type": "application/json"},
        params={"explain": "false"},
    )
    assert r.status_code in (200, 422), (r.status_code, r.text[:300])
    assert "traceback" not in r.text.lower()
    data = r.json()
    if r.status_code == 422:
        assert r.headers["content-type"].startswith("application/problem+json")
        assert data["status"] == 422 and isinstance(data.get("field_errors", []), list)
        return
    if path == "/predict/combined":
        for key in ("early_detection", "complications", "readmission"):
            if key in data["modules"]:
                assert data["modules"][key]["status"] in STATUSES
    else:
        assert data["status"] in STATUSES


FUZZ = settings(
    max_examples=150,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


@FUZZ
@given(body=bodies(ex.EARLY_DETECTION))
def test_fuzz_early_detection(fuzz_client: TestClient, body: Any) -> None:
    _check(fuzz_client, "/predict/early-detection", body)


@FUZZ
@given(body=bodies(ex.COMPLICATIONS))
def test_fuzz_complications(fuzz_client: TestClient, body: Any) -> None:
    _check(fuzz_client, "/predict/complications", body)


@FUZZ
@given(body=bodies(ex.READMISSION))
def test_fuzz_readmission(fuzz_client: TestClient, body: Any) -> None:
    _check(fuzz_client, "/predict/readmission", body)


@FUZZ
@given(body=bodies(ex.COMBINED))
def test_fuzz_combined(fuzz_client: TestClient, body: Any) -> None:
    _check(fuzz_client, "/predict/combined", body)


@pytest.mark.parametrize(
    "raw", [b"", b"{", b"null", b"[]", b'"x"', b"NaN", b'{"age_years": NaN}', b"\xff\xfe"]
)
@pytest.mark.parametrize("path", ["early-detection", "complications", "readmission", "combined"])
def test_malformed_json_is_422(fuzz_client: TestClient, path: str, raw: bytes) -> None:
    r = fuzz_client.post(
        f"{API}/predict/{path}", content=raw, headers={"content-type": "application/json"}
    )
    assert r.status_code == 422, r.text[:300]
