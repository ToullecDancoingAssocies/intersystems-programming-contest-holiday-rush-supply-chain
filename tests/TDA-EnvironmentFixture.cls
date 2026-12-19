/// Test helper: process one explicitly selected fixture row, not an entire area.
Class TDA.EnvironmentFixture Extends %RegisteredObject
{
ClassMethod Inspect(runId As %String, readingId As %String, inventoryId As %String, stamp As %String) As %String [ Language = python ]
{
    from datetime import datetime
    from decimal import Decimal
    import importlib.util
    import json
    import iris
    spec = importlib.util.spec_from_file_location('tda_environment_fixture', '/opt/tda-python/TDA-Environment.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    iris.sql.exec('START TRANSACTION')
    try:
        module.query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', runId)
        module.lock()
        rows = module.query('SELECT uid,productId,quantity FROM SC_Data.ProductInventory WHERE uid=?', inventoryId)
        first = module.inspect_inventory(rows, runId, readingId, stamp, Decimal('30'), Decimal('80'), [(stamp,)], datetime.fromisoformat(stamp))
        second = module.inspect_inventory(rows, runId, readingId, stamp, Decimal('30'), Decimal('80'), [(stamp,)], datetime.fromisoformat(stamp))
        iris.sql.exec('COMMIT')
        return json.dumps({'first': first, 'second': second})
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
}
}
