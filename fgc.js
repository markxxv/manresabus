/* Official FGC GTFS timetable, refreshed by .github/workflows/fgc.yml. */
const FGC_ZONE = 'Europe/Madrid';
const FGC_CLOCK = new Intl.DateTimeFormat('en-GB', {timeZone:FGC_ZONE,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
function fgcLocal(now) {
  const p = Object.fromEntries(FGC_CLOCK.formatToParts(now).map(({type,value})=>[type,value]));
  return {date:p.year+'-'+p.month+'-'+p.day, wall:Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute,+p.second)/1000};
}
function fgcDay(date) { return Date.parse(date+'T00:00:00Z')/1000; }
function fgcShift(date,n) {return new Date((fgcDay(date)+n*86400)*1000).toISOString().slice(0,10);}
function fgcTime(seconds) {return String(Math.floor(seconds/3600)%24).padStart(2,'0')+':'+String(Math.floor(seconds/60)%60).padStart(2,'0');}
function fgcPosition(stops,seconds) {
  const end=stops.length-1;
  if(seconds<stops[0][2]) return {progress:0,label:'Awaiting departure',next:0};
  if(seconds>=stops[end][1]) return {progress:1,label:'Scheduled arrival reached',next:end};
  for(let i=0;i<end;i++){
    const current=stops[i],next=stops[i+1];
    if(seconds<current[2]) return {progress:i/end,label:'At '+current[0]+' · est.',next:i};
    if(seconds<next[1]){
      const fraction=Math.max(0,Math.min(1,(seconds-current[2])/Math.max(1,next[1]-current[2])));
      return {progress:(i+fraction)/end,label:'Approaching '+next[0]+' · est.',next:i+1};
    }
  }
  return {progress:1,label:'Scheduled arrival reached',next:end};
}
function fgcApp(provider='fgc'){
  const renfe=provider==='renfe';
  const file=renfe?'renfe-timetable.json':'fgc-timetable.json';
  const storage='manresabus.'+provider+'.v1';
  let timer,refreshTimer;
  function valid(data){return data?.version===1 && Array.isArray(data.trips) && data.days && typeof data.generatedAt==='string';}
  async function get(url){
    const c=new AbortController(),t=setTimeout(()=>c.abort(),12000);
    try{const response=await fetch(url,{cache:'no-store',signal:c.signal});if(!response.ok)throw Error('HTTP '+response.status);const data=await response.json();if(!valid(data))throw Error('Invalid timetable');return data;}finally{clearTimeout(t);}
  }
  return {
    operator:renfe?'Renfe':'FGC',officialUrl:renfe?'https://rodalies.gencat.cat/en/horaris/':'https://www.fgc.cat/en/lines-and-schedule/',
    direction:'manresa-barcelona',selectedDate:'',now:new Date(),data:null,loading:false,error:false,started:false,opened:null,expanded:false,showPast:false,
    init(){
      try{const cached=JSON.parse(localStorage.getItem(storage)||'null');if(valid(cached))this.data=cached;}catch{}
      timer=setInterval(()=>{this.now=new Date();},1000);
      refreshTimer=setInterval(()=>{if(this.started)this.load();},15*60*1000);
    },
    destroy(){clearInterval(timer);clearInterval(refreshTimer);},
    ensure(){if(!this.started){this.started=true;this.load();}},
    async load(){
      if(this.loading)return;
      this.loading=true;this.error=false;
      try{
        const results=await Promise.allSettled([
          get('./'+file),
          get('https://raw.githubusercontent.com/markxxv/manresabus/main/'+file)
        ]);
        const candidates=results.filter(r=>r.status==='fulfilled').map(r=>r.value);
        if(this.data)candidates.push(this.data);
        candidates.sort((a,b)=>b.generatedAt.localeCompare(a.generatedAt));
        if(candidates.length){this.data=candidates[0];try{localStorage.setItem(storage,JSON.stringify(this.data));}catch{}}
        this.error=!results.some(r=>r.status==='fulfilled');
      }finally{this.loading=false;}
    },
    get today(){return fgcLocal(this.now).date;},
    get day(){return this.selectedDate||this.today;},
    get dateOptions(){return Array.from({length:8},(_,i)=>fgcShift(this.today,i));},
    dateLabel(day){if(day===this.today)return 'Today';if(day===fgcShift(this.today,1))return 'Tomorrow';return new Intl.DateTimeFormat('en-GB',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'}).format(new Date(day+'T12:00:00Z'));},
    changeDirection(direction){this.direction=direction;this.opened=null;this.expanded=false;this.showPast=false;},
    changeDate(day){this.selectedDate=day===this.today?'':day;this.opened=null;this.expanded=false;this.showPast=false;},
    get origin(){return this.direction==='manresa-barcelona'?(renfe?'Manresa':'Manresa-Baixador'):(renfe?'Barcelona · Sants':'Barcelona · Plaça Espanya');},
    get destination(){return this.direction==='manresa-barcelona'?(renfe?'Barcelona · Sants':'Barcelona · Plaça Espanya'):(renfe?'Manresa':'Manresa-Baixador');},
    get hasDay(){return Array.isArray(this.data?.days?.[this.day]);},
    tripsFor(day){
      const ids=this.data?.days?.[day]||[];
      return ids.map(id=>({id:day+':'+id,day,...this.data.trips[id]})).filter(t=>t.direction===this.direction && t.stops?.length>1).map(t=>({...t,departure:fgcDay(day)+t.stops[0][2],arrival:fgcDay(day)+t.stops.at(-1)[1]})).sort((a,b)=>a.departure-b.departure);
    },
    get current(){return fgcLocal(this.now).wall;},
    get upcoming(){return this.tripsFor(this.day).filter(t=>t.departure>this.current);},
    get active(){
      if(this.day!==this.today)return [];
      return [...this.tripsFor(fgcShift(this.today,-1)),...this.tripsFor(this.today)].filter(t=>t.departure<=this.current&&t.arrival>this.current).sort((a,b)=>b.departure-a.departure);
    },
    get past(){return this.tripsFor(this.day).filter(t=>t.arrival<=this.current).reverse();},
    get sections(){
      const up=this.upcoming, sections=[];
      if(up.length)sections.push({id:'next',title:'Next departure',trips:up.slice(0,1)});
      if(this.active.length)sections.push({id:'active',title:'In progress',trips:this.active});
      if(up.length>1)sections.push({id:'upcoming',title:'Coming up',trips:this.expanded?up.slice(1):up.slice(1,3)});
      if(this.showPast&&this.past.length)sections.push({id:'past',title:'Earlier today',trips:this.past});
      return sections;
    },
    time:fgcTime,
    position(trip){return fgcPosition(trip.stops,this.current-fgcDay(trip.day));},
    isActive(trip){return trip.departure<=this.current && this.current<trip.arrival;},
    status(trip){
      if(this.isActive(trip))return this.position(trip).label;
      if(trip.arrival<=this.current)return 'Scheduled arrival reached';
      const min=Math.ceil((trip.departure-this.current)/60);
      if(trip.day!==this.today)return 'Scheduled';
      return min<=1?'Due now':min>=60?'In '+Math.floor(min/60)+'h '+(min%60)+'m':'In '+min+' min';
    },
    toggle(trip){this.opened=this.opened===trip.id?null:trip.id;},
    get sourceStatus(){if(this.loading)return 'Updating…';if(this.error)return this.data?'Cached timetable':'Unavailable';return this.data?'Official timetable':'Connecting…';}
  };
}
if(typeof module!=='undefined')module.exports={fgcPosition,fgcLocal,fgcDay,fgcShift,fgcTime,fgcApp};
