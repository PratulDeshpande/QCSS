"""A refusal with hundreds of violations still reaches the client whole (quark-QCSS #11).

The violations travel in the grpc-status-details-bin trailer, and gRPC drops metadata past 8 KiB
(soft) and 16 KiB (hard). The server keeps the details under that and says how many it left out.
"""
from __future__ import annotations

import asyncio
from unittest import mock

import grpc
import pytest

from qcss.adapters.errors import invalid_argument_status
from qcss.adapters.grpc_server import serve
from qcss.client import QcssClient, QcssRpcError
from qcss.core.errors import HardwareValidationError
from qcss.runtime.jobs import JobManager
from qcss.v1 import job_pb2
from tests.integration.test_grpc_end_to_end import _can_connect_loopback, _free_port, fake_runner


def _violations(n: int) -> list[tuple[str, str]]:
    return [(f"job.program_points[{i}].main.instructions[3]",
             (f"NCO ops on qcm_rf1_seq{i % 6} closer than 4 ticks; the sequencer cannot update its phase "
              "accumulator twice within one NCO cycle")) for i in range(n)]


def test_the_packed_details_stay_under_the_metadata_soft_limit():
    for n in (1, 100, 5000):
        st = invalid_argument_status(HardwareValidationError(_violations(n)))
        details = dict(st.trailing_metadata)["grpc-status-details-bin"]
        assert len(details) * 4 / 3 < 6 * 1024                  # base64 on the wire, with room for grpc-message


@pytest.mark.anyio
@pytest.mark.parametrize("n", [100, 200, 400, 5000])
async def test_a_large_refusal_reaches_the_client_as_invalid_argument(n):
    if not _can_connect_loopback():
        pytest.skip("Loopback socket connection not permitted in current sandbox environment")

    async def refuse(job: job_pb2.Job):
        raise HardwareValidationError(_violations(n))

    jobs = JobManager(fake_runner, refuse)
    addr = f"127.0.0.1:{_free_port()}"
    server = await serve(addr, jobs)

    def submit() -> QcssRpcError:
        with QcssClient(addr, timeout_s=10) as c, pytest.raises(QcssRpcError) as info:
            c.submit(job_pb2.Job(num_shots=1))
        return info.value
    try:
        err = await asyncio.to_thread(submit)
    finally:
        await server.stop(None)
        await jobs.close()
    assert err.code is grpc.StatusCode.INVALID_ARGUMENT
    assert err.field_violations[0] == _violations(n)[0]
    shown = len(err.field_violations) - 1
    assert err.field_violations[-1][1] == f"{n - shown} more violations not shown"


def test_undecodable_details_fall_back_to_the_call_code_and_message():
    call = mock.Mock(spec=["code", "details", "trailing_metadata"])
    call.code.return_value = grpc.StatusCode.INVALID_ARGUMENT
    call.details.return_value = "refused"
    with mock.patch("qcss.client.rpc_status.from_call", side_effect=ValueError("details do not match")):
        err = QcssRpcError.from_call(call)
    assert (err.code, err.message, err.field_violations) == (grpc.StatusCode.INVALID_ARGUMENT, "refused", [])
