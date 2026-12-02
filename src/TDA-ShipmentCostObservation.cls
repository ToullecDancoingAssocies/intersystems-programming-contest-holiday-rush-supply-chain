Class TDA.ShipmentCostObservation Extends %Persistent [ SqlSchemaName = SC_Data ]
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property shipmentType As %String(MAXLEN = 32) [ Required ];
Property shipmentId As %String(MAXLEN = 256) [ Required ];
Property carrierId As %String(MAXLEN = 256) [ Required ];
Property amount As %Numeric(SCALE = 2) [ Required ];
Property currency As %String(MAXLEN = 16) [ Required ];
Property source As %String(MAXLEN = 256);
Index uidKey On uid [ Unique ];
}
