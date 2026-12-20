"""Read SCO product and supplier references for the local Sam interface."""
import json
import iris


def query(sql):
    try:
        return list(iris.sql.exec(sql))
    except Exception as exc:
        if getattr(exc, 'sqlcode', None) == 100:
            return []
        raise


def read():
    products = query('SELECT uid,name,defaultUom FROM SC_Data.Product ORDER BY uid')
    suppliers = query('SELECT ps.productId,ps.supplierId,s.name FROM SC_Data.ProductSupplier ps JOIN SC_Data.Supplier s ON s.uid=ps.supplierId ORDER BY ps.productId,ps.supplierId')
    return json.dumps({'http_status':200,
                       'products':[{'id':str(uid),'name':str(name or uid),'unit':str(unit or '')} for uid,name,unit in products],
                       'suppliers':[{'productId':str(product),'id':str(supplier),'name':str(name or supplier)} for product,supplier,name in suppliers]})
