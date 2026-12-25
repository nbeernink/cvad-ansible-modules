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
    assert CVADClient.matches_user("alice", "ALICE")
    assert not CVADClient.matches_user("bob", {"SamName": "DOMAIN\\alice"})


def test_get_user_identity_string():
    assert (
        CVADClient.get_user_identity_string({"SamName": "DOMAIN\\alice"})
        == "DOMAIN\\alice"
    )
    assert (
        CVADClient.get_user_identity_string({"DisplayName": "Alice Smith"})
        == "Alice Smith"
    )
    assert CVADClient.get_user_identity_string("plain_username") == "plain_username"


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
