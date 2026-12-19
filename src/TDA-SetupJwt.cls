/// Installation rejouable de la configuration de test JWT du projet.
Class TDA.SetupJwt Extends %RegisteredObject
{

ClassMethod Run() As %String
{
    Set original=$Namespace, result="TDA_SETUP_OK"
    Try {
        Set $Namespace="%SYS"
        Set app="/api/compass/v1", resource="TDA_API"
        Set sc=##class(Security.System).Get("SYSTEM",.system)
        If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)

        If ##class(Security.Resources).Exists(resource) {
            Set sc=##class(Security.Resources).Get(resource,.res)
            If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            If ($Get(res("PublicPermission"))'="") && ($Get(res("PublicPermission"))'="0") {
                Set result="TDA_SETUP_ERROR: La ressource TDA_API possede des droits publics; configuration inchangee."
            }
        }

        If result="TDA_SETUP_OK",##class(Security.Applications).Exists(app) {
            Set sc=##class(Security.Applications).Get(app,.existing)
            If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            If (existing("NameSpace")'="SC")!(existing("DispatchClass")'="TDA.JwtProbe")!(existing("Resource")'=resource)!(existing("JWTAuthEnabled")'=1)!(existing("AutheEnabled")'=32)!(existing("CSPZENEnabled")'=1) {
                Set result="TDA_SETUP_ERROR: L'application REST existe avec une configuration differente; elle n'a pas ete modifiee."
            }
        }

        If result="TDA_SETUP_OK" {
            If '##class(Security.Resources).Exists(resource) {
                Set sc=##class(Security.Resources).Create(resource,"Acces API Compass","")
                If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            }
            Set configResource="TDA_CONFIG", configRole="TDA_CONFIG_DEV"
            If ##class(Security.Resources).Exists(configResource) {
                Set sc=##class(Security.Resources).Get(configResource,.configProps)
                If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
                If ($Get(configProps("PublicPermission"))'="") && ($Get(configProps("PublicPermission"))'="0") {
                    Set result="TDA_SETUP_ERROR: TDA_CONFIG has public permissions; configuration unchanged."
                }
            } Else {
                Set sc=##class(Security.Resources).Create(configResource,"Developer scenario configuration","")
                If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            }
            If result="TDA_SETUP_OK" {
                If ##class(Security.Roles).Exists(configRole) {
                    Set sc=##class(Security.Roles).Get(configRole,.roleProps)
                    If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
                    If ($Get(roleProps("Resources"))'="TDA_CONFIG:U") || ($Get(roleProps("GrantedRoles"))'="") {
                        Set result="TDA_SETUP_ERROR: TDA_CONFIG_DEV differs from expected; role unchanged."
                    }
                } Else {
                    Set sc=##class(Security.Roles).Create(configRole,"Developer scenario configuration","TDA_CONFIG:U","")
                    If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
                }
            }
        }
        If result="TDA_SETUP_OK" {
            If $Get(system("JWTIssuer"))="" {
                Set changes("JWTIssuer")="TDA-Compass"
                Set sc=##class(Security.System).Modify("SYSTEM",.changes)
                If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            }
            If '##class(Security.Applications).Exists(app) {
                Set props("NameSpace")="SC",props("DispatchClass")="TDA.JwtProbe"
                Set props("AutheEnabled")=32,props("JWTAuthEnabled")=1
                Set props("JWTAccessTokenTimeout")=900,props("JWTRefreshTokenTimeout")=86400
                Set props("Resource")=resource,props("CSPZENEnabled")=1
                Set sc=##class(Security.Applications).Create(app,.props)
                If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            }
        }
    } Catch ex {
        Set result="TDA_SETUP_ERROR: "_ex.DisplayString()
    }
    Set $Namespace=original
    Quit result
}
}
