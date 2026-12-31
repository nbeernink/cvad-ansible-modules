============================
nbeernink.cvad Release Notes
============================

.. contents:: Topics

v0.0.16
=======

Minor Changes
-------------

- Added calls to the [Citrix Identity API][identity-api] to check if users
  exist before adding them. Previously, this triggered a ``changed`` event
  even when no changes occurred.

  Added unit tests simulating the Identity API finding and not finding a user.

  Refactored the ``matches_user`` function to be more DRY.

  [identity-api]: https://developer-docs.citrix.com/us/en/citrix-virtual-apps-desktops/citrix-cvad-rest-apis/apis.html#/Identity%20APIs/Identity_GetUsers
- Added diff-mode to ``machine_user_assignment`` module
- Removed repeated code around status msg (``Would remove`` & ``Removed``)
- aligned `machine_name` parameter in `delivery_group_machines` module (backwards compatible via alias `machine`)
- machine_catalog_machines - add support for adding virtual machines to machine catalogs with ``MachineType`` set to ``Virtual`` by resolving ``HostedMachineId`` and ``HypervisorConnection`` across configured hypervisors, with an optional ``hypervisor_path`` parameter to scope the search.

Breaking Changes / Porting Guide
--------------------------------

- machine_catalog_machines - the ``machine_name`` parameter now expects an FQDN (e.g., ``my-machine.example.org``) instead of ``DOMAIN\MACHINENAME`` to align with all other modules in the collection and translates the name to ``DOMAIN\SamAccountName`` via the Identity API before adding to a catalog

Bugfixes
--------

- Stop redirecting maintenancemode to maintenance_mode
  This broke the module as the new one does not handle 'state' and instead requires 'enable_maintenance_mode'

  Unit tests didn't catch this because test_machine_maintenancemode.py imports machine_maintenancemode.run_module directly in Python

v0.0.15
=======

Minor Changes
-------------

- Added AI-assisted unit-testing
- Added `machine_powerstate` module - Allows managing powerstate for machines that support it.
- Interal search function rename
- Logic improvement in inventory script
- Module documentation improvements
- Remove induced sleep, no longer needed since client handles rate limiting

Deprecated Features
-------------------

- machine_maintenancemode - module will be deprecated in favor of `machine_maintenance_mode`
  It has more explicit parameter naming (``enable_maintenance_mode`` over ``state``) and no longer
  sends actual booleans in the payload instead of string true/false

Bugfixes
--------

- Improve request handling by not trying to parse empty body on HTTP 204 response
- Prevent double slashes in request handling

v0.0.14
=======

Bugfixes
--------

- Fix `delivery_group_machines`-module failing to look up machines in a delivery group with a space in the name
  https://github.com/nbeernink/cvad-ansible-modules/issues/21

v0.0.13
=======

Minor Changes
-------------

- Add `keyed_groups` option to inventory plugin
- Add `machine_filter` option to the inventory plugin
- Add `want_tags` option which groups machines by tags
- All hosts in the inventory will be lowercased
- Inventory errors will be raised by AnsibleParserError

v0.0.12
=======

Minor Changes
-------------

- Added `machine_tags` module to manage a machine's tags

v0.0.11
=======

Minor Changes
-------------

- Implemented HTTP 429 API rate limit handling, client will now follow the API's instructions for up to a max of 5 retries. If no delay is given, the default is to wait 10 seconds (should be rare)

v0.0.10
=======

Minor Changes
-------------

- Add support for module_defaults
- Allow specifying a message as reason for maintenance mode

v0.0.9
======

Minor Changes
-------------

- Add machine user assignment module

v0.0.8
======

Release Summary
---------------

This 0.0.8 release adds a new module `machine_catalog_machines` as well as a bugfix for the maintenance module

Minor Changes
-------------

- Added new module `machine_catalog_machines`
- Bugfix machine_maintenance_mode swapped info messages (it would say exiting maintenance when in reality it would enter and the other way around)

v0.0.7
======

Release Summary
---------------

ContinuationToken and inventory upgrade

Major Changes
-------------

- Add inventory group_prefix
- Add inventory groups for MaintenanceMode, PowerState, MachineType, DeliveryGroup, MachineCatalog
- Add support for paging through the REST API (ContinuationToken) https://developer-docs.citrix.com/en-us/citrix-virtual-apps-desktops/citrix-cvad-rest-apis/how-to-use-paging-to-query-many-objects-through-multiple-api-calls

v0.0.6
======

Release Summary
---------------

Add the first basic Citrix inventory plugin

New Plugins
-----------

Inventory
~~~~~~~~~

- nbeernink.cvad.cvad - Citrix Virtual Apps and Desktops inventory plugin

v0.0.5
======

Release Summary
---------------

Add antsibull for changelog tracking

v0.0.4
======

Release Summary
---------------

Bugfix + coding style update

Bugfixes
--------

- Ensure ansible-sanity test completes succesfully
- Fix machine_info's python import
