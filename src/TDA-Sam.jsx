import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';

const BASE = '/api/compass/v1';
const tabs = ['Overview', 'History', 'Supply', 'Warehouse', 'Alerts', 'Results'];
const encode = encodeURIComponent;
const requestId = () => 'sam-' + crypto.randomUUID();
const day = () => new Date().toISOString().slice(0, 10);

function Table({rows}) {
  if (!Array.isArray(rows) || !rows.length) return <p className="muted">No records to display.</p>;
  const keys = [...new Set(rows.flatMap(row => Object.keys(row)))];
  return <div className="table-wrap"><table><thead><tr>{keys.map(key => <th key={key}>{key}</th>)}</tr></thead><tbody>{rows.map((row, i) => <tr key={i}>{keys.map(key => <td key={key}>{row[key] == null ? '—' : typeof row[key] === 'object' ? JSON.stringify(row[key]) : String(row[key])}</td>)}</tr>)}</tbody></table></div>;
}
function Field({label, value, set, type='text', required=true, ...props}) {
  return <label>{label}<input type={type} value={value} required={required} onChange={event => set(event.target.value)} {...props}/></label>;
}
function Card({title, children, wide=false}) { return <section className={'card' + (wide ? ' wide' : '')}><h2>{title}</h2>{children}</section>; }

function App() {
  const [user,setUser]=useState('TDA'), [password,setPassword]=useState(''), [auth,setAuth]=useState(null);
  const authRef=useRef(null), refreshRef=useRef(null), sessionRef=useRef(0);
  const [tab,setTab]=useState('Overview'), [runId,setRunId]=useState(''), [message,setMessage]=useState(''), [error,setError]=useState('');
  const [orders,setOrders]=useState([]), [packages,setPackages]=useState([]), [tasks,setTasks]=useState([]), [employees,setEmployees]=useState([]), [receipts,setReceipts]=useState([]), [alerts,setAlerts]=useState([]), [game,setGame]=useState(null), [financials,setFinancials]=useState(null);
  const [stock,setStock]=useState([]);
  const [catalog,setCatalog]=useState({products:[],suppliers:[]});
  const [year,setYear]=useState(String(new Date().getFullYear())), [week,setWeek]=useState('1'), [years,setYears]=useState('3'), [history,setHistory]=useState([]);
  const [product,setProduct]=useState(''), [supplier,setSupplier]=useState(''), [quantity,setQuantity]=useState('1'), [when,setWhen]=useState(''), [needed,setNeeded]=useState(day());
  const [employee,setEmployee]=useState(''), [workDate,setWorkDate]=useState(day()), [hours,setHours]=useState('8'), [team,setTeam]=useState('1'), [priority,setPriority]=useState('RECEPTION');
  const [inventory,setInventory]=useState(''), [expiry,setExpiry]=useState(''), [asOf,setAsOf]=useState(day()), [loss,setLoss]=useState('1');
  const [tempMin,setTempMin]=useState('16'), [tempMax,setTempMax]=useState('24'), [humidityMin,setHumidityMin]=useState('40'), [humidityMax,setHumidityMax]=useState('60');
  const [from,setFrom]=useState(''), [to,setTo]=useState('');

  async function api(path, method='GET', body, token=authRef.current?.access_token, retry=true) {
    const session=sessionRef.current;
    const response=await fetch(BASE+path,{method,headers:{...(token?{Authorization:'Bearer '+token}:{}),...(body!==undefined?{'Content-Type':'application/json'}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
    const text=await response.text(); let data; try {data=JSON.parse(text);} catch {data={error:text || response.statusText};}
    if(session!==sessionRef.current) throw new Error('Session changed');
    if(response.status===401 && token && retry && authRef.current?.refresh_token) {
      if(token!==authRef.current.access_token) return api(path,method,body,authRef.current.access_token,false);
      const previous=authRef.current;
      if(!refreshRef.current) refreshRef.current=api('/refresh','POST',{grant_type:'refresh_token',refresh_token:previous.refresh_token},null,false).then(fresh=>{if(authRef.current!==previous)throw new Error('Session changed');authRef.current=fresh;setAuth(fresh);return fresh;}).finally(()=>{refreshRef.current=null;});
      const fresh=await refreshRef.current;
      return api(path,method,body,fresh.access_token,false);
    }
    if(!response.ok) throw new Error(data.error || data.message || 'HTTP '+response.status);
    return data;
  }
  async function act(fn, success) {setError('');setMessage('');try{await fn();if(success)setMessage(success);}catch(e){setError(e.message);}}
  async function login(e){e.preventDefault();await act(async()=>{const result=await api('/login','POST',{user,password},null);sessionRef.current++;authRef.current=result;setAuth(result);setPassword('');},'Signed in.');}
  async function refresh() {
    if(!runId) throw new Error('Enter a game run ID first.');
    const id=encode(runId.trim());
    const results=await Promise.allSettled([api('/game-runs/'+id),api('/game-runs/'+id+'/orders'),api('/game-runs/'+id+'/packages'),api('/game-runs/'+id+'/warehouse-tasks'),api('/game-runs/'+id+'/employees'),api('/receipts'),api('/stock-overview')]);
    const setters=[setGame,x=>setOrders(x.orders||[]),x=>setPackages(x.packages||[]),x=>setTasks(x.tasks||[]),x=>setEmployees(x.employees||[]),x=>setReceipts(x.receipts||[]),x=>setStock(x.items||[])];
    results.forEach((result,i)=>{if(result.status==='fulfilled')setters[i](result.value);});
    const failed=results.filter(result=>result.status==='rejected');if(failed.length)throw new Error(failed.map(x=>x.reason.message).join('; '));
  }
  useEffect(()=>{if(!auth)return;let active=true;async function poll(){try{const result=await api('/alerts');if(active && result.alerts?.length)setAlerts(current=>[...result.alerts,...current]);}catch(e){if(active)setError('Alert polling: '+e.message);}}poll();const timer=setInterval(poll,15000);return()=>{active=false;clearInterval(timer);};},[auth]);
  useEffect(()=>{if(!auth)return;let active=true;api('/catalog').then(result=>{if(active)setCatalog(result);}).catch(e=>{if(active)setError('Catalog: '+e.message);});return()=>{active=false;};},[auth]);
  async function loadHistory(e){e.preventDefault();await act(async()=>{const result=await Promise.allSettled(Array.from({length:Number(years)},(_,i)=>api('/history/'+(Number(year)-i)+'/'+encode(week))));setHistory(result.map((x,i)=>x.status==='fulfilled'?x.value:{year:Number(year)-i,error:x.reason.message}));});}
  async function forecast(e){e.preventDefault();await act(async()=>{await api('/forecasts','POST',{lines:[{productId:product,quantity:Number(quantity),unit:'EACH',neededBy:needed}]});},'Forecast saved.');}
  async function supply(e){e.preventDefault();await act(async()=>{if(!runId)throw new Error('Enter a game run ID first.');await api('/game-runs/'+encode(runId)+'/supplier-orders','POST',{requestId:requestId(),productId:product,supplierId:supplier,quantity:Number(quantity),unit:'EACH',scheduledAt:when.replace('T',' ')+':00'});},'Supplier order scheduled.');}
  async function setShift(e){e.preventDefault();await act(async()=>{await api('/game-runs/'+encode(runId)+'/employees/'+encode(employee)+'/shifts/'+encode(workDate),'PUT',{plannedHours:Number(hours)});},'Working hours saved.');}
  async function saveTeamPriority(e){e.preventDefault();await act(async()=>{await api('/game-runs/'+encode(runId)+'/team-priorities/'+encode(team),'PUT',{priority});},'Team priority saved.');}
  async function updateExpiry(e){e.preventDefault();await act(async()=>{await api('/inventory/'+encode(inventory)+'/expiration','PUT',{asOf,expirationDate:expiry,...(runId?{runId}:{})});},'Expiration date updated.');}
  async function recordLoss(e){e.preventDefault();await act(async()=>{if(!runId)throw new Error('Enter a game run ID first.');await api('/inventory/'+encode(inventory)+'/expiration-loss','POST',{requestId:requestId(),runId,asOf,quantity:Number(loss)});},'Expiration loss recorded.');}
  async function savePolicy(e){e.preventDefault();await act(async()=>{await api('/environment-policies/'+encode(product),'PUT',{temperatureMin:Number(tempMin),temperatureMax:Number(tempMax),humidityMin:Number(humidityMin),humidityMax:Number(humidityMax)});},'Environmental limits saved.');}
  async function loadFinance(){await act(async()=>{const params=new URLSearchParams();if(from)params.set('fromDate',from);if(to)params.set('toDate',to);setFinancials(await api('/game-runs/'+encode(runId)+'/financials'+(params.size?'?'+params:'')));});}
  function signOut(){sessionRef.current++;authRef.current=null;setAuth(null);setAlerts([]);setRunId('');setGame(null);setOrders([]);setPackages([]);setTasks([]);setEmployees([]);setReceipts([]);setStock([]);setCatalog({products:[],suppliers:[]});setFinancials(null);setHistory([]);setMessage('');setError('');}
  const score=orders.reduce((sum,order)=>{const due=order.event?.requestedDeliveryStep, pickup=order.pickupStep;if(due==null||pickup==null)return sum;return sum+(pickup<due?3:pickup<=2*due?1:0);},0);

  if(!auth)return <main className="shell"><div className="login card"><div className="eyebrow">Holiday Rush · Supply Chain</div><h1>Welcome, Sam.</h1><p className="muted">Sign in to your warehouse workspace.</p>{error&&<div className="notice error" role="alert">{error}</div>}<form onSubmit={login}><Field label="User" value={user} set={setUser}/><Field label="Password" value={password} set={setPassword} type="password"/><button>Sign in</button></form></div></main>;
  return <main className="shell"><datalist id="product-options">{catalog.products.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</datalist><datalist id="supplier-options">{catalog.suppliers.filter(item=>item.productId===product).map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</datalist><header className="header"><div><div className="eyebrow">Holiday Rush · Supply Chain</div><h1>Sam's warehouse</h1><div className="muted">Monitor the floor. Keep the holidays moving.</div></div><div className="top-actions"><span className="tag">{user}</span><button className="ghost" onClick={signOut}>Sign out</button></div></header>
    <div className="bar"><Field label="Game run ID" value={runId} set={setRunId} placeholder="Paste the run ID from the game engine"/><button onClick={()=>act(refresh,'Warehouse refreshed.')}>Refresh warehouse</button></div>
    <nav className="tabs" aria-label="Workspace sections">{tabs.map(item=><button key={item} className={tab===item?'active':''} onClick={()=>setTab(item)}>{item}{item==='Alerts'&&alerts.length?' ('+alerts.length+')':''}</button>)}</nav>
    {error&&<div className="notice error" role="alert">{error}</div>}{message&&<div className="notice" role="status">{message}</div>}
    {tab==='Overview'&&<div className="grid"><Card title="Game"><div className="metric">{game?.simulatedNow||'—'}</div><p className="muted">{game?.active?'Game running':'Enter a run ID and refresh to load its status.'}</p></Card><Card title="Orders"><div className="metric">{orders.length}</div><p className="muted">Orders in this game</p></Card><Card title="Packages"><div className="metric">{packages.length}</div><p className="muted">Tracked packages</p></Card><Card title="Recent alerts" wide><Table rows={alerts.slice(0,5)}/></Card><Card title="Available warehouse stock" wide><p className="muted">Eligible A/B stock minus global sold and undelivered reservations; a negative balance signals a shortage.</p><Table rows={stock}/></Card><Card title="Recent orders" wide><Table rows={orders}/></Card><Card title="Packages" wide><Table rows={packages}/></Card></div>}
    {tab==='History'&&<div className="grid"><Card title="Compare weekly history" wide><form className="fields" onSubmit={loadHistory}><Field label="ISO year" type="number" value={year} set={setYear} min="1" max="9999"/><Field label="ISO week" type="number" value={week} set={setWeek} min="1" max="53"/><Field label="Years to compare" type="number" value={years} set={setYears} min="1" max="6"/><button>Compare</button></form><p className="muted">Synthetic history is separate from operational stock.</p></Card>{history.map((item,i)=><Card key={i} title={String(item.year)+' · week '+week}><p>{item.error||((item.orderCount??'—')+' orders')}</p><Table rows={item.ranking}/></Card>)}</div>}
    {tab==='Supply'&&<div className="grid"><Card title="Plan demand" wide><form className="fields" onSubmit={forecast}><Field label="Product ID" value={product} set={setProduct} list="product-options"/><Field label="Quantity" type="number" min="1" value={quantity} set={setQuantity}/><Field label="Needed by" type="date" value={needed} set={setNeeded}/><button>Save forecast</button></form></Card><Card title="Schedule a supplier order" wide><form className="fields" onSubmit={supply}><Field label="Product ID" value={product} set={setProduct} list="product-options"/><Field label="Supplier ID" value={supplier} set={setSupplier} list="supplier-options"/><Field label="Quantity" type="number" min="1" value={quantity} set={setQuantity}/><Field label="Simulated order time" type="datetime-local" value={when} set={setWhen}/><button>Schedule order</button></form><p className="muted">A running game engine dispatches the order at its scheduled simulated time.</p></Card><Card title="Receipts" wide><Table rows={receipts}/></Card></div>}
    {tab==='Warehouse'&&<div className="grid"><Card title="Employees" wide><Table rows={employees}/></Card><Card title="Warehouse tasks" wide><Table rows={tasks}/></Card><Card title="Plan employee hours"><form className="fields" onSubmit={setShift}><Field label="Employee ID" value={employee} set={setEmployee}/><Field label="Work date" type="date" value={workDate} set={setWorkDate}/><Field label="Hours" type="number" min="8" max="10" step="0.5" value={hours} set={setHours}/><button>Save hours</button></form></Card><Card title="Team priority"><form className="fields" onSubmit={saveTeamPriority}><label>Team<select value={team} onChange={e=>setTeam(e.target.value)}><option>1</option><option>2</option></select></label><label>Priority<select value={priority} onChange={e=>setPriority(e.target.value)}><option value="RECEPTION">Reception</option><option value="PREPARATION">Preparation</option></select></label><button>Save priority</button></form></Card></div>}
    {tab==='Alerts'&&<div className="grid"><Card title="Alerts received in this session" wide><p className="muted">The API marks alerts as communicated when retrieved; records remain in IRIS. This view keeps the received alerts until sign-out or page reload.</p><Table rows={alerts}/></Card><Card title="Correct expiration date"><form className="fields" onSubmit={updateExpiry}><Field label="Inventory ID" value={inventory} set={setInventory}/><Field label="Simulated date" type="date" value={asOf} set={setAsOf}/><Field label="New expiration date" type="date" value={expiry} set={setExpiry}/><button>Update date</button></form></Card><Card title="Confirm expiration loss"><form className="fields" onSubmit={recordLoss}><Field label="Inventory ID" value={inventory} set={setInventory}/><Field label="Simulated date" type="date" value={asOf} set={setAsOf}/><Field label="Quantity lost" type="number" min="1" value={loss} set={setLoss}/><button>Record loss</button></form></Card><Card title="Environmental limits" wide><p className="muted">Sam's limits apply to an article, not to manufacturer data.</p><form className="fields" onSubmit={savePolicy}><Field label="Product ID" value={product} set={setProduct} list="product-options"/><Field label="Minimum °C" type="number" step="0.01" value={tempMin} set={setTempMin}/><Field label="Maximum °C" type="number" step="0.01" value={tempMax} set={setTempMax}/><Field label="Minimum humidity %" type="number" step="0.01" value={humidityMin} set={setHumidityMin}/><Field label="Maximum humidity %" type="number" step="0.01" value={humidityMax} set={setHumidityMax}/><button>Save limits</button></form></Card></div>}
    {tab==='Results'&&<div className="grid"><Card title="Profitability" wide><div className="fields"><Field label="From" type="date" value={from} set={setFrom} required={false}/><Field label="To" type="date" value={to} set={setTo} required={false}/><button onClick={loadFinance}>Load results</button></div>{financials&&<><p className={financials.complete?'notice':'notice error'}>{financials.complete?'Complete report':'Incomplete: '+financials.incompleteReasons.join('; ')}</p><Table rows={[financials.totals]}/><h2>Packages</h2><Table rows={financials.packages}/><h2>Employees</h2><Table rows={financials.employees}/></>}</Card><Card title="Game orders and score" wide><div className="metric">{score} / {orders.length*3}</div><p className="muted">Based on recorded pickup times. Historical scoring-only confirmations do not prove physical shipment.</p><Table rows={orders}/></Card></div>}
  </main>;
}

createRoot(document.getElementById('root')).render(<App/>);
