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
module: machine_powerstate
author: "Niek Beernink (@nbeernink)"
short_description: Manage the power state of a Citrix machine
description:
  - This module can be used to start, shut down, suspend, resume, reboot, or reset a Citrix CVAD machine.
  - Validates that the machine's power state is manageable and that the requested action is in C(SupportedPowerActions).
  - When C(state=shutdown), waits until the machine reaches the C(Off) power state or C(timeout) expires.
extends_documentation_fragment: nbeernink.cvad.common_cvad
options:
  machine_name:
    description:
      - The name of the machine to manage power state for (usually fqdn).
    type: str
    required: true
    aliases: ['name', 'machine']
  state:
    description:
      - Desired power state or action for the machine.
    type: str
    required: true
    choices: ['started', 'shutdown', 'suspended', 'resumed', 'rebooted', 'reset']
  force:
    description:
      - Force the power action without waiting for user activity to stop.
      - Applicable when C(state=shutdown) or C(state=rebooted).
    type: bool
    required: false
    default: false
  timeout:
    description:
      - Maximum time in seconds to wait for the machine to reach the C(Off) power state when C(state=shutdown).
    type: int
    required: false
    default: 3600
"""

EXAMPLES = r"""
- name: Start a Citrix machine
  nbeernink.cvad.machine_powerstate:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    state: started

- name: Force shut down a Citrix machine and wait up to 10 minutes
  nbeernink.cvad.machine_powerstate:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    state: shutdown
    force: true
    timeout: 600

- name: Reboot a Citrix machine
  nbeernink.cvad.machine_powerstate:
    ddc_server: my-ddc.example.com
    username: admin
    password: hunter2
    machine_name: hostname.example.com
    state: rebooted
"""

RETURN = r"""
power_state:
  description: The power state of the machine.
  returned: success
  type: str
  sample: "On"
msg:
  description: Status message describing the action taken.
  returned: success
  type: str
  sample: "Machine 'hostname.example.com' power action 'started' executed successfully."
"""

import time

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.nbeernink.cvad.plugins.module_utils.base_argument_spec import (
    base_argument_spec,
)
from ansible_collections.nbeernink.cvad.plugins.module_utils.client import CVADClient

POLL_INTERVAL_SECONDS = 5


def _get_action_config(state, force):
    """Return (endpoint_action, required_supported_actions, target_power_state)."""
    if state == "started":
        return "$start", ("PowerOn",), "On"
    if state == "shutdown":
        if force:
            return "$shutdown?force=true", ("PowerOff", "Shutdown"), "Off"
        return "$shutdown", ("Shutdown",), "Off"
    if state == "suspended":
        return "$suspend", ("SuspendResume",), "Suspended"
    if state == "resumed":
        return "$resume", ("SuspendResume",), "On"
    if state == "rebooted":
        if force:
            return "$reboot?force=true", ("Reset", "Restart"), None
        return "$reboot", ("Restart",), None
    if state == "reset":
        return "$reboot?force=true", ("Reset",), None
    raise ValueError(f"Unsupported state: {state}")


def _wait_for_power_state(
    cvad_client,
    machine_id,
    machine_name,
    target_state,
    timeout,
    poll_interval=POLL_INTERVAL_SECONDS,
):
    """Poll the machine endpoint until PowerState equals target_state or timeout expires."""
    deadline = time.monotonic() + timeout
    while True:
        info = cvad_client.get(f"Machines/{machine_id}")
        current_state = info.get("PowerState")
        if current_state == target_state:
            return current_state

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"Timed out after {timeout}s waiting for machine '{machine_name}' "
                f"to reach power state '{target_state}' (current state: '{current_state}')."
            )

        time.sleep(min(poll_interval, remaining))


def run_module():
    module_args = base_argument_spec()
    module_args.update(
        machine_name=dict(
            type="str",
            required=True,
            aliases=["name", "machine"],
        ),
        state=dict(
            type="str",
            required=True,
            choices=[
                "started",
                "shutdown",
                "suspended",
                "resumed",
                "rebooted",
                "reset",
            ],
        ),
        force=dict(
            type="bool",
            required=False,
            default=False,
        ),
        timeout=dict(
            type="int",
            required=False,
            default=3600,
        ),
    )

    module = AnsibleModule(
        argument_spec=module_args,
        supports_check_mode=True,
    )

    machine_name = module.params["machine_name"]
    state = module.params["state"]
    force = module.params["force"]
    timeout = module.params["timeout"]

    if timeout < 0:
        module.fail_json(msg="The 'timeout' parameter must be a non-negative integer.")

    try:
        cvad_client = CVADClient(**module.params)

        machine_id = cvad_client.find_machine_id(machine_name)
        machine_info = cvad_client.get(f"Machines/{machine_id}")

        current_power_state = machine_info.get("PowerState")
        if current_power_state == "Unknown":
            module.fail_json(
                msg=(
                    f"Power state for machine '{machine_name}' is 'Unknown' "
                    "and cannot be managed via Citrix."
                )
            )

        endpoint_action, required_actions, target_power_state = _get_action_config(
            state, force
        )
        supported_actions = machine_info.get("SupportedPowerActions") or []
        if not any(action in supported_actions for action in required_actions):
            module.fail_json(
                msg=(
                    f"Power action '{state}' is not supported for machine '{machine_name}'. "
                    f"Supported power actions: {supported_actions}."
                )
            )

        if target_power_state is not None and current_power_state == target_power_state:
            module.exit_json(
                changed=False,
                power_state=current_power_state,
                msg=f"Machine '{machine_name}' is already in state '{target_power_state}'.",
            )

        if module.check_mode:
            module.exit_json(
                changed=True,
                power_state=current_power_state,
                msg=f"Machine '{machine_name}' would execute power action '{state}'.",
            )

        cvad_client.post(f"Machines/{machine_id}/{endpoint_action}")

        if state == "shutdown":
            try:
                final_power_state = _wait_for_power_state(
                    cvad_client=cvad_client,
                    machine_id=machine_id,
                    machine_name=machine_name,
                    target_state="Off",
                    timeout=timeout,
                )
            except TimeoutError as err:
                module.fail_json(msg=str(err))
        else:
            final_power_state = target_power_state or current_power_state

        module.exit_json(
            changed=True,
            power_state=final_power_state,
            msg=f"Machine '{machine_name}' power action '{state}' executed successfully.",
        )

    except AssertionError as error:
        module.fail_json(msg=str(error))


if __name__ == "__main__":
    run_module()
