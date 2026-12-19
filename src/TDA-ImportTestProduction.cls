/// Isolated test production. Do not start in SC while the SCO production is running.
Class TDA.ImportTestProduction Extends Ens.Production
{
XData ProductionDefinition
{
<Production Name="TDA.ImportTestProduction" TestingEnabled="true" LogGeneralTraceEvents="false">
  <ActorPoolSize>1</ActorPoolSize>
  <Item Name="TDA.ImportService" Category="TDA" ClassName="TDA.ImportBusinessService" PoolSize="0" Enabled="true" Foreground="false" InactivityTimeout="0"/>
  <Item Name="TDA.ImportOperation" Category="TDA" ClassName="TDA.ImportOperation" PoolSize="1" Enabled="true" Foreground="false" InactivityTimeout="0"/>
</Production>
}
}
