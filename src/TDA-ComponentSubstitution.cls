/// Ancienne definition ; utiliser le script SQL dedie pour la table SC_Data.
Class TDA.ComponentSubstitution Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property productId As %String(MAXLEN = 256) [ Required ];
Property originalItemId As %String(MAXLEN = 256) [ Required ];
Property substituteItemId As %String(MAXLEN = 256) [ Required ];
Property originalQuantity As %Numeric(SCALE = 3) [ Required ];
Property substituteQuantity As %Numeric(SCALE = 3) [ Required ];
Property UoMId As %Integer [ Required ];
Index uidKey On uid [ Unique ];
}
