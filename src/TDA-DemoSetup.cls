Class TDA.DemoSetup Extends %RegisteredObject
{
ClassMethod SeedReference() As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.seed_reference()
}
ClassMethod SeedHistory(asOf As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.seed_history(asOf)
}
ClassMethod VerifyReference() As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify_reference()
}
ClassMethod VerifyHistory(asOf As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify_history(asOf)
}
ClassMethod VerifySIM(requestID As %String, kind As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify_sim(requestID, kind)
}
ClassMethod VerifyInsert() As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify_insert()
}
}
