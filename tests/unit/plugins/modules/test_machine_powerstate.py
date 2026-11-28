from __future__ import absolute_import, division, print_function

__metaclass__ = type

import pytest

from ansible_collections.nbeernink.cvad.plugins.modules import machine_powerstate
from ansible_collections.nbeernink.cvad.plugins.modules.machine_powerstate import (
    run_module,
)


@pytest.fixture
def base_args(cvad_connection_args, cvad_test_machine1):
    return {**cvad_connection_args, "machine_name": cvad_test_machine1}


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_started.yaml")
def test_start_machine_success(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "started"})
    assert not result.get("failed")
    assert result.get("changed") is True
    assert result.get("power_state") == "On"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_shutdown.yaml")
def test_shutdown_machine_waits_for_off(base_args, run_ansible_module, monkeypatch):
    sleeps = []
    monkeypatch.setattr(machine_powerstate.time, "sleep", sleeps.append)
    monkeypatch.setattr(
        machine_powerstate.time, "monotonic", lambda vals=iter([0.0, 5.0]): next(vals)
    )

    result = run_ansible_module(
        run_module, {**base_args, "state": "shutdown", "timeout": 60}
    )
    assert not result.get("failed")
    assert result.get("changed") is True
    assert result.get("power_state") == "Off"
    assert sleeps == [5]


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_shutdown_force.yaml")
def test_shutdown_machine_with_force(base_args, run_ansible_module):
    result = run_ansible_module(
        run_module, {**base_args, "state": "shutdown", "force": True}
    )
    assert not result.get("failed")
    assert result.get("changed") is True
    assert result.get("power_state") == "Off"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_suspended.yaml")
def test_suspend_machine_success(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "suspended"})
    assert not result.get("failed")
    assert result.get("changed") is True
    assert result.get("power_state") == "Suspended"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_resumed.yaml")
def test_resume_machine_success(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "resumed"})
    assert not result.get("failed")
    assert result.get("changed") is True
    assert result.get("power_state") == "On"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_rebooted.yaml")
def test_reboot_machine_success(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "rebooted"})
    assert not result.get("failed")
    assert result.get("changed") is True


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_rebooted_force.yaml")
def test_reboot_machine_with_force(base_args, run_ansible_module):
    result = run_ansible_module(
        run_module, {**base_args, "state": "rebooted", "force": True}
    )
    assert not result.get("failed")
    assert result.get("changed") is True


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_reset.yaml")
def test_reset_machine_success(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "reset"})
    assert not result.get("failed")
    assert result.get("changed") is True


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_idempotent_on.yaml")
def test_idempotent_started(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "started"})
    assert not result.get("failed")
    assert result.get("changed") is False
    assert result.get("power_state") == "On"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_idempotent_off.yaml")
def test_idempotent_shutdown(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "shutdown"})
    assert not result.get("failed")
    assert result.get("changed") is False
    assert result.get("power_state") == "Off"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_idempotent_suspended.yaml")
def test_idempotent_suspended(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "suspended"})
    assert not result.get("failed")
    assert result.get("changed") is False
    assert result.get("power_state") == "Suspended"


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_idempotent_on.yaml")
def test_check_mode_skips_post_and_polling(base_args, run_ansible_module):
    result = run_ansible_module(
        run_module, {**base_args, "state": "shutdown", "_ansible_check_mode": True}
    )
    assert not result.get("failed")
    assert result.get("changed") is True


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_unknown.yaml")
def test_unknown_powerstate_fails(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "started"})
    assert result.get("failed") is True
    assert "cannot be managed" in result.get("msg", "")


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_unsupported.yaml")
def test_unsupported_power_action_fails(base_args, run_ansible_module):
    result = run_ansible_module(run_module, {**base_args, "state": "suspended"})
    assert result.get("failed") is True
    assert "not supported" in result.get("msg", "")


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_powerstate_shutdown.yaml")
def test_shutdown_timeout_fails(base_args, run_ansible_module, monkeypatch):
    monkeypatch.setattr(machine_powerstate.time, "sleep", lambda _s: None)
    monkeypatch.setattr(
        machine_powerstate.time, "monotonic", lambda vals=iter([0.0, 11.0]): next(vals)
    )

    result = run_ansible_module(
        run_module, {**base_args, "state": "shutdown", "timeout": 10}
    )
    assert result.get("failed") is True
    assert "Timed out" in result.get("msg", "")
