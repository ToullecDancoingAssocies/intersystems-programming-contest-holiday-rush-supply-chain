Class TDA.HumidityReading Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property observedAt As %TimeStamp [ Required ];
Property relativeHumidity As %Numeric(SCALE = 2) [ Required ];
Property unitOfMeasure As %String(MAXLEN = 32) [ Required ];
Property source As %String(MAXLEN = 256);
Index uidKey On uid [ Unique ];
}
