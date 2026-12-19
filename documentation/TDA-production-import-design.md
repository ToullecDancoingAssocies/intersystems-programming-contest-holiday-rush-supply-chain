# IRIS production for file import - task 26

## Existing behavior and discovered constraint

The current authenticated `POST /api/compass/v1/importation` directly invokes Embedded Python, validates a complete CSV and runs a transaction per file. It archives the received file after success or moves it to the error directory after failure. The route is not currently an IRIS interoperability production. A commit or archive failure can leave an uncertain outcome; the existing response distinguishes archive failure but is not a general exactly-once protocol.

On 19 December 2026, `Ens.Director.GetProductionStatus` reported the SCO production `SC.Core.BP.SCDefaultProduction` already running in namespace `SC`. A namespace runs only one production at a time; replacing or stopping that production to start a separate import production would disrupt SCO. The `USER` namespace reported a stopped production; it may be useful for isolated production testing, but its access to SCO data and configuration must be verified before use. These are local observations, not assumptions about another installation.

## Proposed integration

Use the existing authenticated REST route as the synchronous ingress, with a production business service and operation configured within the running SCO production or within another explicitly designed compatible deployment. The prototype now has `TDA.ImportBusinessService`, `TDA.ImportOperation`, request and response messages, and a separate `TDA.ImportTestProduction`. An adapterless business service can be invoked through `Ens.Director.CreateBusinessService` when configured in the running production. It forwards a request to an operation; the operation invokes the existing validated import engine and returns a response. The production's message history must not inadvertently expose sensitive CSV contents or exceed stream limits; define retention, access and size handling before connecting real files. See [InterSystems: invoking a business service directly](https://docs.intersystems.com/supplychain20231/csp/docbook/DocBook.UI.Page.cls?KEY=EGDV_adv) and [defining business operations](https://docs.intersystems.com/irislatest/csp/docbook/DocBook.UI.Page.cls?KEY=EGDV_busop).

Preserve the current full-file request contract, the five-MiB request limit, mapping validation, transactional import, logs and distinct archive-failure response. Do not reintroduce the removed schema-review import lock. A production delivery retry must not silently repeat a committed import whose response was lost: define an operation identity, durable result and recovery protocol before enabling automatic retry. Keep archived and error files and existing production configuration intact.

## Work still required

The prototype classes compile in `USER`. A real test starts the test production only when `USER` has no active production, creates a temporary carrier table only when absent, imports a uniquely named fictional carrier through the service and operation, verifies its row in SQL, stops the test production and drops its own test table. The SCO production is not stopped or modified. The test also checks an unknown filename. It does not prove that the production is ready for real data.

Verify the supported way to integrate the new items into the existing SCO production without replacing or disabling it. Exercise message retry, SQL content, archive failures, restart, response-loss cases and five-MiB streams; confirm that a second request cannot cause duplicate side effects. Then connect the REST endpoint and document deployment and rollback. The current import route remains direct Python and no production component has been deployed into the running SCO production.

Task 26 is in progress. This review did not stop, modify or restart the existing SCO production and did not import or alter files.
