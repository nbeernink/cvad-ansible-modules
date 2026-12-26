from __future__ import absolute_import, division, print_function

__metaclass__ = type

import pytest
from ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines import (
    run_module,
)


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_catalog_machines_present.yaml")
def test_machine_catalog_machines_present(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert f"Added {cvad_test_machine1} to {cvad_test_machine_catalog}" in result.get(
        "msg", ""
    )


@pytest.mark.vcr
@pytest.mark.default_cassette("machine_catalog_machines_absent.yaml")
def test_machine_catalog_machines_absent(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
):
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "absent",
        }
    )
    result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    assert (
        f"Removed {cvad_test_machine1} from {cvad_test_machine_catalog}"
        in result.get("msg", "")
    )


def test_machine_catalog_machines_present_identity_not_found(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
    mocker,
):
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = (
        "00000000-0000-0000-0000-000000000020"
    )
    mock_client.get.return_value = []
    mock_client.find_machine_computer_name.side_effect = AssertionError(
        f"Machine '{cvad_test_machine1}' not found in Identity API"
    )
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert result.get("failed") is True
    assert f"Machine '{cvad_test_machine1}' not found in Identity API" in result.get(
        "msg", ""
    )
    mock_client.post.assert_called_once_with(
        "Machines/$search?fields=Id,DnsName,MachineCatalog",
        data={"BasicSearchString": cvad_test_machine1},
    )


def test_machine_catalog_machines_present_virtual_catalog(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
    mocker,
):
    catalog_id = "00000000-0000-0000-0000-000000000020"
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = catalog_id
    mock_client.get.side_effect = [
        [],
        {
            "Id": catalog_id,
            "MachineType": "Virtual",
            "HypervisorConnection": {"Id": "hyp-preferred"},
        },
    ]
    mock_client.find_machine_computer_name.return_value = "EXAMPLE\\TEST-VM1"
    mock_client.find_hypervisor_vm.return_value = ("vm-123", "hyp-1")
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    mock_client.find_hypervisor_vm.assert_called_once_with(
        cvad_test_machine1,
        preferred_hypervisor_id="hyp-preferred",
        hypervisor_path=None,
    )
    mock_client.post.assert_any_call(
        f"MachineCatalogs/{catalog_id}/Machines",
        data={
            "MachineName": "EXAMPLE\\TEST-VM1",
            "HostedMachineId": "vm-123",
            "HypervisorConnection": "hyp-1",
        },
    )


def test_machine_catalog_machines_present_physical_catalog(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
    mocker,
):
    catalog_id = "00000000-0000-0000-0000-000000000020"
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = catalog_id
    mock_client.get.side_effect = [
        [],
        {"Id": catalog_id, "MachineType": "Physical"},
    ]
    mock_client.find_machine_computer_name.return_value = "EXAMPLE\\TEST-VM1"
    mock_client.post.side_effect = [[], {"Status": "Complete"}]
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    mock_client.find_hypervisor_vm.assert_not_called()
    mock_client.post.assert_any_call(
        f"MachineCatalogs/{catalog_id}/Machines",
        data={"MachineName": "EXAMPLE\\TEST-VM1"},
    )


def test_machine_catalog_machines_present_virtual_not_found(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
    mocker,
):
    catalog_id = "00000000-0000-0000-0000-000000000020"
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = catalog_id
    mock_client.get.side_effect = [
        [],
        {"Id": catalog_id, "MachineType": "Virtual"},
    ]
    mock_client.post.return_value = []
    mock_client.find_machine_computer_name.return_value = "EXAMPLE\\TEST-VM1"
    mock_client.find_hypervisor_vm.side_effect = AssertionError(
        f"Virtual machine '{cvad_test_machine1}' not found on any configured hypervisor"
    )
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert result.get("failed") is True
    assert "not found on any configured hypervisor" in result.get("msg", "")
    mock_client.post.assert_called_once_with(
        "Machines/$search?fields=Id,DnsName,MachineCatalog",
        data={"BasicSearchString": cvad_test_machine1},
    )


def test_machine_catalog_machines_present_already_in_other_catalog(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
    mocker,
):
    catalog_id = "00000000-0000-0000-0000-000000000020"
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = catalog_id
    mock_client.get.return_value = []
    mock_client.post.return_value = [
        {
            "Id": "m-1",
            "DnsName": cvad_test_machine1,
            "MachineCatalog": {"Id": "other-cat-id", "Name": "other-catalog"},
        }
    ]
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert result.get("failed") is True
    assert "already allocated to machine catalog 'other-catalog'" in result.get(
        "msg", ""
    )
    mock_client.find_machine_computer_name.assert_not_called()
    mock_client.find_hypervisor_vm.assert_not_called()


def test_machine_catalog_machines_present_post_job_failed(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    run_ansible_module,
    mocker,
):
    catalog_id = "00000000-0000-0000-0000-000000000020"
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = catalog_id
    mock_client.get.side_effect = [
        [],
        {"Id": catalog_id, "MachineType": "Virtual"},
    ]
    mock_client.find_machine_computer_name.return_value = "EXAMPLE\\TEST-VM1"
    mock_client.find_hypervisor_vm.return_value = ("vm-123", "hyp-1")
    mock_client.post.side_effect = [
        [],
        {
            "Status": "Failed",
            "ErrorString": "Machine is already allocated.",
            "ErrorCode": "MachineAlreadyAllocated",
        },
    ]
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
        }
    )
    result = run_ansible_module(run_module, args)

    assert result.get("failed") is True
    assert "Machine is already allocated. (MachineAlreadyAllocated)" in result.get(
        "msg", ""
    )


def test_machine_catalog_machines_present_virtual_with_hypervisor_path(
    cvad_connection_args,
    cvad_test_machine_catalog,
    cvad_test_machine1,
    cvad_test_datacenter,
    cvad_test_cluster,
    run_ansible_module,
    mocker,
):
    catalog_id = "00000000-0000-0000-0000-000000000020"
    mock_client = mocker.MagicMock()
    mock_client.find_machine_catalog_id.return_value = catalog_id
    mock_client.get.side_effect = [
        [],
        {"Id": catalog_id, "MachineType": "Virtual"},
    ]
    mock_client.find_machine_computer_name.return_value = "EXAMPLE\\TEST-VM1"
    mock_client.find_hypervisor_vm.return_value = ("vm-123", "hyp-1")
    mock_client.post.side_effect = [[], {"Status": "Complete"}]
    mocker.patch(
        "ansible_collections.nbeernink.cvad.plugins.modules.machine_catalog_machines.CVADClient",
        return_value=mock_client,
    )

    hypervisor_path = f"{cvad_test_datacenter}.datacenter/{cvad_test_cluster}.cluster"
    args = dict(cvad_connection_args)
    args.update(
        {
            "machine_catalog": cvad_test_machine_catalog,
            "machine_name": cvad_test_machine1,
            "state": "present",
            "hypervisor_path": hypervisor_path,
        }
    )
    result = run_ansible_module(run_module, args)

    assert not result.get("failed")
    assert result.get("changed")
    mock_client.find_hypervisor_vm.assert_called_once_with(
        cvad_test_machine1,
        preferred_hypervisor_id=None,
        hypervisor_path=hypervisor_path,
    )
