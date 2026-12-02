Class TDA.StockReservation Extends %Persistent [ SqlSchemaName = SC_Data ]
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property salesOrderId As %String(MAXLEN = 256) [ Required ];
Property salesOrderLineId As %String(MAXLEN = 256) [ Required ];
Property productId As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property quantity As %Numeric(SCALE = 3) [ Required ];
Property unitOfMeasureId As %Integer [ Required ];
Property reservedAt As %TimeStamp [ Required ];
Property status As %String(MAXLEN = 64) [ Required ];
Index uidKey On uid [ Unique ];
}
