Class TDA.InventoryLoss Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property inventoryRecordId As %String(MAXLEN = 256) [ Required ];
Property productId As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property quantity As %Numeric(SCALE = 3) [ Required ];
Property unitOfMeasure As %String(MAXLEN = 32) [ Required ];
Property occurredAt As %TimeStamp [ Required ];
Property reason As %String(MAXLEN = 256) [ Required ];
Index uidKey On uid [ Unique ];
}
