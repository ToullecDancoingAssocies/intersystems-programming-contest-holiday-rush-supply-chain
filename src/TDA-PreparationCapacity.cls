Class TDA.PreparationCapacity Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property capacityDate As %Date [ Required ];
Property maxAssortments As %Numeric(SCALE = 3) [ Required ];
Property unitOfMeasure As %String(MAXLEN = 32) [ Required ];
Property source As %String(MAXLEN = 256);
Index uidKey On uid [ Unique ];
}
