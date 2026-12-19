from __future__ import absolute_import, division, print_function

__metaclass__ = type

import pytest
from ansible_collections.nbeernink.cvad.plugins.module_utils.client import CVADClient


@pytest.mark.vcr
@pytest.mark.default_cassette("client_login.yaml")
def test_cvad_client_login(cvad_connection_args):
    client = CVADClient(**cvad_connection_args)

    assert client.cvad_header is not None
    assert "Authorization" in client.cvad_header
    assert client.cvad_header["Citrix-CustomerId"] == "CitrixOnPremises"
    assert (
        client.cvad_header["Citrix-InstanceId"]
        == "00000000-0000-0000-0000-000000000001"
    )


@pytest.mark.vcr
@pytest.mark.default_cassette("client_pagination.yaml")
def test_cvad_client_pagination(cvad_connection_args):
    client = CVADClient(**cvad_connection_args)

    items = client.get("Machines?limit=2")
    assert len(items) == 3
    assert items[0]["Id"] == "00000000-0000-0000-0000-000000000001"
    assert items[1]["Id"] == "00000000-0000-0000-0000-000000000002"
    assert items[2]["Id"] == "00000000-0000-0000-0000-000000000003"


@pytest.mark.vcr
@pytest.mark.default_cassette("client_rate_limit.yaml")
def test_cvad_client_rate_limit(cvad_connection_args):
    client = CVADClient(**cvad_connection_args)

    items = client.get("Machines")
    assert len(items) == 1
    assert items[0]["Id"] == "00000000-0000-0000-0000-000000000001"


def test_matches_user():
    assert CVADClient.matches_user("DOMAIN\\alice", {"SamName": "DOMAIN\\alice"})
    assert CVADClient.matches_user(
        "alice@corp.com", {"PrincipalName": "ALICE@CORP.COM"}
    )
    assert CVADClient.matches_user("DOMAIN\\alice", {"UserIdentity": "DOMAIN\\alice"})
    assert CVADClient.matches_user("alice", {"SamName": "DOMAIN\\alice"})
    assert CVADClient.matches_user("alice", {"PrincipalName": "ALICE@CORP.COM"})
    assert not CVADClient.matches_user("OTHER\\alice", {"SamName": "DOMAIN\\alice"})
    assert not CVADClient.matches_user(
        "alice@other.com", {"PrincipalName": "ALICE@CORP.COM"}
    )
    assert not CVADClient.matches_user("alice", {"SamName": "DOMAIN\\alice2"})
    assert not CVADClient.matches_user("bob", {"SamName": "DOMAIN\\alice"})
    assert not CVADClient.matches_user("   ", {"SamName": "DOMAIN\\alice"})


def test_find_machine_computer_name(mocker):
    client = object.__new__(CVADClient)
    client.get = mocker.MagicMock(
        return_value=[
            {
                "Domain": "EXAMPLE",
                "SamAccountName": "TEST-VM1",
                "DnsName": "test-vm1.example.org",
            }
        ]
    )

    assert (
        client.find_machine_computer_name("test-vm1.example.org") == "EXAMPLE\\TEST-VM1"
    )
    client.get.assert_called_once_with(
        "Identity/Machines?startsWith=test-vm1&recursive=true&propertiesToRetrieve=1383&limit=100"
    )


def test_find_machine_computer_name_prefix_collision(mocker):
    client = object.__new__(CVADClient)
    client.get = mocker.MagicMock(
        return_value=[
            {
                "Domain": "EXAMPLE",
                "SamAccountName": "TEST-VM100",
                "DnsName": "test-vm100.example.org",
            },
            {
                "Domain": "EXAMPLE",
                "SamAccountName": "TEST-VM10",
                "DnsName": "test-vm10.example.org",
            },
            {
                "Domain": "EXAMPLE",
                "SamAccountName": "TEST-VM101",
                "DnsName": "test-vm101.example.org",
            },
        ]
    )

    assert (
        client.find_machine_computer_name("test-vm10.example.org")
        == "EXAMPLE\\TEST-VM10"
    )
    client.get.assert_called_once_with(
        "Identity/Machines?startsWith=test-vm10&recursive=true&propertiesToRetrieve=1383&limit=100"
    )


def test_find_machine_computer_name_prefix_only_no_exact_match(mocker):
    client = object.__new__(CVADClient)
    client.get = mocker.MagicMock(
        return_value=[
            {
                "Domain": "EXAMPLE",
                "SamAccountName": "TEST-VM100",
                "DnsName": "test-vm100.example.org",
            }
        ]
    )

    with pytest.raises(AssertionError, match="not found in Identity API"):
        client.find_machine_computer_name("test-vm10.example.org")


def test_find_machine_computer_name_multiple_exact_matches(mocker):
    client = object.__new__(CVADClient)
    client.get = mocker.MagicMock(
        return_value=[
            {
                "Domain": "DOMAINA",
                "SamAccountName": "TEST-VM10",
                "DnsName": "test-vm10.example.org",
            },
            {
                "Domain": "DOMAINB",
                "SamAccountName": "TEST-VM10",
                "DnsName": "test-vm10.example.org",
            },
        ]
    )

    with pytest.raises(AssertionError, match="Multiple machines matched"):
        client.find_machine_computer_name("test-vm10.example.org")


def test_find_machine_computer_name_not_found(mocker):
    client = object.__new__(CVADClient)
    client.get = mocker.MagicMock(return_value=[])

    with pytest.raises(AssertionError, match="not found in Identity API"):
        client.find_machine_computer_name("missing.example.org")


def test_find_machine_computer_name_missing_fields(mocker):
    client = object.__new__(CVADClient)
    client.get = mocker.MagicMock(
        return_value=[
            {
                "Domain": "EXAMPLE",
                "SamAccountName": None,
                "DnsName": "test-vm1.example.org",
            }
        ]
    )

    with pytest.raises(AssertionError, match="missing Domain or SamAccountName"):
        client.find_machine_computer_name("test-vm1.example.org")


def test_find_hypervisor_vm_nested_bfs_early_exit(mocker):
    client = object.__new__(CVADClient)

    def mock_get(endpoint):
        if endpoint == "hypervisors":
            return [
                {"Id": "hyp-1", "Name": "Hypervisor1", "InMaintenanceMode": False},
                {"Id": "hyp-2", "Name": "Hypervisor2", "InMaintenanceMode": False},
            ]
        if endpoint == "hypervisors/hyp-1/allResources?children=1":
            return {
                "Children": [
                    {
                        "Id": "folder-1",
                        "Name": "VMs",
                        "IsContainer": True,
                        "IsSymLink": False,
                        "IsMachine": False,
                        "RelativePath": "Datacenter/vm/VMs",
                    },
                    {
                        "Id": "folder-2",
                        "Name": "OtherVMs",
                        "IsContainer": True,
                        "IsSymLink": False,
                        "IsMachine": False,
                        "RelativePath": "Datacenter/vm/OtherVMs",
                    },
                    {
                        "Id": "symlink-1",
                        "Name": "DuplicatePathFolder",
                        "IsContainer": True,
                        "IsSymLink": True,
                        "IsMachine": False,
                        "RelativePath": "Datacenter/vm/VMs",
                    },
                ]
            }
        if (
            endpoint
            == "hypervisors/hyp-1/allResources?path=Datacenter/vm/VMs&children=1"
        ):
            return {
                "Children": [
                    {
                        "Id": "vm-100",
                        "Name": "TEST-VM10",
                        "IsContainer": False,
                        "IsMachine": True,
                    },
                    {
                        "Id": "vm-001",
                        "Name": "TEST-VM1",
                        "IsContainer": False,
                        "IsMachine": True,
                    },
                ]
            }
        raise AssertionError(f"Unexpected endpoint called: {endpoint}")

    client.get = mocker.MagicMock(side_effect=mock_get)

    hosted_id, hyp_id = client.find_hypervisor_vm("test-vm1.example.org")
    assert hosted_id == "vm-001"
    assert hyp_id == "hyp-1"
    assert client.get.call_count == 3


def test_find_hypervisor_vm_fqdn_match_and_preferred_order(mocker):
    client = object.__new__(CVADClient)
    calls = []

    def mock_get(endpoint):
        calls.append(endpoint)
        if endpoint == "hypervisors":
            return [
                {"Id": "hyp-maint", "Name": "Maint", "InMaintenanceMode": True},
                {"Id": "hyp-1", "Name": "Hypervisor1", "InMaintenanceMode": False},
                {"Id": "hyp-2", "Name": "Hypervisor2", "InMaintenanceMode": False},
            ]
        if endpoint == "hypervisors/hyp-2/allResources?children=1":
            return {"Children": []}
        if endpoint == "hypervisors/hyp-1/allResources?children=1":
            return {
                "Children": [
                    {
                        "VMId": "vm-fqdn-99",
                        "Name": "test-vm1.example.org",
                        "IsMachine": True,
                        "ResourceType": "Vm",
                    }
                ]
            }
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    client.get = mocker.MagicMock(side_effect=mock_get)

    hosted_id, hyp_id = client.find_hypervisor_vm(
        "test-vm1.example.org", preferred_hypervisor_id="hyp-2"
    )
    assert hosted_id == "vm-fqdn-99"
    assert hyp_id == "hyp-1"
    assert calls == [
        "hypervisors",
        "hypervisors/hyp-2/allResources?children=1",
        "hypervisors/hyp-1/allResources?children=1",
    ]


def test_find_hypervisor_vm_not_found(mocker):
    client = object.__new__(CVADClient)

    def mock_get(endpoint):
        if endpoint == "hypervisors":
            return [{"Id": "hyp-1", "Name": "Hypervisor1", "InMaintenanceMode": False}]
        if endpoint == "hypervisors/hyp-1/allResources?children=1":
            return {
                "Children": [
                    {
                        "Id": "vm-10",
                        "Name": "test-vm10",
                        "IsMachine": True,
                    }
                ]
            }
        return {}

    client.get = mocker.MagicMock(side_effect=mock_get)

    with pytest.raises(AssertionError, match="not found on any configured hypervisor"):
        client.find_hypervisor_vm("test-vm1.example.org")


def test_find_hypervisor_vm_with_hypervisor_path(
    mocker, cvad_test_datacenter, cvad_test_cluster
):
    client = object.__new__(CVADClient)
    calls = []
    target_path = f"{cvad_test_datacenter}.datacenter/{cvad_test_cluster}.cluster"

    def mock_get(endpoint):
        calls.append(endpoint)
        if endpoint == "hypervisors":
            return [{"Id": "hyp-1", "Name": "Hypervisor1", "InMaintenanceMode": False}]
        if endpoint == f"hypervisors/hyp-1/allResources?path={target_path}&children=1":
            return {
                "Children": [
                    {
                        "Id": "vm-42",
                        "Name": "test-vm1",
                        "IsMachine": True,
                    }
                ]
            }
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    client.get = mocker.MagicMock(side_effect=mock_get)

    hosted_id, hyp_id = client.find_hypervisor_vm(
        "test-vm1.example.org", hypervisor_path=target_path
    )
    assert hosted_id == "vm-42"
    assert hyp_id == "hyp-1"
    assert calls == [
        "hypervisors",
        f"hypervisors/hyp-1/allResources?path={target_path}&children=1",
    ]


def test_find_hypervisor_vm_with_missing_hypervisor_path_errors_early(
    mocker, cvad_test_datacenter
):
    client = object.__new__(CVADClient)
    calls = []
    missing_path = f"{cvad_test_datacenter}.datacenter/missing.cluster"

    def mock_get(endpoint):
        calls.append(endpoint)
        if endpoint == "hypervisors":
            return [{"Id": "hyp-1", "Name": "Hypervisor1", "InMaintenanceMode": False}]
        raise AssertionError("HTTP 404 Not Found")

    client.get = mocker.MagicMock(side_effect=mock_get)

    with pytest.raises(AssertionError, match=f"under path '{missing_path}'"):
        client.find_hypervisor_vm("test-vm1.example.org", hypervisor_path=missing_path)
    assert calls == [
        "hypervisors",
        f"hypervisors/hyp-1/allResources?path={missing_path}&children=1",
    ]


def test_find_hypervisor_vm_skips_excluded_types(
    mocker, cvad_test_datacenter, cvad_test_cluster
):
    client = object.__new__(CVADClient)
    calls = []
    dc_path = f"{cvad_test_datacenter}.datacenter"
    cluster_path = f"{dc_path}/{cvad_test_cluster}.cluster"

    def mock_get(endpoint):
        calls.append(endpoint)
        if endpoint == "hypervisors":
            return [{"Id": "hyp-1", "Name": "Hypervisor1", "InMaintenanceMode": False}]
        if endpoint == "hypervisors/hyp-1/allResources?children=1":
            return {
                "Children": [
                    {
                        "Name": "Root VM and Template Folder",
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Folder",
                        "RelativePath": "Root.folder",
                    },
                    {
                        "Name": "Datastore1",
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Storage",
                        "RelativePath": "Datastore1.storage",
                    },
                    {
                        "Name": "VM Network",
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Network",
                        "RelativePath": "Network1.network",
                    },
                    {
                        "Name": "ExampleTemplate",
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Template",
                        "RelativePath": "Template1.template",
                    },
                    {
                        "Name": "Snap1",
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Snapshot",
                        "RelativePath": "Snap1.snapshot",
                    },
                    {
                        "Name": "SG1",
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "SecurityGroup",
                        "RelativePath": "SG1.securitygroup",
                    },
                    {
                        "Name": cvad_test_datacenter,
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Datacenter",
                        "RelativePath": dc_path,
                    },
                ]
            }
        if endpoint == "hypervisors/hyp-1/allResources?path=Root.folder&children=1":
            return {"Children": []}
        if endpoint == f"hypervisors/hyp-1/allResources?path={dc_path}&children=1":
            return {
                "Children": [
                    {
                        "Name": cvad_test_cluster,
                        "IsContainer": True,
                        "IsMachine": False,
                        "ResourceType": "Cluster",
                        "RelativePath": cluster_path,
                    }
                ]
            }
        if endpoint == f"hypervisors/hyp-1/allResources?path={cluster_path}&children=1":
            return {
                "Children": [
                    {
                        "Id": "vm-77",
                        "Name": "test-vm1",
                        "IsMachine": True,
                    }
                ]
            }
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    client.get = mocker.MagicMock(side_effect=mock_get)

    hosted_id, hyp_id = client.find_hypervisor_vm("test-vm1.example.org")
    assert hosted_id == "vm-77"
    assert hyp_id == "hyp-1"
    assert calls == [
        "hypervisors",
        "hypervisors/hyp-1/allResources?children=1",
        "hypervisors/hyp-1/allResources?path=Root.folder&children=1",
        f"hypervisors/hyp-1/allResources?path={dc_path}&children=1",
        f"hypervisors/hyp-1/allResources?path={cluster_path}&children=1",
    ]


def test_find_user(monkeypatch):
    client = CVADClient.__new__(CVADClient)

    def _fake_get_prefix_only(_endpoint):
        return [{"SamName": "CORP\\alice2", "Sid": "S-1-5-21-0-0-0-2"}]

    monkeypatch.setattr(client, "get", _fake_get_prefix_only)
    with pytest.raises(AssertionError, match=r"CORP\\alice"):
        client.find_user("CORP\\alice")

    alice = {
        "SamName": "CORP\\alice",
        "PrincipalName": "alice@corp.example.org",
        "Sid": "S-1-5-21-0-0-0-1",
    }

    def _fake_get_match(_endpoint):
        return [
            {"SamName": "CORP\\alice2", "Sid": "S-1-5-21-0-0-0-2"},
            alice,
        ]

    monkeypatch.setattr(client, "get", _fake_get_match)
    assert client.find_user("CORP\\alice") == alice
