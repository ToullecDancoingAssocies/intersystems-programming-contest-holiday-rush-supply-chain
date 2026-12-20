# Deploy and replay from a GitHub clone

## First installation on Windows

Install Git, Docker Desktop with Compose, Python 3 and Node.js/npm. Start Docker Desktop and ensure the machine can obtain the InterSystems SCO and Seq container images and the pinned npm packages. From a new checkout:

```powershell
git clone https://github.com/ToullecDancoingAssocies/intersystems-programming-contest-holiday-rush-supply-chain.git
cd intersystems-programming-contest-holiday-rush-supply-chain
powershell -ExecutionPolicy Bypass -File deploiement/TDA-Deploy.ps1 -AllowAnonymous
powershell -ExecutionPolicy Bypass -File deploiement/TDA-StartFrontend.ps1
```

Open `http://127.0.0.1:8095/` and sign in using the demonstration account `TDA` / `TDA`. The account is created only if it does not exist; an existing account's password and permissions are not changed. The setup includes the simulated supplier, simulated carrier and local Seq service. The default Web Gateway port is 54774; setting `TDA_WEBGATEWAY_PORT` before both commands selects another port. The account and anonymous SEEKDATA configuration are intended for an isolated contest demonstrator.

The deployment activates the IRIS import production, imports the contest CSVs in dependency order, checks a source record for every imported file in SQL, prepares the approved fictional stock and commercial references, and loads synthetic history. Imports and setup modify the target database. The first run can take several minutes. Product weights, prices, initial lot details and environmental limits are demonstrator assumptions, not manufacturer data.

On the overview, select a difficulty and confirm the account password to start a real game. The interface displays its run ID and periodically refreshes the warehouse. **Quick check** runs a 15-second game; the difficulty scenarios run for 30 minutes. Game activity affects the connected stock. See [the interface guide](TDA-frontend.md) for alert polling and current limitations.

## Reset and replay

After finishing a game, stop any game engine and run:

```powershell
powershell -ExecutionPolicy Bypass -File deploiement/TDA-ResetDemo.ps1 -AllowAnonymous
```

The command stops the selected Compose project, moves its `external/dur` state to a uniquely named `TDA-before-reset-*` directory under `external/`, recreates the services and repeats the deployment. The previous database, including alerts and history, remains in that archive; the new game starts with reloaded data. Seq uses a separate Docker volume and is not erased by this reset. The command checks the container's actual mount, Compose project and resolved paths before moving anything. Do not remove the archive until you have verified the new game.

If the redeployment stops after the old state was archived, leave the archive in place and rerun `TDA-Deploy.ps1 -AllowAnonymous` after resolving the reported issue. On custom ports or separate test projects, the scripts also accept explicit container, Compose project, Compose file and API URL arguments. `external/`, local users and durable data are not transferred by Git.
