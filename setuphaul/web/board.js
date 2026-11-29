'use strict';
const $ = id => document.getElementById(id);
const make = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const add = (parent, ...nodes) => parent.append(...nodes);
const button = (label, handler, className) => {
  const b = make('button', label, className);
  b.type = 'button';
  b.addEventListener('click', handler);
  return b;
};
const partyViews = {
  All: ['Operations overview','One shipment record connects all five parties.'],
  Driver: ['Driver Kanban','Clarifications, available windows and confirmed instructions.'],
  Dispatcher: ['Dispatcher / carrier Kanban','Vehicle assignment, revised plans and exception follow-up.'],
  Operations: ['SetuHaul operations Kanban','Allocate queued requests and own escalations.'],
  Warehouse: ['Warehouse planner Kanban','Review feasible arrivals, booked windows and blocked capacity.'],
  Consignee: ['Consignee / customer Kanban','Track reliable arrival updates and exceptions awaiting review.']
};
const roles = {
  new: ['Driver','Awaiting report'], clarify: ['Driver','Reply required'],
  offered: ['Driver','Choose a window'], queued: ['Operations','Allocate batch'],
  retry: ['Driver','Review alternatives'], confirmed: ['Warehouse','Dock plan ready'],
  escalated: ['Operations','Human review']
};
const maps = {
  All: {'Reported':['new','clarify'],'Options':['offered','retry'],'Requested':['queued'],'Confirmed':['confirmed'],'Escalated':['escalated']},
  Driver: {'To report':['new'],'Clarify':['clarify'],'Choose':['offered','retry'],'Await outcome':['queued'],'Confirmed':['confirmed'],'Human review':['escalated']},
  Dispatcher: {'Monitor':['new'],'Support driver':['clarify'],'Plan pending':['offered','retry','queued'],'Revised plan':['confirmed'],'Takeover':['escalated']},
  Operations: {'Inbox':['new','clarify'],'Options out':['offered','retry'],'Allocate':['queued'],'Resolved':['confirmed'],'Escalated':['escalated']},
  Warehouse: {'Monitor':['new','clarify'],'Windows offered':['offered','retry'],'Validate capacity':['queued'],'Dock plan':['confirmed'],'Review exception':['escalated']},
  Consignee: {'Arrival pending':['new','clarify','offered','retry','queued'],'Update ready':['confirmed'],'Update recorded':[],'Review pending':['escalated']}
};
const replayMode = document.body.dataset.mode === 'replay' || new URLSearchParams(location.search).has('replay');
let phase = 0, steps, snapshot, view = 'All', selected = 'DEMO-101', busy = false, pendingRequest;
const showNotice = message => { $('notice').textContent = message || ''; };
const message = result => Array.isArray(result) ? result.map(v => v.message).join(' ') || 'No requests queued.' : result.message;
const hhmm = m => m == null ? '—' : [Math.floor(m / 60),m % 60].map(x => String(x).padStart(2,'0')).join(':');

async function send(action, payload = {}) {
  if (busy) return;
  busy = true;
  render();
  const signature = JSON.stringify([action,payload]);
  const key = pendingRequest?.signature === signature ? pendingRequest.key : crypto.randomUUID();
  pendingRequest = {signature,key};
  try {
    const response = await fetch('/api/' + action,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...payload,key})});
    const result = await response.json();
    if (response.ok || response.status < 500) pendingRequest = undefined;
    showNotice(message(result));
    await refresh();
  } catch (error) {
    showNotice('Connection interrupted. Retry the same action to reuse its message key.');
  } finally {
    busy = false;
    render();
  }
}
async function refresh() {
  const response = await fetch('/api/board',{cache:'no-store'});
  if (!response.ok) throw new Error('Board unavailable');
  snapshot = await response.json();
}
function step(delta) {
  phase = Math.max(0, Math.min(steps.length - 1,phase + delta));
  const frame = steps[phase];
  snapshot = frame.board;
  if (frame.input?.shipment) selected = frame.input.shipment;
  showNotice(frame.result ? message(frame.result) : '');
  render();
}
function render() {
  $('title').textContent = partyViews[view][0];
  $('subtitle').textContent = partyViews[view][1];
  $('views').replaceChildren(...Object.keys(partyViews).map(v => {
    const label = v === 'All' ? 'All parties' : v === 'Dispatcher' ? 'Dispatcher / carrier' : v;
    const b = button('', () => { view = v; render(); });
    b.setAttribute('aria-pressed', v === view);
    add(b,make('span',v === 'All' ? '∷' : v[0]),document.createTextNode(label));
    return b;
  }));
  const facility = $('facility').value;
  const cards = snapshot.cards.filter(c => !facility || c.destination === facility);
  const count = (...states) => cards.filter(c => states.includes(c.state)).length;
  $('metrics').replaceChildren(...[['In workflow',cards.length],['Queued',count('queued')],
    ['Confirmed / fixed',count('confirmed')],['Escalated',count('escalated')]].map(([name,total]) => {
    const panel = make('div', name, name === 'Escalated' ? 'metric alert' : 'metric');
    panel.prepend(make('strong',total));
    return panel;
  }));
  const columns = Object.entries(maps[view]).map(([name,states]) => {
    const records = cards.filter(c => {
      if (view === 'Consignee' && c.state === 'confirmed') return c.delivered ? name === 'Update recorded' : name === 'Update ready';
      return states.includes(c.state);
    });
    const col = make('div',undefined,'column' + (/escalat|review pending|takeover/i.test(name) ? ' alert' : ''));
    const heading = make('h3',name);
    add(heading,make('span',records.length,'count'));
    add(col,heading);
    if (!records.length) add(col,make('p','No shipments','empty'));
    for (const c of records) {
      const card = button('',() => { selected = c.shipment; render(); },'card');
      card.setAttribute('aria-pressed',selected === c.shipment);
      add(card,make('span',`Priority ${c.priority}`,'badge'+(c.priority === 1?' high':'')),
        make('strong',c.shipment),make('span',c.kind+' · '+c.destination.split(' ')[0],'meta'),
        make('span',roles[c.state][0]+' · '+roles[c.state][1],'role'));
      add(col,card);
    }
    return col;
  });
  $('board').replaceChildren(...columns);
  const c = cards.find(x => x.shipment === selected) || cards[0];
  if (c) renderDetail(c);
  else $('details').replaceChildren(make('p','Select a facility with shipments.'));
  $('main-action').textContent = replayMode ? (phase === steps.length - 1 ? 'Restart scenario' : 'Next step') : 'Run allocation';
  $('main-action').disabled = busy || (!replayMode && !snapshot.cards.some(x => x.state === 'queued'));
  if (replayMode) {
    $('replay').hidden = false;
    const frame = steps[phase];
    const title = make('strong',`Step ${phase} of ${steps.length-1} · ${frame.title}`);
    const back = button('Previous step',()=>step(-1));
    back.disabled = phase === 0;
    const reset = button('Reset replay',()=>{selected='DEMO-101';step(-phase);});
    const input = frame.input?.text ? make('p','Driver message: '+frame.input.text) : make('p',phase === 0 ? 'Use Next step to see the recorded workflow.' : '');
    $('replay').replaceChildren(title,input,back,reset);
  }
}
function renderDetail(c) {
  const panel = $('details');
  const own = roles[c.state][0];
  const heading = make('h2',c.shipment);
  const facts = make('div',undefined,'facts');
  for (const [name,value] of [['Driver',c.driver],['ETA · IST',c.eta_label],
    ['Current appointment',c.current_slot || '—'],['Latest finish',hhmm(c.leave_by)]]) {
    const box = make('span');
    add(box,make('b',name),document.createTextNode(value));
    add(facts,box);
  }
  panel.replaceChildren(heading,make('p',c.destination+' · '+own+' owns the next step','summary'),facts);
  if (c.confidence) add(panel,make('p',c.confidence,'summary'));
  if (c.outcome) add(panel,make('p',c.outcome,'outcome'+(c.packet?' alert':'')));
  for (const o of c.options || []) {
    const label = `${o.dock} · ${o.start}–${o.end} IST`;
    if (!replayMode && (view === 'All' || view === 'Driver')) {
      const b = button('Request '+label,()=>send('request',{shipment:c.shipment,offer:o.id}));
      b.disabled = busy;
      add(panel,b);
    } else add(panel,make('p',label,'summary'));
  }
  if (!replayMode && !busy) {
    if (['offered','retry'].includes(c.state) && ['All','Driver','Warehouse'].includes(view))
      add(panel,button('Refresh windows',()=>send('refresh',{shipment:c.shipment})));
    if (c.state === 'queued' && ['All','Driver','Dispatcher'].includes(view))
      add(panel,button('Withdraw request',()=>send('cancel',{shipment:c.shipment})));
    if (c.packet && !c.acknowledged && ['All','Operations'].includes(view))
      add(panel,button('Acknowledge handoff',()=>send('acknowledge',{shipment:c.shipment})));
    if (c.state === 'confirmed' && c.booked_slot && !c.delivered && !c.booked_slot.startsWith('LIVE') && ['All','Consignee'].includes(view))
      add(panel,button('Record simulated update',()=>send('deliver',{shipment:c.shipment})));
    if (['All','Driver'].includes(view) && ['new','clarify','offered','retry'].includes(c.state)) {
      const form = make('form');
      const label = make('label','Driver message');
      label.htmlFor = 'chat';
      const text = make('textarea');
      text.id = 'chat'; text.rows = 2; text.maxLength = 500; text.required = true;
      text.placeholder = 'ETA 17:10. Anything after 17:30?';
      const submit = make('button','Send message','primary');
      submit.type = 'submit';
      add(form,label,text,submit);
      form.addEventListener('submit',e=>{e.preventDefault();send('chat',{driver:c.driver,shipment:c.shipment,text:text.value});});
      add(panel,form);
    }
  }
  if (c.packet) {
    const d = make('details');
    d.open = true;
    const packet = make('div',undefined,'packet');
    for (const [key,value] of Object.entries(c.packet)) {
      if (key === 'rejected_options') {
        const rejected = make('details');
        add(rejected,make('summary','Slot rejection reasons'));
        for (const [name,why] of Object.entries(value)) add(rejected,make('p',name+' · '+why));
        add(packet,rejected);
      } else add(packet,make('p',key.replaceAll('_',' ')+' · '+(value ?? '—')));
    }
    add(d,make('summary',c.acknowledged?'Human handoff acknowledged':'Human handoff'),packet);
    add(panel,d);
  }
  const events = snapshot.history.filter(h=>h.shipment===c.shipment);
  if (events.length) {
    const d = make('details');
    const timeline = make('ol',undefined,'journey');
    for (const h of events.slice().reverse()) {
      const li = make('li',h.detail);
      li.prepend(make('b',h.party));
      add(timeline,li);
    }
    add(d,make('summary','Cross-party timeline'),timeline);
    add(panel,d);
  }
}
async function init() {
  if (replayMode) {
    const response = await fetch('replay.json');
    if (!response.ok) throw new Error('Replay unavailable');
    steps = await response.json();
    snapshot = steps[0].board;
    $('mode').textContent = 'Recorded SQLite scenario · use Next step to follow the handoffs';
    if (document.body.dataset.mode === 'replay') {
      for (const [label,path] of [['Submission guide','SetuHaul_Submission.pdf'],['Download full project','SetuHaul_Project.zip']]) {
        const link = make('a',label); link.href = path; add($('footer'),link);
      }
    }
  } else {
    await refresh();
    $('mode').textContent = 'Local SQLite prototype · role views share one operational record';
    const link = make('a','Open scripted walkthrough'); link.href = '?replay=1'; add($('footer'),link);
  }
  for (const name of new Set(snapshot.cards.map(c=>c.destination))) {
    const option = make('option',name); option.value = name; add($('facility'),option);
  }
  $('facility').addEventListener('change',render);
  $('main-action').addEventListener('click',()=>replayMode ? step(phase === steps.length-1 ? -phase : 1) : send('process'));
  render();
}
init().catch(error=>showNotice(error.message));
