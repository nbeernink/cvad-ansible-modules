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
    assert not CVADClient.matches_user("bob", {"SamName": "DOMAIN\\alice"})
    assert not CVADClient.matches_user("   ", {"SamName": "DOMAIN\\alice"})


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
