"""gRPC error mapping with rich google.rpc.Status details."""
from __future__ import annotations

import grpc
from google.rpc import code_pb2, error_details_pb2, status_pb2
from grpc_status import rpc_status

from qcss.core.errors import HardwareValidationError

# The details travel base64-encoded in the grpc-status-details-bin trailer, beside grpc-message (at most
# 1000 characters). gRPC drops metadata past 8 KiB at random and always past 16 KiB, so the serialised
# Status stays under this, which is about 5.3 KiB on the wire.
DETAILS_BUDGET_BYTES = 4000
_SUMMARY_RESERVE_BYTES = 120            # Any's type URL and the closing "N more violations" entry


def invalid_argument_status(err: HardwareValidationError) -> grpc.Status:
    st = status_pb2.Status(code=code_pb2.INVALID_ARGUMENT, message=str(err)[:1000])
    br = error_details_pb2.BadRequest()
    room = DETAILS_BUDGET_BYTES - _SUMMARY_RESERVE_BYTES - st.ByteSize()
    for i, (p, d) in enumerate(err.violations):
        br.field_violations.add(field=p[:300], description=d[:500])
        if br.ByteSize() > room:
            del br.field_violations[-1]
            br.field_violations.add(field="job", description=f"{len(err.violations) - i} more violations not shown")
            break
    st.details.add().Pack(br)
    return rpc_status.to_status(st)


def failed_precondition_status(kind: str, subject: str, description: str) -> grpc.Status:
    """Tier routing refusals and stale calibration epochs (the job is valid, the system state is not)."""
    pf = error_details_pb2.PreconditionFailure(
        violations=[error_details_pb2.PreconditionFailure.Violation(type=kind, subject=subject,
                                                                    description=description[:1000])])
    st = status_pb2.Status(code=code_pb2.FAILED_PRECONDITION, message=description[:1000])
    st.details.add().Pack(pf)
    return rpc_status.to_status(st)
