# IRIS JDBC driver

Place a compatible InterSystems IRIS JDBC driver JAR in this directory. Logi Report Server mounts this directory read-only at `/var/lib/logi-report/additional-lib` and adds libraries found there to its classpath on startup.

The driver is not bundled in this repository. Verify its version and distribution terms. The JDBC address from the reporting container is `jdbc:IRIS://sco:1972/SC`; credentials and SQL permissions must be configured separately in the reporting catalog.
