Class TDA.ImportRequest Extends Ens.Request
{
Property Filename As %String(MAXLEN = 256) [ Required ];
Property CSV As %Stream.GlobalCharacter;
}
