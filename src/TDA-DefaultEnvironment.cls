Class TDA.DefaultEnvironment Extends %RegisteredObject
{
ClassMethod Apply() As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_default_environment', '/opt/tda-python/TDA-DefaultEnvironment.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.apply(), ensure_ascii=False)
}
}
