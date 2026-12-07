"""How the technician puts a calibration in place: whole sets only, and only physically possible ones (M1, M2)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from qcss.technician import Technician, calibration_set_digest


def _params(amplitude: float = 0.5, duration: float = 40, frequency: float = 5.0e9) -> dict:
    return {
        "settings": {"nshots": 1000, "relaxation_time": 300000},
        "configs": {"0/drive": {"kind": "iq", "frequency": frequency}},
        "native_gates": {"single_qubit": {"0": {"RX": [["0/drive", {
            "kind": "pulse", "duration": duration, "amplitude": amplitude,
            "envelope": {"kind": "gaussian", "rel_sigma": 0.2}, "relative_phase": 0.0}]]}}},
    }


def _write_set(folder: Path, params: dict, calibration: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "parameters.json").write_text(json.dumps(params), encoding="utf-8")
    (folder / "calibration.json").write_text(json.dumps(calibration), encoding="utf-8")


@pytest.fixture
def tech(tmp_path) -> Technician:
    _write_set(tmp_path / "platforms" / "p", _params(), {"single_qubits": {"0": {"t1": [20e-6, 1e-6]}}})
    return Technician(tmp_path / "platforms", "p", reports=tmp_path / "reports")


def test_a_failed_second_replace_rolls_back_to_the_old_set(tech, tmp_path, monkeypatch):
    new = tmp_path / "new"
    _write_set(new, _params(amplitude=0.6), {"single_qubits": {"0": {"t1": [25e-6, 1e-6]}}})
    before = calibration_set_digest(tech.platform_dir)
    real_replace = os.replace

    def flaky_replace(src, dst):
        if Path(dst).name == "calibration.json" and ".bak" not in str(src):
            raise PermissionError("calibration.json is open in another process")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    with pytest.raises(PermissionError):
        tech._install(new)
    monkeypatch.setattr(os, "replace", real_replace)
    assert calibration_set_digest(tech.platform_dir) == before               # never a mixed set
    assert sorted(os.listdir(tech.platform_dir)) == ["calibration.json", "parameters.json"]   # no debris


def test_a_whole_set_is_installed_and_no_staging_files_are_left(tech, tmp_path):
    new = tmp_path / "new"
    _write_set(new, _params(amplitude=0.6), {"single_qubits": {}})
    assert sorted(tech._install(new)) == ["calibration.json", "parameters.json"]
    assert json.loads((tech.platform_dir / "parameters.json").read_text(encoding="utf-8")) == _params(amplitude=0.6)
    assert sorted(os.listdir(tech.platform_dir)) == ["calibration.json", "parameters.json"]


@pytest.mark.parametrize("bad, why", [
    (_params(amplitude=1.4), "amplitude"),             # beyond full scale: Qibolab would clip it
    (_params(amplitude=float("nan")), "NaN"),
    (_params(duration=0), "duration"),
    (_params(frequency=-3e9), "frequency"),
])
def test_a_physically_impossible_fit_is_refused(tech, tmp_path, bad, why):
    new = tmp_path / "new"
    new.mkdir()
    (new / "parameters.json").write_text(json.dumps(bad), encoding="utf-8")   # json writes NaN as NaN
    ok, message = tech._plausible(new)
    assert not ok
    assert why in message


def test_a_sound_fit_is_accepted(tech, tmp_path):
    new = tmp_path / "new"
    new.mkdir()
    (new / "parameters.json").write_text(json.dumps(_params(amplitude=-0.7)), encoding="utf-8")
    assert tech._plausible(new) == (True, "")


def _qibocal_writes(monkeypatch, params: dict, calibration: dict | None) -> None:
    """Stand in for a Qibocal run that succeeds and leaves this updated platform in its report."""
    import subprocess

    def run(cmd, **kw):
        new = Path(cmd[cmd.index("-o") + 1]) / "new_platform"
        new.mkdir(parents=True)
        (new / "parameters.json").write_text(json.dumps(params, indent=4), encoding="utf-8")   # re-serialised
        if calibration is not None:
            (new / "calibration.json").write_text(json.dumps(calibration), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(subprocess, "run", run)


@pytest.mark.parametrize("calibration", [
    {"single_qubits": {"0": {"t1": [20e-6, 1e-6]}}},                       # dumped back as it was
    None,                                                                   # not dumped at all
])
def test_a_run_that_changed_nothing_is_not_ok_and_installs_nothing(tech, monkeypatch, calibration):
    before = {n: (tech.platform_dir / n).read_bytes() for n in ("parameters.json", "calibration.json")}
    _qibocal_writes(monkeypatch, _params(), calibration)
    outcome = tech.calibrate(Path("quick.yml"))
    assert not outcome.ok and outcome.replaced == []
    assert "changed nothing" in outcome.log
    assert {n: (tech.platform_dir / n).read_bytes() for n in before} == before


def test_an_empty_calibration_skeleton_is_no_change_when_the_platform_had_none(tmp_path, monkeypatch):
    folder = tmp_path / "platforms" / "p"
    folder.mkdir(parents=True)
    (folder / "parameters.json").write_text(json.dumps(_params()), encoding="utf-8")
    tech = Technician(tmp_path / "platforms", "p", reports=tmp_path / "reports")
    _qibocal_writes(monkeypatch, _params(), {"single_qubits": {}, "two_qubits": {}, "readout_mitigation_matrix": None})
    assert not tech.calibrate(Path("quick.yml")).ok


def test_a_run_that_changed_a_value_is_installed(tech, monkeypatch):
    _qibocal_writes(monkeypatch, _params(amplitude=0.55), {"single_qubits": {"0": {"t1": [20e-6, 1e-6]}}})
    outcome = tech.calibrate(Path("quick.yml"))
    assert outcome.ok and sorted(outcome.replaced) == ["calibration.json", "parameters.json"]


@pytest.mark.parametrize("params, calibration, where", [
    (dict(_params(), native_gates={"single_qubit": {"0": {"RX": [["0/drive", {
        "kind": "pulse", "duration": None, "amplitude": None, "envelope": {"kind": "gaussian", "rel_sigma": 0.2},
        "relative_phase": 0.0}]]}}}), {"single_qubits": {"0": {"t1": [20e-6, 1e-6]}}}, "parameters.json"),
    (_params(amplitude=0.55), {"single_qubits": {"0": {"t1": [None, None]}}}, "calibration.json"),
])
def test_a_number_that_became_null_is_a_failed_fit(tech, tmp_path, params, calibration, where):
    """Qibolab writes a failed fit's NaN as JSON null (quark-QCSS #15)."""
    new = tmp_path / "new"
    _write_set(new, params, calibration)
    ok, message = tech._plausible(new)
    assert not ok
    assert where in message and "null" in message


def test_a_non_finite_calibration_json_is_refused_too(tech, tmp_path):
    new = tmp_path / "new"
    _write_set(new, _params(amplitude=0.6), {"single_qubits": {"0": {"x": float("inf")}}})
    ok, message = tech._plausible(new)
    assert not ok
    assert "calibration.json" in message
