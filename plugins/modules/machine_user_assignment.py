#!/usr/bin/python
# -*- coding: utf-8 -*-
#
# nbeernink.cvad
# Copyright (C) 2026  Niek Beernink
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: machine_user_assignment
author: "Niek Beernink (@nbeernink)"
short_description: Manage user assignments for a specific machine
description:
  - This module assigns or removes user mappings for individual dedicated machines.
extends_documentation_fragment: nbeernink.cvad.common_cvad
options:
  machine_name:
    description:
      - The name (SAMName or DnsName) of the machine to configure.
    type: str
    required: true
  users:
    description:
      - A list of user identities to assign or remove. In the form of DOMAIN\samaccountname or User Principal Name (j.doe@example.org).
      - Required when V(state=present).
      - Optional when V(state=absent). If omitted or empty when V(state=absent), all assigned users will be unassigned from the machine.
    type: list
    elements: str
    required: false
  state:
    description:
      - V(present) will ensure the specified user(s) are assigned to the machine without removing existing users.
      - V(absent) will ensure the specified user(s) are unassigned from the machine, or all users if O(users) is omitted.
    choices: ['absent', 'present']
    type: str
    required: true
"""

EXAMPLES = r"""
- name: Assign a single user to a machine
  nbeernink.cvad.machine_user_assignment:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    users:
      - j.doe@example.org
    state: present

- name: Assign multiple users to a machine
  nbeernink.cvad.machine_user_assignment:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    users:
      - j.doe@example.org
      - m.smith@example.org
    state: present

- name: Unassign a specific user from a machine
  nbeernink.cvad.machine_user_assignment:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    users:
      - j.doe@example.org
    state: absent

- name: Unassign all users from a machine
  nbeernink.cvad.machine_user_assignment:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    state: absent
"""

RETURN = r"""
msg:
  description: Status message showing the action taken.
  returned: success
  type: str

diff:
  description: Before and after assigned user lists for the machine.
  returned: when changed and diff mode is enabled
  type: dict
  sample:
    before:
      assigned_users:
        - j.doe@example.org
    after:
      assigned_users:
        - j.doe@example.org
        - m.smith@example.org
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.nbeernink.cvad.plugins.module_utils.client import CVADClient
from ansible_collections.nbeernink.cvad.plugins.module_utils.base_argument_spec import (
    base_argument_spec,
)


def run_module():
    module_args = base_argument_spec()

    module_args.update(
        machine_name=dict(type="str", required=True),
        users=dict(type="list", elements="str", required=False, default=None),
        state=dict(type="str", required=True, choices=["absent", "present"]),
    )

    module = AnsibleModule(
        argument_spec=module_args,
        supports_check_mode=True,
        required_if=[("state", "present", ["users"])],
    )

    try:
        cvad_client = CVADClient(**module.params)

        machine_name = module.params["machine_name"]
        state = module.params["state"]
        target_users = [
            u.strip()
            for u in (module.params["users"] or [])
            if isinstance(u, str) and u.strip()
        ]

        if state == "present" and not target_users:
            module.fail_json(
                msg="Parameter 'users' must contain at least one non-empty user identity when state=present"
            )

        machine_id = cvad_client.find_machine_id(machine_name)
        machine_details = cvad_client.get(f"Machines/{machine_id}")
        assigned_users = machine_details.get("AssignedUsers")
        current_sids = [u["Sid"] for u in assigned_users if u.get("Sid")]
        sid_to_label = {
            u["Sid"]: cvad_client.format_user_label(u, u.get("SamName") or u["Sid"])
            for u in assigned_users
            if u.get("Sid")
        }
        desired_sids = list(current_sids)

        if state == "present":
            resolved_users = [(tu, cvad_client.find_user(tu)) for tu in target_users]
            seen_sids = set(current_sids)
            added_labels = []

            for tu, user in resolved_users:
                sid = user["Sid"]
                label = cvad_client.format_user_label(user, tu)
                sid_to_label[sid] = label
                if sid not in seen_sids:
                    seen_sids.add(sid)
                    desired_sids.append(sid)
                    added_labels.append(label)

            if added_labels:
                action = "Would assign" if module.check_mode else "Assigned"
                msg = f"{action} user(s) ({', '.join(added_labels)}) to machine '{machine_name}'"
            else:
                already_assigned = [
                    cvad_client.format_user_label(u, tu) for tu, u in resolved_users
                ]
                msg = f"All specified user(s) ({', '.join(already_assigned)}) are already assigned to machine '{machine_name}'"

        elif state == "absent":
            action = "Would remove" if module.check_mode else "Removed"

            if not target_users:
                desired_sids = []
                msg = (
                    f"{action} all user assignments from machine '{machine_name}'"
                    if assigned_users
                    else f"Machine '{machine_name}' has no assigned users"
                )
            else:
                removed_labels = []
                desired_sids = []

                for existing in assigned_users:
                    matched = next(
                        (
                            tu
                            for tu in target_users
                            if cvad_client.matches_user(tu, existing)
                        ),
                        None,
                    )
                    if matched:
                        removed_labels.append(
                            cvad_client.format_user_label(existing, matched)
                        )
                    elif existing.get("Sid"):
                        desired_sids.append(existing["Sid"])

                if removed_labels:
                    msg = f"{action} assignment for user(s) ({', '.join(removed_labels)}) from machine '{machine_name}'"
                else:
                    msg = f"None of the specified user(s) ({', '.join(target_users)}) are assigned to machine '{machine_name}'"

        changed = desired_sids != current_sids
        if changed and not module.check_mode:
            cvad_client.patch(
                f"Machines/{machine_id}",
                data={"AssignedUsers": desired_sids},
            )

        result = dict(changed=changed, msg=msg)

        if module._diff and changed:
            result["diff"] = {
                "before": {
                    "assigned_users": sorted(sid_to_label[sid] for sid in current_sids)
                },
                "after": {
                    "assigned_users": sorted(sid_to_label[sid] for sid in desired_sids)
                },
            }

        module.exit_json(**result)

    except Exception as error:
        module.fail_json(msg=str(error))


if __name__ == "__main__":
    run_module()
