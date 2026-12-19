Class TDA.StockSetup Extends %RegisteredObject
{
ClassMethod Apply(asOf As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_initial_stock', '/opt/tda-python/TDA-InitialStock.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.apply(asOf), ensure_ascii=False)
}
}
