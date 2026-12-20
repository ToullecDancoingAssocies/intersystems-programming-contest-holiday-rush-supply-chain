# Sam's local interface

Start the IRIS stack and its Web Gateway first. On Windows, run from the project root:

```powershell
powershell -ExecutionPolicy Bypass -File deploiement/TDA-StartFrontend.ps1
```

Open `http://127.0.0.1:8095/`. The command installs pinned React, React DOM and esbuild versions under the unversioned `external/tda-front-tools` directory if necessary, builds the application into `external/tda-front-build`, and runs a loopback-only server. It requires Node.js, npm, Python and initial access to the npm registry. The API defaults to `http://127.0.0.1:54774`, or to the port in `TDA_WEBGATEWAY_PORT`; pass `-Upstream` for a different local Gateway and `-Port` to change the interface port. On the original development machine, use `-Upstream http://127.0.0.1:54880`. Keep the command running while using the interface. Do not expose this development server to the network.

Sign in using an IRIS account with the appropriate API permissions. Tokens stay in browser memory and are refreshed through IRIS; signing out or reloading clears the session. Choose a scenario on the overview and confirm the account password to launch the local game engine. The run ID appears automatically, and the dashboard refreshes periodically. A run started outside this interface can still be opened by pasting its ID and selecting **Refresh warehouse**. The server allows only one game launched through this interface at a time; it cannot prevent another process from starting a concurrent game against the same stock.

The interface supports weekly history comparison across up to six years, displays game orders, packages, eligible stock balances, received alerts, employees, tasks, receipts and financial results, and provides forms for forecasts, scheduled supplier orders, team priorities, employee hours, expiration decisions and product environment limits. It is an initial implementation: product and supplier identifiers can be selected from SCO-backed suggestions; the displayed score covers recorded orders only; scoring across unsent scenario events, alert history and exceptional workflows need further work. The overview shows eligible A/B stock minus global reservations; unsupported units are marked unknown. Inputs use simulated dates and times where indicated. IRIS rejects decisions outside their allowed time window.

After login, the browser polls for alerts every 15 seconds. The API marks returned alerts as communicated in IRIS; the records are retained, and this interface displays them until sign-out or page reload. There is no separate acknowledgement, replay or per-user delivery tracking. A network interruption after the server commits can result in an alert being marked communicated without being shown.

The browser smoke test is `node tests/TDA-TestFrontend.cjs` after the interface has been built and started. It requires a local Chrome installation and `playwright-core` in `external/tda-front-tools`; it deliberately blocks the alert request so that the test does not acknowledge unrelated demonstration alerts. Login and historical data are served by real IRIS APIs. The smoke test does not validate every interface workflow.

For the optional browser test, install the same pinned build dependencies together with the test driver:

```powershell
npm install --prefix external/tda-front-tools --no-save --no-package-lock react@19.2.0 react-dom@19.2.0 esbuild@0.25.12 playwright-core@1.58.2
```

The browser smoke test creates a short, uniquely identified game to read real dashboard data; it does not start the simulation engine. `tests/TDA-TestFrontendAlertRest.py` filters polling to a unique real alert and checks its communicated state without deleting it. Browser tests for supplier, employee and expiration forms use isolated fixtures.

The quick-check scenario lasts 15 seconds and creates a real customer order; the three difficulty scenarios last 30 minutes. Starting any scenario operates on the connected warehouse. The launch password is supplied again for the engine to obtain its own IRIS tokens and is passed only to that child process, not written to a project file. The interface server must remain running during the game.

On Windows the local server claims its listening address exclusively: attempting to start another server on the same port fails instead of directing some requests to an old process. If an older server was started before this fix, stop that server before starting the updated one. `python tests/TDA-TestFrontendProxy.py` checks real authentication, game status and rejection of a second listener without starting a game or polling alerts.

On 20 December, the browser suite was rerun on a clean isolated IRIS copy: login and proxy, quick game launch and duplicate-launch rejection, history and stock display, forecasts and supplier orders, team priorities and hours, expiration correction and loss, product environmental limits and filtered alert polling passed. The form tests verify their effects in IRIS SQL. The launcher also correctly reports a failure when its port is already in use. These checks cover the exercised flows, not every exceptional path or the balance of a full game.

A quick-game attempt against a different isolated copy that had already advanced through a 90-day game failed because its existing inventory blocks were dated after the new game's starting clock. The interface now displays the engine failure and a conditional replay-reset instruction; this error path was verified in a browser against that isolated copy. Reset the demonstrator before replaying: use `deploiement/TDA-ResetDemo.ps1 -AllowAnonymous` after stopping the game, as documented in `TDA-github-deploy.md`. Shared-stock clock and concurrent-game handling remain task 42.
