"""Helpers for real IRIS demonstrator setup; no mocks."""
import os
import subprocess


def invoke_setup(methods):
    commands = ['SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/TDA-DemoSetup.cls","ck") WRITE "TDA_LOAD_DEMO=",$SYSTEM.Status.IsOK(sc),!']
    for method in methods:
        commands.append('TRY { WRITE ##class(TDA.DemoSetup).' + method + ',! } CATCH ex { WRITE "TDA_DEMO_ERROR=",ex.DisplayString(),! }')
    commands.append('HALT')
    result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                             'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                             '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                            input='\n'.join(commands) + '\n', text=True, capture_output=True, timeout=600)
    output = result.stdout + result.stderr
    if result.returncode or 'TDA_LOAD_DEMO=1' not in output or 'TDA_DEMO_ERROR=' in output:
        raise RuntimeError(output)
    return output
