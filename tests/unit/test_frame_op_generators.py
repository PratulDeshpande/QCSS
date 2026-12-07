"""A frame op counts against the NCO of a generator only where the program uses that generator for the frame.

Cross-resonance channels sit on the control's drive generator but bind to the target's frame, so a
virtual Z on the target is an NCO update on the control's generator only when the program plays the
cross-resonance drive (quark-QCSS #7).
"""
from __future__ import annotations

import pytest

from qcss.config.loader import load_device, load_profile
from qcss.core.errors import HardwareValidationError
from qcss.runtime.runner import SimulationContext
from qcss.v1 import job_pb2

QBLOX = load_profile("src/qcss/config/profiles/qblox_cluster_5q.yaml")
DEV = load_device("src/qcss/config/devices/transmon_5q.yaml")


def _job(qubits: list[int], rz: list[int], *, cr: str | None = None) -> job_pb2.Job:
    """A pi pulse on each qubit, then same-tick virtual Zs on the `rz` frames, then a readout of each qubit."""
    j = job_pb2.Job(num_shots=10)
    j.waveform_library["pi"].CopyFrom(job_pb2.Waveform(shape=job_pb2.WAVEFORM_SHAPE_SQUARE, length_samples=40))
    ins = j.main.instructions
    for q in qubits:
        ins.add(start_tick=0, play=job_pb2.Play(channel_id=f"xy_q{q}", waveform_id="pi", amplitude=0.5))
    for q in rz:
        ins.add(start_tick=40, shift_phase=job_pb2.ShiftPhase(frame_id=f"q{q}", delta_rad=0.3))
    if cr is not None:
        ins.add(start_tick=80, play=job_pb2.Play(channel_id=cr, waveform_id="pi", amplitude=0.1))
    for q in qubits:
        ins.add(start_tick=160, acquire=job_pb2.Acquire(channel_id=f"ro_q{q}", integration_ticks=400,
                                                        mode=job_pb2.ACQUISITION_MODE_DISCRIMINATED,
                                                        result_key=f"q{q}"))
    return j


@pytest.mark.parametrize("rz", [[0, 1], [0, 3], [1, 2], [3, 4]])
def test_same_tick_virtual_z_on_coupled_qubits_is_accepted(rz):
    SimulationContext(QBLOX, DEV).plan(_job(rz, rz))


def test_a_played_cross_resonance_drive_still_shares_the_control_generator():
    with pytest.raises(HardwareValidationError, match="NCO ops on"):
        SimulationContext(QBLOX, DEV).plan(_job([0, 1], [0, 1], cr="cr_q0_q1"))


def test_two_shifts_of_one_frame_at_one_tick_are_still_two_nco_updates():
    with pytest.raises(HardwareValidationError, match="NCO ops on"):
        SimulationContext(QBLOX, DEV).plan(_job([0], [0, 0]))
