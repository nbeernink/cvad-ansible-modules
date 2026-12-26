#!/usr/bin/python
# -*- coding: utf-8 -*-
#
# nbeernink.cvad
# Copyright (C) 2026  Niek Beernink
#
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: machine_catalog_machines
author: "Niek Beernink (@nbeernink)"
short_description: Add or remove machine(s) in a machine catalog
description:
  - This module adds or removes a machine from a machine catalog
extends_documentation_fragment: nbeernink.cvad.common_cvad
options:
  machine_catalog:
    description:
      - The name of the machine catalog to add the machine to
    type: str
    required: true
  machine_name:
    description:
      - The FQDN of the machine to add or remove (e.g., my-machine.example.org)
    type: str
    required: true
  state:
    description:
      - V(present) will add a machine to the given machine catalog
      - V(absent) will remove a machine from the given machine catalog
    choices: ['absent','present']
    type: str
    required: true
  hypervisor_path:
    description:
      - Optional hypervisor relative resource path where the virtual machine search should start on all configured HyperVisors
      - For example C(DC1.datacenter/machinecluster1.cluster)
      - This is only used when adding a machine to a catalog which has C(MachineType) set to C(Virtual)
    type: str
    required: false
"""

EXAMPLES = r"""
- name: Add machine to machine catalog
  nbeernink.cvad.machine_catalog_machines:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    machine_catalog: my_awesome_catalog
    state: present

- name: Remove machine from machine catalog
  nbeernink.cvad.machine_catalog_machines:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    machine_catalog: my_awesome_catalog
    state: absent
"""

RETURN = r"""
msg:
  description: Status message showing if the machine was added or removed from the machine catalog
  returned: success
  type: str
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.nbeernink.cvad.plugins.module_utils.client import CVADClient
from ansible_collections.nbeernink.cvad.plugins.module_utils.base_argument_spec import (
    base_argument_spec,
)


def run_module():
    module_args = base_argument_spec()

    module_args.update(
        hypervisor_path=dict(type="str", required=False),
        machine_catalog=dict(type="str", required=True),
        machine_name=dict(type="str", required=True),
        state=dict(type="str", required=True, choices=["absent", "present"]),
    )

    module = AnsibleModule(argument_spec=module_args, supports_check_mode=True)

    try:
        cvad_client = CVADClient(**module.params)

        # variable re-assignment
        catalog_name = module.params["machine_catalog"]
        machine_name = module.params["machine_name"]
        state = module.params["state"]

        # Getting Catalog ID
        catalog_id = cvad_client.find_machine_catalog_id(catalog_name)

        # Get list of machines in machine catalog
        machines = cvad_client.get(f"MachineCatalogs/{catalog_id}/Machines")

        # Check if machine is already in catalog
        machine_in_catalog = False
        machine_id = None

        target_name = machine_name.lower()
        for machine in machines:
            if machine.get("DnsName") and machine["DnsName"].lower() == target_name:
                machine_in_catalog = True
                machine_id = machine.get("Id")
                break

        if state == "absent" and machine_in_catalog:
            if not module.check_mode:
                cvad_client.delete(
                    f"MachineCatalogs/{catalog_id}/Machines/{machine_id}"
                )
                msg = f"Removed {machine_name} from {catalog_name}"
                changed = True
            else:
                msg = f"Would remove {machine_name} from {catalog_name}"
                changed = True

        elif state == "present" and not machine_in_catalog:
            existing_machines = cvad_client.post(
                "Machines/$search?fields=Id,DnsName,MachineCatalog",
                data={"BasicSearchString": machine_name},
            )

            for existing in existing_machines:
                if (existing.get("DnsName") or "").lower() == target_name and (
                    catalog := existing.get("MachineCatalog")
                ):
                    module.fail_json(
                        msg=f"Machine '{machine_name}' is already allocated to machine catalog '{catalog['Name']}'"
                    )

            computer_name = cvad_client.find_machine_computer_name(machine_name)
            catalog = cvad_client.get(f"MachineCatalogs/{catalog_id}")
            payload = {"MachineName": computer_name}

            if catalog.get("MachineType") == "Virtual":
                preferred_hypervisor_id = catalog.get("HypervisorConnection", {}).get(
                    "Id"
                )
                hosted_machine_id, hypervisor_id = cvad_client.find_hypervisor_vm(
                    machine_name,
                    preferred_hypervisor_id=preferred_hypervisor_id,
                    hypervisor_path=module.params["hypervisor_path"],
                )
                payload["HostedMachineId"] = hosted_machine_id
                payload["HypervisorConnection"] = hypervisor_id

            if not module.check_mode:
                response = cvad_client.post(
                    f"MachineCatalogs/{catalog_id}/Machines",
                    data=payload,
                )
                if isinstance(response, dict) and response.get("Status") == "Failed":
                    error_msg = response.get("ErrorString") or "Unknown error"
                    error_code = response.get("ErrorCode")
                    detail = f"{error_msg} ({error_code})" if error_code else error_msg
                    module.fail_json(
                        msg=f"Failed to add {machine_name} to {catalog_name}: {detail}"
                    )
                msg = f"Added {machine_name} to {catalog_name}"
                changed = True
            else:
                msg = f"Would add {machine_name} to {catalog_name}"
                changed = True

        else:
            msg = f"Machine '{machine_name}' is already {state} in machine-catalog '{catalog_name}'"
            changed = False

        module.exit_json(changed=changed, msg=msg)

    except AssertionError as error:
        module.fail_json(msg=str(error))


if __name__ == "__main__":
    run_module()
