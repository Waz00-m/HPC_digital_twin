const $ = id => document.getElementById(id);

const tasks=[{name:'Preheat',slots:5,kw:160,color:'#f3a267'},{name:'Milling',slots:3,kw:50,color:'#88addc'},{name:'Rolling',slots:8,kw:100,color:'#2e73d2'},{name:'Finishing',slots:3,kw:35,color:'#adc7d7'}];
let selectedSchedule='aware';
const money=v=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0}).format(v);
function taskCost(task,start,rate,peak){let cost=0;for(let k=start;k<start+task.slots;k++)cost+=task.kw*.25*rate*(k>=peak[0]*4&&k<peak[1]*4?2.2:1);return cost;}
function solveSchedule(rate,peak){
  const cache=new Map();
  function best(i,earliest){if(i===tasks.length)return {cost:0,starts:[]};const key=i+':'+earliest;if(cache.has(key))return cache.get(key);let result={cost:Infinity,starts:[]};const remaining=tasks.slice(i).reduce((n,t)=>n+t.slots,0);
    for(let start=earliest;start<=32-remaining;start++){const tail=best(i+1,start+tasks[i].slots),cost=taskCost(tasks[i],start,rate,peak)+tail.cost;if(cost<result.cost-1e-8)result={cost,starts:[start,...tail.starts]};}cache.set(key,result);return result;
  }return best(0,0);
}
function updateSchedule(){
  const rate=Number($('tariff').value),peak=$('peak-window').value.split(',').map(Number);const baseStarts=[0,5,8,16];
  const traditional={starts:baseStarts,cost:tasks.reduce((c,t,i)=>c+taskCost(t,baseStarts[i],rate,peak),0)};const aware=solveSchedule(rate,peak);
  const renderRow=(label,schedule,type)=>`<div class="gantt-row ${selectedSchedule!==type?'dimmed':''}"><span>${label}</span><div class="gantt-track"><div class="gantt-peak" style="left:${peak[0]/8*100}%;width:${(peak[1]-peak[0])/8*100}%"></div>${tasks.map((t,i)=>`<div class="gantt-bar" style="--bar:${t.color};left:${schedule.starts[i]/32*100}%;width:${t.slots/32*100}%" title="${t.name}: hour ${schedule.starts[i]/4}–${(schedule.starts[i]+t.slots)/4}, ${t.kw} kW">${t.name}</div>`).join('')}</div></div>`;
  $('gantt').innerHTML=renderRow('Traditional',traditional,'traditional')+renderRow('Energy-aware',aware,'aware')+'<div class="chart-axis">'+Array.from({length:9},(_,i)=>`<span>${i}${i===8?' h':''}</span>`).join('')+'</div>';
  $('gantt').setAttribute('aria-label',`Traditional cost ${money(traditional.cost)}. Energy-aware cost ${money(aware.cost)}. Peak electricity tariff between hours ${peak.join(' and ')}.`);
  $('schedule-cost').textContent=money(selectedSchedule==='aware'?aware.cost:traditional.cost);$('cost-title').textContent=selectedSchedule==='aware'?'ENERGY-AWARE COST':'TRADITIONAL COST';
  $('baseline-cost').textContent=selectedSchedule==='aware'?`Traditional: ${money(traditional.cost)}`:`Energy-aware: ${money(aware.cost)}`;
  $('savings').textContent=`−${Math.round((traditional.cost-aware.cost)/traditional.cost*100)}%`;$('rate-label').textContent=`₹${rate.toFixed(2)} / kWh`;
  document.querySelectorAll('[data-schedule]').forEach(b=>{b.classList.toggle('active',b.dataset.schedule===selectedSchedule);b.setAttribute('aria-pressed',String(b.dataset.schedule===selectedSchedule));});
}
document.querySelectorAll('[data-schedule]').forEach(b=>b.onclick=()=>{selectedSchedule=b.dataset.schedule;updateSchedule();});$('peak-window').onchange=updateSchedule;$('tariff').oninput=updateSchedule;updateSchedule();
// Back navigation can restore native form values after initial script execution.
// Reconcile the chart with those restored controls before the next frame.
addEventListener('pageshow',()=>requestAnimationFrame(updateSchedule));
