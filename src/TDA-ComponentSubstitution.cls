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
Storage Default
{
<Data name="ComponentSubstitutionDefaultData">
<Value name="1">
<Value>%%CLASSNAME</Value>
</Value>
<Value name="2">
<Value>uid</Value>
</Value>
<Value name="3">
<Value>productId</Value>
</Value>
<Value name="4">
<Value>originalItemId</Value>
</Value>
<Value name="5">
<Value>substituteItemId</Value>
</Value>
<Value name="6">
<Value>originalQuantity</Value>
</Value>
<Value name="7">
<Value>substituteQuantity</Value>
</Value>
<Value name="8">
<Value>UoMId</Value>
</Value>
</Data>
<DataLocation>^TDA.ComponentSubstitutionD</DataLocation>
<DefaultData>ComponentSubstitutionDefaultData</DefaultData>
<IdLocation>^TDA.ComponentSubstitutionD</IdLocation>
<IndexLocation>^TDA.ComponentSubstitutionI</IndexLocation>
<StreamLocation>^TDA.ComponentSubstitutionS</StreamLocation>
<Type>%Storage.Persistent</Type>
}

}
