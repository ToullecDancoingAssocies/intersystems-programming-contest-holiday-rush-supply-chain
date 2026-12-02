/// Ancienne definition : la table SC_Data.HumidityPolicy est creee par le script SQL dedie.
Class TDA.HumidityPolicy Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property warningPercent As %Numeric(SCALE = 2) [ Required ];
Property criticalPercent As %Numeric(SCALE = 2) [ Required ];
Index uidKey On uid [ Unique ];
}
