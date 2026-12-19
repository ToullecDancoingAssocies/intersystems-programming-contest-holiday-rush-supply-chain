/// Test-only empty production; never start in SC while SCO is running.
Class TDA.ImportEmptyTestProduction Extends Ens.Production
{
XData ProductionDefinition
{
<Production Name="TDA.ImportEmptyTestProduction" TestingEnabled="true" LogGeneralTraceEvents="false">
  <ActorPoolSize>1</ActorPoolSize>
</Production>
}
}
