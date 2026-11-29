import {createHmac, timingSafeEqual, randomBytes, randomUUID} from 'node:crypto';
import questions from '../../questions.json' with {type:'json'};

export {questions};
const TOTAL=questions.length, SURVEY_VERSION=2;
const byID=new Map(questions.map(q=>[q.id,q]));
const MAX_BYTES=24000;
const MAX_AGE=90*24*60*60;
const COOKIE='survey_session';
class APIError extends Error {constructor(status,message){super(message);this.status=status;}}
const fail=(status,message)=>{throw new APIError(status,message);};
function equal(a,b){const x=Buffer.from(a||''),y=Buffer.from(b||'');return x.length===y.length&&timingSafeEqual(x,y);}
function position(value){if(!Number.isInteger(value)||value<0||value>TOTAL)fail(400,'Posición no válida.');return value;}
function plain(value){return value!==null&&typeof value==='object'&&!Array.isArray(value);}
function validKey(value){return typeof value==='string'&&/^[0-9a-f-]{36}$/.test(value);}
function sign(body,key){return createHmac('sha256',key).update(body).digest('base64url');}
function encodeCookie(value,key){const body=Buffer.from(JSON.stringify(value)).toString('base64url');return body+'.'+sign(body,key);}
function readCookie(request,key,clock){
 const cookie=(request.headers.get('cookie')||'').split(';').map(v=>v.trim()).find(v=>v.startsWith(COOKIE+'='));
 if(!cookie)return null;
 const value=cookie.slice(COOKIE.length+1);
 if(value.length>2000)return null;
 const [body,mac,...rest]=value.split('.');
 if(rest.length||!body||!mac||!equal(mac,sign(body,key)))return null;
 try {const parsed=JSON.parse(Buffer.from(body,'base64url').toString());
  return validKey(parsed.sid)&&typeof parsed.csrf==='string'&&parsed.csrf.length===43&&Number.isFinite(parsed.exp)&&parsed.exp>clock()/1000?parsed:null;
 }catch{return null;}
}
async function payload(request){
 if(!request.headers.get('content-type')?.toLowerCase().startsWith('application/json'))fail(400,'Envía un objeto JSON.');
 if(Number(request.headers.get('content-length')||0)>MAX_BYTES)fail(413,'La respuesta es demasiado larga.');
 // Limitar también cuerpos chunked antes de acumularlos en memoria.
 const reader=request.body?.getReader();if(!reader)fail(400,'Faltan datos.');
 let length=0;const pieces=[];
 while(true){const {done,value}=await reader.read();if(done)break;length+=value.byteLength;
  if(length>MAX_BYTES){await reader.cancel();fail(413,'La respuesta es demasiado larga.');}pieces.push(value);}
 try{const result=JSON.parse(Buffer.concat(pieces).toString('utf8'));if(!plain(result))fail(400,'Envía un objeto JSON.');return result;}
 catch(error){if(error instanceof APIError)throw error;fail(400,'El JSON no es válido.');}
}
function exactFields(value,fields){if(Object.keys(value).length!==fields.length||fields.some(k=>!(k in value)))fail(400,'Formato de datos no válido.');}
export function cleanAnswer(q,value){
 if(!plain(value)||Object.keys(value).some(k=>!['text','links','choices','colors','items','followup'].includes(k)))fail(400,'Formato de respuesta no válido.');
 const text=value.text===undefined?'':value.text;
 if(typeof text!=='string'||text.length>4000)fail(400,'La respuesta debe tener como máximo 4000 caracteres.');
 const result={text:text.trim()};
 for(const [field,max] of [['links',5],['choices',4],['colors',3],['items',20]]){
  let items=value[field]===undefined?[]:value[field];
  if(!Array.isArray(items)||items.length>max||items.some(x=>typeof x!=='string'||x.length>(field==='links'?500:field==='items'?200:80)))fail(400,`El campo ${field} no es válido.`);
  items=[...new Set(items.map(x=>x.trim()).filter(Boolean))];
  if(items.length&&((field==='links'&&q.kind!=='music')||(field==='colors'&&q.kind!=='colors')||(field==='choices'&&!['single','multi'].includes(q.kind))||(field==='items'&&!['list','music'].includes(q.kind))))fail(400,'Este campo no corresponde a la pregunta.');
  if(field==='links')for(const link of items){
   let url;try{url=new URL(link);}catch{fail(400,'El enlace no es válido.');}
   if(url.protocol!=='https:'||url.username||url.password||!['open.spotify.com','spotify.com','www.spotify.com','youtube.com','www.youtube.com','m.youtube.com','youtu.be','music.youtube.com'].includes(url.hostname))fail(400,'Usa enlaces HTTPS de Spotify o YouTube.');
  }
  if(field==='choices'&&(items.some(x=>!q.options?.includes(x))||(q.kind==='single'&&items.length>1)))fail(400,'Elige una opción disponible.');
  if(items.length)result[field]=items;
 }
 if(value.followup!==undefined){
  if(!plain(value.followup)||!q.followup||Object.keys(value.followup).some(key=>key!==q.followup.key))fail(400,'Pregunta adicional no válida.');
  if(result.choices?.length===1&&result.choices[0]==='Sí'&&q.followup.key in value.followup)
   result.followup={[q.followup.key]:cleanAnswer(q.followup,value.followup[q.followup.key])};
 }
 return result;
}
function meaningful(answer){return Boolean(answer.text||answer.links?.length||answer.choices?.length||answer.colors?.length||answer.items?.length);}
function currentEdition(record){
 if(record.survey_version===SURVEY_VERSION)return record;
 const next=structuredClone(record);
 next.legacy_responses={...(next.legacy_responses||{}),...next.responses};
 next.legacy_progress={position:next.position,completed_at:next.completed_at};
 next.responses={};next.position=-1;next.visited=0;next.completed_at=null;next.survey_version=SURVEY_VERSION;
 return next;
}
export function snapshot(original){
 const record=currentEdition(original),visited=Math.min(TOTAL,Math.max(0,record.visited||record.position));
 const answered=questions.filter(q=>meaningful(record.responses[q.key]?.answer||{})).length;
 const skipped=questions.slice(0,visited).filter(q=>!meaningful(record.responses[q.key]?.answer||{})).length;
 return {session_id:record.session_id,survey_version:SURVEY_VERSION,position:record.position,visited,completed:Boolean(record.completed_at)&&record.position===TOTAL,completed_at:record.position===TOTAL?record.completed_at:null,
  updated_at:record.updated_at,answered,skipped,pending:TOTAL-answered-skipped,total:TOTAL,responses:record.responses,
  ...(record.legacy_responses&&Object.keys(record.legacy_responses).length?{legacy_responses:record.legacy_responses,legacy_progress:record.legacy_progress}:{})};
}

export function createHandler({store,env,clock=Date.now,secure=true}){
 const timestamp=()=>new Date(clock()).toISOString();
 const headers={
  'Content-Type':'application/json; charset=utf-8','Cache-Control':'private, no-store',
  'Netlify-CDN-Cache-Control':'no-store','CDN-Cache-Control':'no-store','Referrer-Policy':'no-referrer',
  'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
  'Permissions-Policy':'geolocation=(), camera=(), microphone=()',
  'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
  ...(secure?{'Strict-Transport-Security':'max-age=31536000'}:{})
 };
 const json=(data,status=200,extra={})=>new Response(JSON.stringify(data),{status,headers:{...headers,...extra}});
 async function updateSession(sid,fn,allowRevoked=false){
  const key='sessions/'+sid;
  for(let attempt=0;attempt<6;attempt++){
   const entry=await store.getWithMetadata(key,{type:'json',consistency:'strong'});
   if(!entry||(!allowRevoked&&entry.data.revoked))fail(401,'Vuelve a abrir la página para continuar.');
   const next=currentEdition(structuredClone(entry.data));fn(next);
   const write=await store.setJSON(key,next,{onlyIfMatch:entry.etag});
   if(write.modified)return next;
  }
  fail(409,'Tu respuesta cambió en otra ventana. Recarga e inténtalo de nuevo.');
 }
 return async function handle(request){
  try{
   const url=new URL(request.url),path=url.pathname,method=request.method;
   if(path==='/api/health'&&method==='GET')return json({status:'ok',storage:'netlify-blobs'});
   const secret=env.SECRET_KEY,admin=env.ADMIN_TOKEN;
   if(typeof secret!=='string'||secret.length<32||typeof admin!=='string'||admin.length<32||secret===admin)fail(503,'La página se está preparando. Inténtalo de nuevo en un momento.');
   if(path.startsWith('/api/admin/')){
    if(!equal(request.headers.get('authorization'),'Bearer '+admin))fail(401,'Token administrativo requerido.');
    if(['/api/admin/responses','/api/admin/export'].includes(path)&&method==='GET'){
     const {blobs}=await store.list({prefix:'sessions/'});
     const sessions=[];
     // Leer secuencialmente evita disparar cientos de consultas simultáneas.
     for(const {key} of blobs){const record=await store.get(key,{type:'json',consistency:'strong'});if(record&&!record.revoked)sessions.push(snapshot(record));}
     sessions.sort((a,b)=>a.updated_at.localeCompare(b.updated_at));
     return json({exported_at:timestamp(),total_questions:TOTAL,sessions},200,path.endsWith('/export')?{'Content-Disposition':'attachment; filename=respuestas.json'}:{});
    }
    if(path==='/api/admin/responses'&&method==='DELETE'){
     // Revocar con CAS evita que una petición en vuelo restaure respuestas.
     const {blobs}=await store.list({prefix:'sessions/'});
     for(const {key} of blobs)await updateSession(key.slice(9),next=>{
      next.responses={};delete next.legacy_responses;delete next.legacy_progress;next.visited=0;next.position=-1;next.completed_at=null;next.revoked=true;next.updated_at=timestamp();
     },true);
     return json({deleted:true});
    }
    fail(404,'Ruta no disponible.');
   }
   const cookie=readCookie(request,secret,clock);
   let record=cookie?await store.get('sessions/'+cookie.sid,{type:'json',consistency:'strong'}):null;
   if(record?.revoked)record=null;
   if(path==='/api/state'&&method==='GET'){
    let session=cookie,extra={};
    if(!record){
     const now=timestamp(),sid=randomUUID();
     session={sid,csrf:randomBytes(32).toString('base64url'),exp:Math.floor(clock()/1000)+MAX_AGE};
     record={session_id:sid,position:-1,created_at:now,updated_at:now,completed_at:null,responses:{},visited:0,survey_version:SURVEY_VERSION};
     const written=await store.setJSON('sessions/'+sid,record,{onlyIfNew:true});
     if(!written.modified)fail(503,'Vuelve a intentarlo.');
     extra['Set-Cookie']=`${COOKIE}=${encodeCookie(session,secret)}; Path=/; Max-Age=${MAX_AGE}; HttpOnly; SameSite=Strict${secure?'; Secure':''}`;
    }
    return json({...snapshot(record),csrf:session.csrf,questions},200,extra);
   }
   if(!cookie||!record)fail(401,'Vuelve a abrir la página para continuar.');
   if(!['PUT','POST','DELETE'].includes(method))fail(404,'Ruta no disponible.');
   if(!equal(request.headers.get('x-csrf-token'),cookie.csrf))fail(403,'Recarga la página e inténtalo de nuevo.');
   const origin=request.headers.get('origin');
   if(origin&&origin!==url.origin)fail(403,'Origen no permitido.');
   const match=path.match(/^\/api\/answers\/(\d+)$/);
   if(match&&method==='PUT'){
    const q=byID.get(Number(match[1]));if(!q)fail(404,'Pregunta no disponible.');
    const body=await payload(request);exactFields(body,['answer','position']);
    const answer=cleanAnswer(q,body.answer),pos=position(body.position),now=timestamp();
    await updateSession(cookie.sid,next=>{
     const previous=next.responses[q.key];
     if(!previous||JSON.stringify(previous.answer)!==JSON.stringify(answer))next.responses[q.key]={question_id:q.id,question:q.text,answer,confirmed_at:previous?.confirmed_at||now,updated_at:now,session_id:cookie.sid};
     next.position=pos;next.visited=Math.max(next.visited||0,pos);next.updated_at=now;next.completed_at=pos===TOTAL?now:null;
    });
    return json({saved:true});
   }
   if(path==='/api/progress'&&method==='POST'){
    const body=await payload(request);exactFields(body,['position']);const pos=position(body.position),now=timestamp();
    await updateSession(cookie.sid,next=>{next.position=pos;next.visited=Math.max(next.visited||0,pos);next.updated_at=now;next.completed_at=pos===TOTAL?now:null;});
    return json({saved:true});
   }
   if(path==='/api/answers'&&method==='DELETE'){
    const now=timestamp();await updateSession(cookie.sid,next=>{next.responses={};delete next.legacy_responses;delete next.legacy_progress;next.visited=0;next.position=-1;next.completed_at=null;next.updated_at=now;});
    return json({deleted:true});
   }
   fail(404,'Ruta no disponible.');
  }catch(error){
   if(error instanceof APIError)return json({error:error.message},error.status);
   // No registrar peticiones, respuestas, cookies ni datos personales.
   return json({error:'No pudimos conectar con tus preguntitas. Vuelve a intentarlo.'},503);
  }
 };
}
