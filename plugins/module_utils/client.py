"""
Provides a client to interact with the Citrix Virtual Apps and Desktops REST API
https://developer-docs.citrix.com/en-us/citrix-virtual-apps-desktops/citrix-cvad-rest-apis/overview
"""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from collections import deque
import json
from time import sleep
from urllib.error import HTTPError
from urllib.parse import quote
from ansible.module_utils.urls import Request


class CVADClient:
    """
    REST API client for the Citrix Virtual Apps and Desktops (CVAD) management API.
    Handles authentication (bearer token + site ID resolution), automatic pagination
    via ContinuationToken, and rate-limit retries (HTTP 429).
    Args:
        username: Username used to obtain a bearer token.
        password: Corresponding password.
        ddc_server: Hostname of the Desktop Delivery Controller.
        validate_certs: Whether to validate TLS certificates.
    """

    def __init__(
        self,
        username,
        password,
        ddc_server,
        validate_certs,
        **kwargs,  # pylint: disable=unused-argument
    ):
        """Initialize the CVADClient"""
        self.username = username
        self.password = password
        self.ddc_server = ddc_server
        self.validate_certs = validate_certs

        self.base_url = f"https://{self.ddc_server}/cvad/manage"
        self.request = Request(validate_certs=validate_certs)
        self.cvad_header = None

        self.login()

    def _get_bearer_token(self) -> str:
        """Return a bearer token using basic authentication"""

        response = self.request.post(
            url=self.base_url + "/Tokens",
            url_username=self.username,
            url_password=self.password,
            force_basic_auth=True,
        ).read()

        token_data = json.loads(response)

        return token_data["Token"]

    def _get_site_id(self, bearer_token) -> dict:
        """Get and validate the list of available sites"""

        req_sites = self.request.get(
            url=self.base_url + "/Me",
            headers={"Authorization": f"CWSAuth Bearer={bearer_token}"},
        ).read()

        sites = json.loads(req_sites)

        # FIXME: This can probably be done fancier
        #
        # Example output:
        # "Customers": [
        #     {
        #         "Id": "CitrixOnPremises",
        #         "Name": "None",
        #         "Sites": [
        #             {
        #                 "Id": "<site-id>",
        #                 "Name": "<site-name>"
        #             }
        #         ]
        #     }
        # ]
        #
        #
        # Exactly 1 customer
        if len(sites["Customers"]) == 1:
            # Only CitrixOnPremises is supported
            if sites["Customers"][0]["Id"] == "CitrixOnPremises":
                # Exactly 1 site
                if len(sites["Customers"][0]["Sites"]) == 1:
                    return sites["Customers"][0]["Sites"][0]["Id"]
                raise AssertionError("Exactly 1 site is supported")
            raise AssertionError("Only CitrixOnPremises is supported")
        raise AssertionError("Exactly 1 customer is supported")

    def login(self) -> None:
        """
        Log into the API and set up the required header
        The any requests going to the API basically require 4 things:
        * Authorization, CWSAuth with Bearer token
        * Citrix-CustomerId, only CitrixOnPremises is supported
        * Citrix-InstanceId, the site instance we're operating on
        """
        bearer_token = self._get_bearer_token()
        site_id = self._get_site_id(bearer_token)

        cvad_header = {
            "Authorization": f"CWSAuth Bearer={bearer_token}",
            "Citrix-CustomerId": "CitrixOnPremises",
            "Citrix-InstanceId": f"{site_id}",
            "Content-type": "application/json",
        }

        self.cvad_header = cvad_header

    # Maximum number of consecutive rate limit (HTTP 429) retries before giving up
    _MAX_RATE_LIMIT_RETRIES = 5
    # Fallback wait time in seconds in case retryDelay cannot be parsed
    _DEFAULT_RETRY_DELAY = 10

    @staticmethod
    def _parse_retry_delay(error_body, default_delay):
        """
        Parse the retry delay (in seconds) from a HTTP 429 response payload

        The Citrix CVAD REST API returns the number of seconds to wait in a
        'retryDelay' parameter inside the response body, for example:

            {
                "parameters": [
                    { "name": "retryDelay", "value": "4" }
                ]
            }

        Returns the retryDelay value as an integer, or default_delay when the
        value cannot be determined.
        """
        try:
            error_json = json.loads(error_body)
        except (json.JSONDecodeError, TypeError, ValueError):
            return default_delay

        for param in error_json.get("parameters", []):
            if param.get("name") == "retryDelay":
                try:
                    return int(param["value"])
                except (KeyError, ValueError, TypeError):
                    break

        return default_delay

    def _request(self, method, endpoint, data=None):
        """
        Performs a REST request and returns content if present
        Automatically retries on HTTP 429 (rate limit exceeded), waiting the
        number of seconds specified in the response body before giving it another try
        """

        payload = json.dumps(data) if data else None
        all_items = []
        rate_limit_retries = 0

        base_request_url = f"{self.base_url}/{endpoint}"

        # We'll loop over current_url when a ContinuationToken is in the response
        current_url = base_request_url

        while True:
            try:
                response = self.request.open(
                    method=method,
                    url=current_url,
                    data=payload,
                    headers=self.cvad_header,
                )

                # A successful response resets the rate-limit retry counter
                rate_limit_retries = 0

                if getattr(response, "status", None) == 204:
                    break

                body_content = response.read()

                if body_content:
                    json_resp = json.loads(body_content)

                    if "Items" in json_resp.keys():

                        items = json_resp.get("Items", [])
                        all_items.extend(items)

                        # Multiple pages are coming in when response has a ContinuationToken
                        if "ContinuationToken" in json_resp.keys():
                            continuation_token = json_resp.get("ContinuationToken")

                            # Handle query parameter seperator
                            # should be a '&' for multiple and '?' if only 1 param
                            separator = "&" if "?" in base_request_url else "?"

                            # Update current_url with the new continuation_token
                            current_url = (
                                f"{base_request_url}"
                                f"{separator}"
                                f"continuationToken={continuation_token}"
                            )

                        else:
                            # Paging through API complete, break out of the loop
                            break

                    else:
                        # Return json response if there are no Items
                        return json_resp

                else:
                    # No data received, also break from the loop
                    break

            except HTTPError as http_error:
                if http_error.code == 429:
                    rate_limit_retries += 1
                    if rate_limit_retries > self._MAX_RATE_LIMIT_RETRIES:
                        raise AssertionError(
                            f"Request failed ({method} {current_url}): rate limit exceeded "
                            f"and retry limit ({self._MAX_RATE_LIMIT_RETRIES}) reached."
                        ) from http_error

                    retry_delay = self._parse_retry_delay(
                        http_error.read(), self._DEFAULT_RETRY_DELAY
                    )
                    sleep(retry_delay)
                    continue

                raise AssertionError(
                    f"Request failed ({method} {current_url}): {http_error}"
                ) from http_error
            except AssertionError:
                raise
            except Exception as err:
                raise AssertionError(
                    f"Request failed ({method} {current_url}): {err}"
                ) from err

        return all_items

    # Search functions
    def _find_entity_field_by_name(self, endpoint: str, name: str, fields: str) -> str:
        """
        Generic method to search an endpoint and return its field

        Args:
            endpoint: The REST endpoint to search
            name: name of the item to search for
            fields: fields to return, if empty, returns all fields

        Returns:
            dict or str: The value of the requested field.
        """

        # FIXME: This works but needs some cleaning up/type checking

        results = self.post(
            f"{endpoint}/$search?fields={fields}", data={"BasicSearchString": name}
        )

        if not results:
            raise AssertionError(
                f"No item found for search '{name}' at endpoint '{endpoint}'"
            )

        first_item = results[0]

        value = first_item.get(fields, None)

        if value is None:
            raise KeyError(f"API response missing expected field '{fields}'")

        return value

    def find_delivery_group_id(self, group_name) -> str:
        """Search delivery group and return the id"""
        return self._find_entity_field_by_name(
            endpoint="DeliveryGroups", name=group_name, fields="Id"
        )

    def find_machine_catalog_id(self, catalog_name) -> str:
        """Search delivery group and return the id"""
        return self._find_entity_field_by_name(
            endpoint="MachineCatalogs", name=catalog_name, fields="Id"
        )

    def find_machine_id(self, machine_name) -> str:
        """Search machine and return its ID"""
        return self._find_entity_field_by_name(
            endpoint="Machines", name=machine_name, fields="Id"
        )

    def find_machine_catalog_id_for_machine(self, machine_name) -> str:
        """Search machine and return the machine catalog ID"""
        results = self._find_entity_field_by_name(
            endpoint="Machines", name=machine_name, fields="MachineCatalog"
        )

        # Handles the nested dictionary lookup
        catalog_id = results.get("Id", None)

        if catalog_id is None:
            raise KeyError("The 'MachineCatalog' object did not contain an 'Id' key.")

        return str(catalog_id)

    def find_machine_computer_name(self, machine_name: str) -> str:
        """
        Query the Identity API for a machine by FQDN and return its DOMAIN\\SamAccountName.

        Args:
            machine_name: FQDN of the machine to look up (e.g., my-machine.example.org).

        Returns:
            str: Machine account name in DOMAIN\\SamAccountName format.
        """
        target = machine_name.lower()
        prefix = target.split(".", 1)[0]
        identity_machines = self.get(
            f"Identity/Machines?startsWith={quote(prefix, safe='')}"
            "&recursive=true&propertiesToRetrieve=1383&limit=100"
        )

        matches = [
            item
            for item in identity_machines
            if item.get("DnsName") and item["DnsName"].lower() == target
        ]

        if not matches:
            raise AssertionError(f"Machine '{machine_name}' not found in Identity API")

        if len(matches) > 1:
            candidates = ", ".join(
                f"{m.get('Domain')}\\{m.get('SamAccountName')}" for m in matches
            )
            raise AssertionError(
                f"Multiple machines matched '{machine_name}' in Identity API: {candidates}"
            )

        matched_machine = matches[0]
        domain = matched_machine.get("Domain")
        sam_account_name = matched_machine.get("SamAccountName")
        if not domain or not sam_account_name:
            raise AssertionError(
                f"Identity API response for '{machine_name}' is missing Domain or SamAccountName"
            )

        return f"{domain}\\{sam_account_name}"

    _EXCLUDED_HYPERVISOR_RESOURCE_TYPES = frozenset(
        {"storage", "network", "template", "snapshot", "securitygroup"}
    )

    def _find_vm_in_hypervisor(
        self,
        hypervisor_id: str,
        target_hostname: str,
        hypervisor_path: str = None,
    ):
        """
        Search a single hypervisor for a VM matching target_hostname using
        iterative breadth-first traversal of allResources?children=1 with early exit.
        """
        start_path = hypervisor_path.strip() if hypervisor_path else None
        queue = deque([start_path])
        visited_paths = {start_path} if start_path else set()

        while queue:
            path = queue.popleft()
            if path is None:
                endpoint = f"hypervisors/{hypervisor_id}/allResources?children=1"
            else:
                endpoint = (
                    f"hypervisors/{hypervisor_id}/allResources"
                    f"?path={quote(path, safe='/')}&children=1"
                )

            resource = self.get(endpoint)
            children = resource["Children"] or []

            for child in children:
                resource_type = (child.get("ResourceType") or "").lower()
                if resource_type in self._EXCLUDED_HYPERVISOR_RESOURCE_TYPES:
                    continue

                if child.get("IsMachine") and child["Name"]:
                    child_hostname = child["Name"].lower().split(".", 1)[0]
                    if child_hostname == target_hostname:
                        hosted_machine_id = child.get("Id") or child.get("VMId")
                        if hosted_machine_id:
                            return hosted_machine_id

                if child.get("IsContainer"):
                    rel_path = child.get("RelativePath")
                    if rel_path and rel_path not in visited_paths:
                        visited_paths.add(rel_path)
                        queue.append(rel_path)

        return None

    def find_hypervisor_vm(
        self,
        machine_name: str,
        preferred_hypervisor_id: str = None,
        hypervisor_path: str = None,
    ) -> tuple:
        """
        Search configured hypervisors for a VM matching machine_name (FQDN or short hostname).

        Args:
            machine_name: FQDN (or hostname) of the virtual machine to locate.
            preferred_hypervisor_id: Optional hypervisor ID to search first.
            hypervisor_path: Optional hypervisor resource path (RelativePath) to search from.

        Returns:
            tuple: (hosted_machine_id, hypervisor_id) of the first matching VM.
        """
        target_hostname = machine_name.strip().lower().split(".", 1)[0]

        hypervisors = [
            h
            for h in self.get("hypervisors")
            if h.get("Id") and not h.get("InMaintenanceMode")
        ]

        if preferred_hypervisor_id:
            hypervisors.sort(key=lambda h: h.get("Id") != preferred_hypervisor_id)

        errors = []
        for hypervisor in hypervisors:
            hypervisor_id = hypervisor["Id"]
            try:
                hosted_machine_id = self._find_vm_in_hypervisor(
                    hypervisor_id,
                    target_hostname,
                    hypervisor_path=hypervisor_path,
                )
            except AssertionError as err:
                errors.append(f"{hypervisor.get('Name') or hypervisor_id}: {err}")
                continue

            if hosted_machine_id:
                return hosted_machine_id, hypervisor_id

        path_detail = f" under path '{hypervisor_path}'" if hypervisor_path else ""
        error_detail = f" (errors: {'; '.join(errors)})" if errors else ""
        raise AssertionError(
            f"Virtual machine '{machine_name}' not found on any configured hypervisor"
            f"{path_detail}{error_detail}"
        )

    # Machine User Helper methods
    def find_user(self, user_name: str) -> dict:
        """Search the Identity API for a user and return the matched user object."""
        encoded_user = quote(user_name, safe="")
        results = self.get(
            f"Identity/Users?startsWith={encoded_user}&recursive=true&userType=User&propertiesToRetrieve=1070759&limit=100"
        )

        for item in results:
            if self.matches_user(user_name, item):
                return item

        raise AssertionError(f"User '{user_name}' could not be found")

    _USER_MATCH_FIELDS = (
        "SamName",
        "PrincipalName",
        "SamAccountName",
        "Sid",
        "UserIdentity",
        "DisplayName",
        "Name",
    )

    @classmethod
    def matches_user(cls, target_user: str, user_obj: dict) -> bool:
        """Return True if target_user matches any identity field on user_obj."""
        target = target_user.strip().lower()
        if not target:
            return False

        if any(
            (user_obj.get(field) or "").strip().lower() == target
            for field in cls._USER_MATCH_FIELDS
        ):
            return True

        # allow partial matches when no \\ or @ in target user name
        if "\\" not in target and "@" not in target:
            sam_name = (user_obj.get("SamName") or "").strip().lower()
            upn = (user_obj.get("PrincipalName") or "").strip().lower()
            return ("\\" in sam_name and sam_name.split("\\", 1)[1] == target) or (
                "@" in upn and upn.split("@", 1)[0] == target
            )

        return False

    @staticmethod
    def format_user_label(user_obj: dict, fallback: str) -> str:
        """Return PrincipalName if available, otherwise fall back to the input identifier."""
        return user_obj.get("PrincipalName") or fallback

    # CRUD operations
    def get(self, endpoint):
        """Perform a GET request"""
        return self._request("GET", endpoint)

    def post(self, endpoint, data=None):
        """Perform a POST request. data is optional for bodyless POST calls."""
        return self._request("POST", endpoint, data)

    def patch(self, endpoint, data):
        """Perform a PATCH request"""
        return self._request("PATCH", endpoint, data)

    def put(self, endpoint, data):
        """Perform a PUT request"""
        return self._request("PUT", endpoint, data)

    def delete(self, endpoint):
        """Perform a DELETE request"""
        return self._request("DELETE", endpoint)
