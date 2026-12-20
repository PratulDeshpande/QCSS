"""Leftovers of the launch-hardening audit: library-level bind guard, seed range, lifter cache size."""
from typing import Any, cast

import numpy as np
import pytest
from click.testing import CliRunner

from qcss.adapters.admin_server import serve_admin
from qcss.adapters.grpc_server import UnsafeBindError, serve
from qcss.cli import app
from qcss.physics.lifter import _lift_cached, lift_1q
from qcss.runtime.jobs import JobManager


@pytest.mark.anyio
async def test_serve_refuses_a_network_bind_without_tls_and_token():
    jobs = JobManager(cast(Any, None), cast(Any, None))      # never runs a job
    try:
        with pytest.raises(UnsafeBindError):
            await serve("0.0.0.0:0", jobs)
        with pytest.raises(UnsafeBindError):
            await serve_admin("0.0.0.0:0", None)  # type: ignore[arg-type]
    finally:
        await jobs.close()


def test_a_negative_seed_is_a_usage_error():
    result = CliRunner().invoke(app, ["serve", "--seed", "-1", "--host", "0.0.0.0"])   # the host stops a real start
    assert result.exit_code == 2 and "--seed" in result.output


def test_a_long_waveform_is_not_kept_in_the_lifter_cache():
    _lift_cached.cache_clear()
    lift_1q(np.full(5000, 1e-4), 0.5, -1.0)          # 80 kB: 4096 such entries would be hundreds of MB
    assert _lift_cached.cache_info().currsize == 0
    lift_1q(np.full(40, 1e-2), 0.5, -1.0)
    assert _lift_cached.cache_info().currsize == 1
