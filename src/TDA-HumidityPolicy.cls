/// Ancienne definition : la table SC_Data.HumidityPolicy est creee par le script SQL dedie.
Class TDA.HumidityPolicy Extends %Persistent
{
Property uid As %String(MAXLEN = 256) [ Required ];
Property locationId As %String(MAXLEN = 256) [ Required ];
Property warningPercent As %Numeric(SCALE = 2) [ Required ];
Property criticalPercent As %Numeric(SCALE = 2) [ Required ];
Index uidKey On uid [ Unique ];
Storage Default
{
<Data name="HumidityPolicyDefaultData">
<Value name="1">
<Value>%%CLASSNAME</Value>
</Value>
<Value name="2">
<Value>uid</Value>
</Value>
<Value name="3">
<Value>locationId</Value>
</Value>
<Value name="4">
<Value>warningPercent</Value>
</Value>
<Value name="5">
<Value>criticalPercent</Value>
</Value>
</Data>
<DataLocation>^TDA.HumidityPolicyD</DataLocation>
<DefaultData>HumidityPolicyDefaultData</DefaultData>
<IdLocation>^TDA.HumidityPolicyD</IdLocation>
<IndexLocation>^TDA.HumidityPolicyI</IndexLocation>
<StreamLocation>^TDA.HumidityPolicyS</StreamLocation>
<Type>%Storage.Persistent</Type>
}

}
