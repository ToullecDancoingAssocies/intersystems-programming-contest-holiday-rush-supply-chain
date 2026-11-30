Class TDA.ComponentSubstitution Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property productId As %String(MAXLEN = 256) [ Required ];
Property originalItemId As %String(MAXLEN = 256) [ Required ];
Property substituteItemId As %String(MAXLEN = 256) [ Required ];
Property originalQuantity As %Numeric(SCALE = 3) [ Required ];
Property substituteQuantity As %Numeric(SCALE = 3) [ Required ];
Property unitOfMeasure As %String(MAXLEN = 32) [ Required ];
Index uidKey On uid [ Unique ];
}
