from __future__ import absolute_import, division, print_function

__metaclass__ = type

from unittest.mock import patch
import pytest
from ansible_collections.nbeernink.cvad.plugins.module_utils.client import CVADClient
from ansible_collections.nbeernink.cvad.plugins.modules.machine_user_assignment import (
    run_module,
)


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_present.yaml")
def test_machine_user_assignment_present(
    cvad_connection_args,
    cvad_test_machine1,
    cvad_test_user1,
    cvad_test_user2,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "users": [cvad_test_user1, cvad_test_user2],
            "_ansible_diff": True,
            "state": "present",
        }
    )
    with patch.object(
        CVADClient, "patch", autospec=True, wraps=CVADClient.patch
    ) as mock_patch:
        result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert result["diff"] == {
        "before": {"assigned_users": ["user1@corp.example.org"]},
        "after": {
            "assigned_users": [
                "user1@corp.example.org",
                "user2@corp.example.org",
            ]
        },
    }
    assert (
        f"Assigned user(s) (user2@corp.example.org) to machine '{cvad_test_machine1}'"
        in result.get("msg", "")
    )
    mock_patch.assert_called_once()
    assert mock_patch.call_args.kwargs["data"] == {
        "AssignedUsers": [
            "S-1-5-21-0000000000-0000000000-00000000-0001",
            "S-1-5-21-0000000000-0000000000-00000000-0002",
        ]
    }


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_user_not_found.yaml")
def test_machine_user_assignment_user_not_found(
    cvad_connection_args,
    cvad_test_machine1,
    run_ansible_module,
):
    missing_user = "CORP\\nonexistent"
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "users": [missing_user],
            "state": "present",
        }
    )
    with patch.object(CVADClient, "patch", autospec=True) as mock_patch:
        result = run_ansible_module(run_module, args)

    assert result.get("failed")
    assert "diff" not in result
    assert missing_user in result.get("msg", "")
    assert "could not be found" in result.get("msg", "").lower()
    mock_patch.assert_not_called()


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_absent.yaml")
def test_machine_user_assignment_absent(
    cvad_connection_args, cvad_test_machine1, run_ansible_module
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "state": "absent",
        }
    )
    result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert "diff" not in result
    assert result.get("changed")
    assert (
        f"Removed all user assignments from machine '{cvad_test_machine1}'"
        in result.get("msg", "")
    )


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_present.yaml")
def test_machine_user_assignment_present_check_mode_diff(
    cvad_connection_args,
    cvad_test_machine1,
    cvad_test_user1,
    cvad_test_user2,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "users": [cvad_test_user1, cvad_test_user2],
            "_ansible_check_mode": True,
            "_ansible_diff": True,
            "state": "present",
        }
    )
    with patch.object(CVADClient, "patch", autospec=True) as mock_patch:
        result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert result["diff"] == {
        "before": {"assigned_users": ["user1@corp.example.org"]},
        "after": {
            "assigned_users": [
                "user1@corp.example.org",
                "user2@corp.example.org",
            ]
        },
    }
    assert (
        f"Would assign user(s) (user2@corp.example.org) to machine '{cvad_test_machine1}'"
        in result.get("msg", "")
    )
    mock_patch.assert_not_called()


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_absent_one.yaml")
def test_machine_user_assignment_absent_one_diff(
    cvad_connection_args,
    cvad_test_machine1,
    cvad_test_user2,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "users": [cvad_test_user2],
            "_ansible_diff": True,
            "state": "absent",
        }
    )
    with patch.object(
        CVADClient, "patch", autospec=True, wraps=CVADClient.patch
    ) as mock_patch:
        result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert result["diff"] == {
        "before": {
            "assigned_users": [
                "user1@corp.example.org",
                "user2@corp.example.org",
            ]
        },
        "after": {"assigned_users": ["user1@corp.example.org"]},
    }
    assert (
        f"Removed assignment for user(s) (user2@corp.example.org) from machine '{cvad_test_machine1}'"
        in result.get("msg", "")
    )
    mock_patch.assert_called_once()
    assert mock_patch.call_args.kwargs["data"] == {
        "AssignedUsers": ["S-1-5-21-0000000000-0000000000-00000000-0001"]
    }


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_absent_one.yaml")
def test_machine_user_assignment_absent_by_username(
    cvad_connection_args,
    cvad_test_machine1,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "users": ["user2"],
            "_ansible_diff": True,
            "state": "absent",
        }
    )
    with patch.object(
        CVADClient, "patch", autospec=True, wraps=CVADClient.patch
    ) as mock_patch:
        result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert result["diff"] == {
        "before": {
            "assigned_users": [
                "user1@corp.example.org",
                "user2@corp.example.org",
            ]
        },
        "after": {"assigned_users": ["user1@corp.example.org"]},
    }
    assert (
        f"Removed assignment for user(s) (user2@corp.example.org) from machine '{cvad_test_machine1}'"
        in result.get("msg", "")
    )
    mock_patch.assert_called_once()
    assert mock_patch.call_args.kwargs["data"] == {
        "AssignedUsers": ["S-1-5-21-0000000000-0000000000-00000000-0001"]
    }


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_user_assignment_absent_all.yaml")
def test_machine_user_assignment_absent_all_diff(
    cvad_connection_args,
    cvad_test_machine1,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_name": cvad_test_machine1,
            "_ansible_diff": True,
            "state": "absent",
        }
    )
    with patch.object(
        CVADClient, "patch", autospec=True, wraps=CVADClient.patch
    ) as mock_patch:
        result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert result["diff"] == {
        "before": {
            "assigned_users": [
                "user1@corp.example.org",
                "user2@corp.example.org",
            ]
        },
        "after": {"assigned_users": []},
    }
    assert (
        f"Removed all user assignments from machine '{cvad_test_machine1}'"
        in result.get("msg", "")
    )
    mock_patch.assert_called_once()
    assert mock_patch.call_args.kwargs["data"] == {"AssignedUsers": []}
