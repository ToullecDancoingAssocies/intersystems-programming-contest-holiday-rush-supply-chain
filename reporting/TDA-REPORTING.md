# Logi Report integration

The optional `reporting` Compose profile starts Logi Report Server alongside SCO and the web gateway:

```powershell
$env:LOGI_REPORT_USERKEY = '<license user ID>'
$env:LOGI_REPORT_LICENSE_KEY = '<license key>'
docker compose --profile reporting up --build
```

The server is available at http://localhost:8888 after startup. The default image is `logianalytics/logireport-server:25.3.3-jdk17`; set `LOGI_REPORT_IMAGE` to the exact tag compatible with your license and Designer installation. Do not commit credentials or license keys. Container environment values are visible to Docker administrators. Server files persist in the `logireport-data` volume. The default server system database is intended for testing and evaluation only.

Place the compatible InterSystems IRIS JDBC driver in `reporting/jdbc/` before starting the server. Configure a reporting catalog and data source using `jdbc:IRIS://sco:1972/SC` and an appropriately authorized IRIS user. The driver, license, data source and reports are not preconfigured. `depends_on` controls start order only; wait until SCO is ready before connecting.

## Report Designer

InterSystems Reports Designer is a separate graphical application distributed as an installation kit. It is not included in the server image or this repository. Obtain the kit and license through InterSystems or Logi, install a compatible JDK and Designer on the workstation, then publish designed resources to Report Server. Check version and license compatibility. No verified Designer container image is configured.

References: https://docs.intersystems.com/components/csp/docbook/DocBook.UI.Page.cls?KEY=GISR_designer and https://docs.intersystems.com/components/csp/docbook/DocBook.UI.Page.cls?KEY=GISR_server
