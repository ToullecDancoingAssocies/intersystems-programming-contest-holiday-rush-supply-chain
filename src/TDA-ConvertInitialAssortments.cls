Class TDA.ConvertInitialAssortments Extends %RegisteredObject
{
ClassMethod Apply() As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_convert_assortments', '/opt/tda-python/TDA-ConvertInitialAssortments.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.apply(), ensure_ascii=False)
}
}
