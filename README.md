# Holiday Rush: Sam's Warehouse

**TL;DR:** A local warehouse demonstrator for the InterSystems Holiday Rush contest. Sam reviews synthetic history, orders supplies, monitors indoor temperature and humidity, manages staff and expiration decisions, and sees stock, alerts, shipments, score and profitability. The application uses InterSystems IRIS and Supply Chain Orchestrator (SCO), with a React interface and separate simulated supplier and carrier services.

## Install and run on Windows

Prerequisites: Git, Docker Desktop with Compose, Python 3 and Node.js/npm. Start Docker Desktop and make sure it can obtain the InterSystems SCO and Seq images and the npm packages. From a new checkout:

```powershell
git clone https://github.com/ToullecDancoingAssocies/intersystems-programming-contest-holiday-rush-supply-chain.git
cd intersystems-programming-contest-holiday-rush-supply-chain
powershell -ExecutionPolicy Bypass -File deploiement/TDA-Deploy.ps1 -AllowAnonymous
powershell -ExecutionPolicy Bypass -File deploiement/TDA-StartFrontend.ps1
```

Open **http://127.0.0.1:8095/** and sign in with the local demonstration account **TDA / TDA**. On the overview, choose a scenario and confirm the password to start a game. **Quick check** runs for 15 seconds; easy, hard and catastrophic each run for 30 minutes and represent approximately 90 simulated days. Keep the interface server running while playing. The first deployment loads the contest CSVs, synthetic history and fictional demo references and can take several minutes.

The Gateway defaults to port 54774. If that port is in use, set `$env:TDA_WEBGATEWAY_PORT='54880'` before running both commands. The account and anonymous SEEKDATA service are for an isolated demonstration; use a different security configuration for sensitive data. Full instructions and a replay procedure are in [deployment and replay](documentation/TDA-github-deploy.md).

## What Sam can do

- Compare the same ISO week across up to six years of synthetic history and record a demand forecast.
- Schedule a supplier order for a simulated date and follow receipt, sampling, repair and putaway for supported deliveries.
- Review eligible A/B stock and aggregate sold-but-undelivered reservations; a negative balance signals a shortage. An assortment is a sales shortcut assembled from its components.
- Monitor indoor temperature and humidity, receive retained alerts, correct expiration dates, record expiration losses, set team priorities and plan employee hours.
- See game orders, packages, physical carrier handovers, the score and financial results by period, package and employee.

IRIS is the source of operational orders, inventory and shipments. The engine triggers events through REST; a supplier and a carrier outside IRIS simulate the other parties. Same-step indoor readings are processed transactionally. Alerts are retained in IRIS and marked communicated when the interface polls them.

## Replay and data

After stopping the game, run `powershell -ExecutionPolicy Bypass -File deploiement/TDA-ResetDemo.ps1 -AllowAnonymous`. It stops the selected Compose project, archives its durable directory under `external/TDA-before-reset-*`, recreates the services and reloads the demonstration data. Seq has a separate volume. If reset fails after the archive, retain it and rerun deployment after fixing the reported error. The unversioned `external/` directory, local accounts and data are not included in Git.

Supplier prices and weights, sale prices, missing initial lot details and indoor limits are fictional demonstrator inputs. The simulated history is separate from operational stock. The current model handles whole-item, one-level receipt and package workflows and has review paths for exceptional cases. Simultaneous games sharing stock, some recovery paths and difficulty calibration remain incomplete. The easy scenario completed a 90-day unattended trial, but the result is not a calibrated game balance test.

## Contest scope and known gaps

The current next-lot endpoint selects FEFO stock eligible through its expiration date; it does not yet enforce the contest's three-week shipping margin. Indoor environmental readings are simulated: an external weather feed and the requested native SCO weather-issue integration are not implemented, in accordance with the project scope chosen for this demonstrator. A native SCO analytics-cube supplier-performance KPI is also not yet implemented. These are material gaps against the contest task, not completed features.

## Documentation and verification

- [Sam's interface](documentation/TDA-frontend.md), [warehouse flows](documentation/TDA-guide-flows.html) and [simulation](documentation/TDA-guide-simulation.html)
- [Profitability and limitations](documentation/TDA-profitability-design.md) and [scenario observations](documentation/TDA-difficulty-scenarios.md)
- [Deployment from GitHub and replay](documentation/TDA-github-deploy.md); [isolated scenario validation](documentation/TDA-isolated-scenario.md)
- [REST API specification](models/TDA-openapi.json) and real IRIS tests in `tests/`

The application uses the `SC` namespace and the SCO Community Edition 2026.1-1.7.3 image. Compose mounts `src/`, `data/` and `models/` read-only under `/opt/tda-python`, `/opt/tda-data` and `/opt/tda-models`; durable IRIS data is stored under `external/`. The source is available under the repository's [license](LICENSE).
