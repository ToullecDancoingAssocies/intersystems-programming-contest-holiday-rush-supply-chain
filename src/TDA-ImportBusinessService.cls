Class TDA.ImportBusinessService Extends Ens.BusinessService
{
Parameter ADAPTER = "";

Method OnProcessInput(pInput As TDA.ImportRequest, Output pOutput As TDA.ImportResponse) As %Status
{
    Quit ..SendRequestSync("TDA.ImportOperation",pInput,.pOutput)
}
}
