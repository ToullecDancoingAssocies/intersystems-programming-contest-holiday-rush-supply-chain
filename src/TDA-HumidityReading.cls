Class TDA.HumidityReading Extends %Persistent [ SqlSchemaName = SC_Data ]
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property observedAt As %TimeStamp [ Required ];
Property relativeHumidity As %Numeric(SCALE = 2) [ Required ];
Property unitOfMeasureId As %Integer [ Required ];
Property source As %String(MAXLEN = 256);
Index uidKey On uid [ Unique ];
}
