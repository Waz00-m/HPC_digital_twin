
import {warehouseCount} from './warehouse-seed.mjs';
import {setIcon} from './industrial-icons.mjs';
function node(tag,text='') {
  const element=document.createElement(tag);
  element.textContent=text;
  return element;
}
export function createScenarioPanel(host,{warehouseLimit=warehouseCount,onResult,onWarehouseChange,onOpenWarehouse}) {
  const form=node('form'), warehouse=node('select'), preset=node('select'), run=node('button');
  form.className='hud-scenario-form';
  for(const control of [warehouse,preset]) control.className='select';
  for(let n=1;n<=warehouseLimit;n++) warehouse.add(new Option('Warehouse '+n,n));
  for(const [name,value] of [['Steady demand','steady'],['Demand surge','surge'],['Delayed replenishment','delay']]) {
    preset.add(new Option(name,value));
  }
  for(const [label,control] of [['Warehouse',warehouse],['Scenario',preset]]) {
    const field=node('label',label);
    control.setAttribute('aria-label',label);
    field.append(control);
    form.append(field);
  }
  run.className='btn btn-primary';
  setIcon(run,'play','Run scenario');
  form.append(run);
  const status=node('p'), results=node('section'), summary=node('p'), actions=node('div');
  status.setAttribute('role','status');
  results.className='hud-scenario-results'; results.hidden=true;
  actions.className='hud-scenario-actions';
  const toggle=node('button'), open=node('button');
  for(const button of [toggle,open]) {button.className='btn';button.type='button';}
  setIcon(open,'open','Open warehouse');
  actions.append(toggle,open);
  results.append(summary,actions);
  host.replaceChildren(form,status,results);
  let pending,result,visible=false;
  function project(value) {
    visible=value;
    setIcon(toggle,'layers',value?'Show current inventory':'Show projection');
    toggle.setAttribute('aria-pressed',String(value));
    onResult(value?result:null);
  }
  function clear() {
    pending?.abort();
    pending=null;result=null;results.hidden=true;run.disabled=false;
    status.classList.remove('sr-only');status.textContent='';
    if(visible) project(false);
  }
  warehouse.addEventListener('change',()=>{clear();onWarehouseChange(Number(warehouse.value));});
  preset.addEventListener('change',clear);
  toggle.addEventListener('click',()=>project(!visible));
  open.addEventListener('click',()=>onOpenWarehouse(Number(warehouse.value)));
  form.addEventListener('submit',async event=>{
    event.preventDefault();
    clear();
    const request=new AbortController();
    pending=request;run.disabled=true;status.textContent='Running scenario…';
    try {
      const response=await fetch('/api/industrial/scenario',{
        method:'POST',headers:{'Content-Type':'application/json'},signal:request.signal,
        body:JSON.stringify({warehouseLimit,warehouseNumber:Number(warehouse.value),preset:preset.value}),
      });
      const data=await response.json();
      if(!response.ok) throw Error(data.error||'Scenario unavailable.');
      if(pending!==request) return;
      result=data;
      summary.textContent=data.horizonMinutes/60+'-hour projection · '+data.atRiskBins+' bins at risk · '+data.pendingJobs+' pending jobs';
      status.classList.add('sr-only');
      status.textContent='Projection ready.';
      results.hidden=false;project(true);
    } catch(error) {
      if(pending===request) status.textContent=error.message;
    } finally {
      if(pending===request) {pending=null;run.disabled=false;}
    }
  });
  return {setWarehouse(number) {
    warehouse.disabled=number!=null;open.hidden=number!=null;
    if(number!=null&&Number(warehouse.value)!==number) {clear();warehouse.value=number;}
  }};
}
