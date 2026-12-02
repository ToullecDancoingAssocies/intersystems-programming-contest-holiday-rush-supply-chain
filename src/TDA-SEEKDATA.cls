/// Service REST en lecture seule pour consulter une globale du namespace de l'application web.
/// Configurer TDA.SEEKDATA comme Dispatch class de l'application CSP cible.
Class TDA.SEEKDATA Extends %CSP.REST
{

Parameter PageSize = 125;

XData UrlMap
{
<Routes>
<Route Url="/SEEKDATA" Method="POST" Call="SeekData"/>
</Routes>
}

/// Lit un noeud (mode W) ou une page de noeuds descendants (mode ZW).
ClassMethod SeekData() As %Status
{
    Set %response.ContentType = "application/json"
    Set %response.CharSet = "utf-8"
    Set body = ..ReadBody()
    Set %response.Status = 200
    Try {
        Set status = ..SeekDataBody(body)
    } Catch exception {
        Set %response.Status = 500
        Do ##class(TDA.JwtProbe).LogRequest("POST", "SEEKDATA", body, 500, "", "", "")
        Throw exception
    }
    Do ##class(TDA.JwtProbe).LogRequest("POST", "SEEKDATA", body, +%response.Status, "", "", "")
    Return status
}

ClassMethod SeekDataBody(body As %String) As %Status [ Private ]
{
    Try {
        Set request = ##class(%Library.DynamicObject).%FromJSON(body)
    } Catch exception {
        Do ..WriteError(400,"JSON invalide")
        Return $$$OK
    }

    If ('$IsObject(request)) || ('request.%IsA("%Library.DynamicObject")) {
        Do ..WriteError(400,"Le body doit etre un objet JSON")
        Return $$$OK
    }

    If 'request.%IsDefined("globalName") {
        Do ..WriteError(400,"globalName est obligatoire")
        Return $$$OK
    }

    Set globalName = request.globalName
    If '..IsGlobalName(globalName) {
        Do ..WriteError(400,"globalName invalide")
        Return $$$OK
    }

    If 'request.%IsDefined("mode") {
        Do ..WriteError(400,"mode est obligatoire")
        Return $$$OK
    }

    Set mode = $ZCONVERT(request.mode,"U")
    If (mode'="W") && (mode'="ZW") {
        Do ..WriteError(400,"mode doit etre W ou ZW")
        Return $$$OK
    }

    Set subscript = []
    If request.%IsDefined("subscript") {
        Set subscript = request.subscript
        If ('$IsObject(subscript)) || ('subscript.%IsA("%Library.DynamicArray")) {
            Do ..WriteError(400,"subscript doit etre un tableau JSON")
            Return $$$OK
        }
    }

    If '..IsValidSubscript(subscript) {
        Do ..WriteError(400,"Chaque subscript doit etre une valeur simple")
        Return $$$OK
    }

    Set reference = ..BuildReference(globalName,subscript)
    If mode="W" {
        Do ..WriteNode(reference,globalName,subscript)
        Return $$$OK
    }

    Set hasPage = request.%IsDefined("numeroPage")
    If 'hasPage {
        Set totalRecords = ..CountNodes(reference)
        Set response = ..BuildResponse(globalName,subscript,"ZW")
        Set response.type = "HEADER"
        Set response.totalRecords = totalRecords
        Set response.pageSize = ..#PageSize
        Set response.maxPages = ..MaxPages(totalRecords)
        Do response.%ToJSON()
        Return $$$OK
    }

    Set page = request.numeroPage
    If (page'?1.N) || (page<1) {
        Do ..WriteError(400,"numeroPage doit etre un entier superieur ou egal a 1")
        Return $$$OK
    }

    Do ..WritePage(reference,globalName,subscript,page)
    Return $$$OK
}

/// Lit le flux HTTP entier afin de pouvoir parser un JSON de taille quelconque.
ClassMethod ReadBody() As %String [ Private ]
{
    Set body = ""
    For {
        Set chunk = %request.Content.Read(32000)
        Quit:chunk=""
        Set body = body_chunk
    }
    Return body
}

/// Accepte uniquement les noms de globales applicatives, sans caractere d'indirection.
/// Les minuscules sont admises pour les suffixes historiques legacy tels que HistChg.
ClassMethod IsGlobalName(pGlobalName As %String) As %Boolean [ Private ]
{
    Set character = $Extract(pGlobalName,1)
    If pGlobalName="" Return 0
    If (character'?1U) && (character'?1L) Return 0

    Set valid = 1
    For position=1:1:$Length(pGlobalName) {
        Set character = $Extract(pGlobalName,position)
        If (character'?1U) && (character'?1L) && (character'?1N) {
            Set valid = 0
            Quit
        }
    }
    Return valid
}

/// Refuse les objets et tableaux imbriques dans les sous-scripts recus.
ClassMethod IsValidSubscript(pSubscript As %DynamicArray) As %Boolean [ Private ]
{
    Set valid = 1
    Set iterator = pSubscript.%GetIterator()
    While iterator.%GetNext(.key,.value) {
        If $IsObject(value) {
            Set valid = 0
            Quit
        }
    }
    Return valid
}

/// Construit une reference indirecte apres echappement des sous-scripts JSON.
ClassMethod BuildReference(pGlobalName As %String, pSubscript As %DynamicArray) As %String [ Private ]
{
    Set reference = "^"_pGlobalName
    If pSubscript.%Size()=0 Return reference

    Set reference = reference_"("
    For position=0:1:(pSubscript.%Size()-1) {
        Set value = pSubscript.%Get(position)
        If position>0 Set reference = reference_","
        Set reference = reference_..QuoteSubscript(value)
    }
    Set reference = reference_")"
    Return $Name(@reference)
}

/// Encapsule toujours les sous-scripts dans des guillemets afin d'eviter toute injection ObjectScript.
ClassMethod QuoteSubscript(pValue As %String) As %String [ Private ]
{
    Return $Char(34)_$Replace(pValue,$Char(34),$Char(34,34))_$Char(34)
}

/// Repond au mode W avec la valeur exacte du noeud et son etat $DATA.
ClassMethod WriteNode(pReference As %String, pGlobalName As %String, pSubscript As %DynamicArray) [ Private ]
{
    Set dataState = $Data(@pReference)
    Set response = ..BuildResponse(pGlobalName,pSubscript,"W")
    Set response.reference = pReference
    Set response.dataDefined = (dataState#2)
    Set response.hasChildren = (dataState>9)
    If response.dataDefined Set response.value = $Get(@pReference)
    Do response.%ToJSON()
    Return
}

/// Repond a une page ZW et recalcule le total pour conserver une pagination exacte.
ClassMethod WritePage(pReference As %String, pGlobalName As %String, pSubscript As %DynamicArray, pPage As %Integer) [ Private ]
{
    Set totalRecords = ..CountNodes(pReference)
    If pPage>..MaxPages(totalRecords) {
        Do ..WriteError(400,"numeroPage superieur au nombre de pages")
        Return
    }

    Set response = ..BuildResponse(pGlobalName,pSubscript,"ZW")
    Set response.type = "PAGE"
    Set response.page = pPage
    Set response.pageSize = ..#PageSize
    Set response.totalRecords = totalRecords
    Set response.maxPages = ..MaxPages(totalRecords)
    Set response.records = ..GetPage(pReference,pPage)
    Do response.%ToJSON()
    Return
}

/// Compte les noeuds ayant une DATA, y compris le noeud de depart lorsqu'il porte une valeur.
ClassMethod CountNodes(pReference As %String) As %Integer [ Private ]
{
    Set count = 0
    If $Data(@pReference)#2 Set count = count+1

    Set nextReference = pReference
    For {
        Set nextReference = $Query(@nextReference)
        Quit:nextReference=""
        Quit:'..IsDescendant(pReference,nextReference)
        If $Data(@nextReference)#2 Set count = count+1
    }
    Return count
}

/// Retourne au plus PageSize noeuds de la page demandee, au format equivalent a ZWRITE.
ClassMethod GetPage(pReference As %String, pPage As %Integer) As %DynamicArray [ Private ]
{
    Set records = []
    Set firstRecord = ((pPage-1)*..#PageSize)+1
    Set lastRecord = pPage*..#PageSize
    Set position = 0

    If $Data(@pReference)#2 {
        Set position = position+1
        If position'<firstRecord,position'>lastRecord Do records.%Push(..BuildRecord(pReference))
    }

    Set nextReference = pReference
    For {
        Set nextReference = $Query(@nextReference)
        Quit:nextReference=""
        Quit:'..IsDescendant(pReference,nextReference)
        If $Data(@nextReference)#2 {
            Set position = position+1
            If position'<firstRecord {
                If position>lastRecord Quit
                Do records.%Push(..BuildRecord(nextReference))
            }
        }
    }
    Return records
}

/// Indique si une reference issue de $QUERY appartient au sous-arbre demande.
ClassMethod IsDescendant(pReference As %String, pCandidate As %String) As %Boolean [ Private ]
{
    If $Extract(pReference,*)=")" {
        Set prefix = $Extract(pReference,1,$Length(pReference)-1)_","
    } Else {
        Set prefix = pReference_"("
    }
    Return $Extract(pCandidate,1,$Length(prefix))=prefix
}

/// Fabrique un enregistrement REST pour un noeud qui porte une DATA.
ClassMethod BuildRecord(pReference As %String) As %DynamicObject [ Private ]
{
    Set record = {}
    Set record.reference = pReference
    Set record.value = $Get(@pReference)
    Return record
}

/// Fabrique l'enveloppe commune aux reponses W, HEADER et PAGE.
ClassMethod BuildResponse(pGlobalName As %String, pSubscript As %DynamicArray, pMode As %String) As %DynamicObject [ Private ]
{
    Set response = {}
    Set response.ok = 1
    Set response.globalName = pGlobalName
    Set response.subscript = pSubscript
    Set response.mode = pMode
    Return response
}

/// Retourne une erreur JSON et ne modifie aucune globale.
ClassMethod WriteError(pHttpCode As %Integer, pMessage As %String) [ Private ]
{
    Set %response.Status = pHttpCode_" Bad Request"
    Set response = {}
    Set response.ok = 0
    Set response.error = pMessage
    Do response.%ToJSON()
    Return
}

/// Calcule le nombre de pages a partir du nombre de noeuds et de la taille fixe de page.
ClassMethod MaxPages(pTotalRecords As %Integer) As %Integer [ Private ]
{
    If pTotalRecords=0 Return 0
    Return ((pTotalRecords-1)\..#PageSize)+1
}

}
