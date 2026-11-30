# Embedded Python source directory

This directory is no longer mounted in the SCO container. Project source files belong in `../src/`, which is mounted read-only at `/opt/tda-python`. `PYTHONPATH` adds that location to the embedded Python module search path. The mount is outside the durable IRIS directory.

The path was verified in Embedded Python launched from an IRIS session. The standalone `irispython` launcher has a different search path and did not include this directory in the initial test; configure and test it separately if needed.

Project source files use the required `TDA-` filename prefix. Hyphens are not valid in standard Python import identifiers: use a compatible explicit file-loading strategy when importing such source files. Install third-party packages separately in the appropriate durable Python directory, not in this read-only mount.
