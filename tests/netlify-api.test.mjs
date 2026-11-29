import test from 'node:test';
import assert from 'node:assert/strict';
import {createHandler,questions} from '../netlify/lib/survey.mjs';

class MemoryStore{
 data=new Map();version=0;conflicts=0;
 async get(key){return this.data.has(key)?structuredClone(this.data.get(key).data):null;}
 async getWithMetadata(key){return this.data.has(key)?structuredClone(this.data.get(key)):null;}
 async setJSON(key,value,{onlyIfNew,onlyIfMatch}={}){
  const entry=this.data.get(key);
  if((onlyIfNew&&entry)||(onlyIfMatch&&entry?.etag!==onlyIfMatch))return {modified:false};
  if(onlyIfMatch&&this.conflicts>0){this.conflicts--;return {modified:false};}
  const etag=String(++this.version);this.data.set(key,{data:structuredClone(value),etag,metadata:{}});return {modified:true,etag};
 }
 async list({prefix}){return {blobs:[...this.data.keys()].filter(key=>key.startsWith(prefix)).map(key=>({key}))};}
}
const env={SECRET_KEY:'s'.repeat(40),ADMIN_TOKEN:'a'.repeat(40)};
function client(){
 const store=new MemoryStore();let tick=Date.now();
 const handler=createHandler({store,env,clock:()=>tick++,secure:false});
 async function open(){
  const response=await handler(new Request('https://survey.example/api/state'));
  return {cookie:response.headers.get('set-cookie').split(';')[0],state:await response.json()};
 }
 async function request(path,{who,method='GET',data,headers={}}={}){
  const request=new Request('https://survey.example'+path,{method,headers:{...(who?{Cookie:who.cookie,'X-CSRF-Token':who.state.csrf}:{}),...(data!==undefined?{'Content-Type':'application/json'}:{}),...headers},...(data!==undefined?{body:JSON.stringify(data)}:{})});
  return handler(request);
 }
 const save=(who,qid,answer,position=qid)=>request('/api/answers/'+qid,{who,method:'PUT',data:{answer,position}});
 return {store,handler,open,request,save};
}
const admin={Authorization:'Bearer '+env.ADMIN_TOKEN};

test('entrada directa, cookies privadas y aislamiento entre visitantes',async()=>{
 const c=client(),one=await c.open(),two=await c.open();
 assert.notEqual(one.state.session_id,two.state.session_id);
 assert.notEqual(one.state.csrf,two.state.csrf);
 assert.equal((await c.save(one,1,{text:'Prueba privada'})).status,200);
 const state=await (await c.request('/api/state',{who:two})).json();assert.deepEqual(state.responses,{});
 const own=await (await c.request('/api/state',{who:one})).json();assert.equal(own.answered,1);
 assert.equal(own.responses.favorite_movies_series.answer.text,'Prueba privada');
 assert.equal(JSON.stringify(own).includes(env.ADMIN_TOKEN),false);
});

test('edición sin duplicados, fechas, idempotencia y recuperación tras reinicio',async()=>{
 const c=client(),one=await c.open();await c.save(one,1,{text:'Primera'});
 const first=await (await c.request('/api/state',{who:one})).json();
 await c.save(one,1,{text:'Editada'});const after=await (await c.request('/api/state',{who:one})).json();
 const key='favorite_movies_series';assert.equal(Object.keys(after.responses).length,1);
 assert.equal(first.responses[key].confirmed_at,after.responses[key].confirmed_at);
 assert.notEqual(first.responses[key].updated_at,after.responses[key].updated_at);
 await c.save(one,1,{text:'Editada'});const same=await (await c.request('/api/state',{who:one})).json();
 assert.deepEqual(same.responses,after.responses);
 const restarted=createHandler({store:c.store,env,secure:false});
 const recovered=await (await restarted(new Request('https://survey.example/api/state',{headers:{Cookie:one.cookie}}))).json();
 assert.equal(recovered.session_id,one.state.session_id);assert.equal(recovered.responses[key].answer.text,'Editada');
});

test('exportación y autenticación administrativa',async()=>{
 const c=client(),one=await c.open();await c.save(one,2,{text:'Canción',links:['https://youtu.be/example']});
 assert.equal((await c.request('/api/admin/export')).status,401);
 assert.equal((await c.request('/api/admin/export',{headers:{Authorization:'Bearer incorrecto'}})).status,401);
 const response=await c.request('/api/admin/export',{headers:admin});assert.equal(response.status,200);
 assert.match(response.headers.get('Content-Disposition'),/respuestas.json/);
 assert.equal((await response.json()).sessions[0].responses.favorite_songs.answer.text,'Canción');
});

test('CSRF, origen ajeno y cookie manipulada',async()=>{
 const c=client(),one=await c.open();
 assert.equal((await c.save({...one,state:{csrf:'no'}},1,{text:'x'})).status,403);
 assert.equal((await c.request('/api/progress',{who:one,method:'POST',data:{position:1},headers:{Origin:'https://other.example'}})).status,403);
 const bad={...one,cookie:one.cookie+'x'};
 assert.equal((await c.save(bad,1,{text:'x'})).status,401);
 assert.equal((await c.save(undefined,1,{text:'x'})).status,401);
});

test('validación de tipos, opciones, enlaces y tamaño',async()=>{
 const c=client(),one=await c.open();
 for(const [qid,answer] of [[1,{text:23}],[1,{text:null}],[1,{text:'x'.repeat(4001)}],[1,{unknown:[]}],[9,{colors:['a','b','c','d']}],[16,{choices:['no existe']}],[20,{choices:['Sí','No']}],[2,{links:['https://youtube.com@evil.example']}],[2,{links:['javascript:alert(1)']}],[2,{links:['https://[bad']}],[1,{links:['https://youtu.be/x']}]]){
  assert.equal((await c.save(one,qid,answer)).status,400,JSON.stringify(answer));
 }
 assert.equal((await c.save(one,28,{text:'x'})).status,404);
 assert.equal((await c.save(one,1,{text:'x'},true)).status,400);
 assert.equal((await c.save(one,1,{text:'x'.repeat(25000)})).status,413);
});

test('27 preguntas, colores, música, opciones múltiples y finalización',async()=>{
 const c=client(),one=await c.open();
 for(const q of questions){const answer={text:'Respuesta '+q.id};
  if(q.kind==='music')answer.links=['https://open.spotify.com/track/example'];
  if(q.kind==='colors')answer.colors=['Rosa','Lavanda','Azul'];
  if(q.options)answer.choices=q.options.slice(0,q.kind==='single'?1:2);
  assert.equal((await c.save(one,q.id,answer)).status,200);
 }
 const state=await (await c.request('/api/state',{who:one})).json();assert.equal(state.answered,27);assert.equal(state.completed,true);assert.equal(state.pending,0);
});

test('saltos no crean respuestas; borrado propio y finalización opcional',async()=>{
 const c=client(),one=await c.open();await c.save(one,1,{text:'Una'});
 await c.request('/api/progress',{who:one,method:'POST',data:{position:27}});
 const final=await (await c.request('/api/state',{who:one})).json();assert.equal(final.completed,true);assert.equal(final.pending,0);
 assert.equal((await c.request('/api/answers',{who:one,method:'DELETE'})).status,200);
 const empty=await (await c.request('/api/state',{who:one})).json();assert.equal(empty.position,-1);assert.deepEqual(empty.responses,{});
});

test('escrituras concurrentes no pierden respuestas de otras preguntas',async()=>{
 const c=client(),one=await c.open();
 const saved=await Promise.all([c.save(one,1,{text:'A'}),c.save(one,2,{text:'B'})]);
 assert.ok(saved.every(response=>response.status===200));
 const state=await (await c.request('/api/state',{who:one})).json();assert.equal(state.answered,2);
 c.store.conflicts=2;assert.equal((await c.save(one,3,{text:'C'})).status,200);
 c.store.conflicts=10;assert.equal((await c.save(one,4,{text:'D'})).status,409);
});

test('borrado administrativo revoca cookies y elimina contenido confirmado',async()=>{
 const c=client(),one=await c.open();await c.save(one,1,{text:'Eliminar esto'});
 assert.equal((await c.request('/api/admin/responses',{method:'DELETE',headers:admin})).status,200);
 assert.equal((await c.save(one,1,{text:'No restaurar'})).status,401);
 const exported=await (await c.request('/api/admin/export',{headers:admin})).json();assert.deepEqual(exported.sessions,[]);
 assert.equal(JSON.stringify([...c.store.data.values()]).includes('Eliminar esto'),false);
 const fresh=await (await c.request('/api/state',{who:one})).json();assert.notEqual(fresh.session_id,one.state.session_id);
});

test('sin configuración responde JSON seguro; cookies de producción y no-store',async()=>{
 const store=new MemoryStore();let h=createHandler({store,env:{}});
 assert.equal((await h(new Request('https://survey.example/api/state'))).status,503);
 h=createHandler({store,env});const response=await h(new Request('https://survey.example/api/state'));
 assert.match(response.headers.get('set-cookie'),/HttpOnly/);assert.match(response.headers.get('set-cookie'),/Secure/);
 assert.equal(response.headers.get('Netlify-CDN-Cache-Control'),'no-store');
 assert.equal(response.headers.get('Access-Control-Allow-Origin'),null);
});

test('seguimientos de videojuegos y lectura: guardar Sí, limpiar al confirmar No y rechazar claves ajenas',async()=>{
 const c=client(),one=await c.open();
 for(const [id,key,child,answer] of [[4,'plays_video_games','favorite_video_games',{items:['Portal','Stardew Valley']}],[22,'likes_reading','favorite_book',{text:'Libro de prueba'}]]){
  assert.equal((await c.save(one,id,{choices:['Sí'],followup:{[child]:answer}})).status,200);
  let state=await (await c.request('/api/state',{who:one})).json();
  assert.deepEqual(state.responses[key].answer.followup[child],{text:'',...answer});
  assert.equal((await c.save(one,id,{choices:['Sí'],followup:{unrelated:{text:'x'}}})).status,400);
  assert.equal((await c.save(one,id,{choices:['No'],followup:{[child]:answer}})).status,200);
  state=await (await c.request('/api/state',{who:one})).json();
  assert.deepEqual(state.responses[key].answer,{text:'',choices:['No']});
 }
});

test('listas tipadas, exportación de elementos y límites',async()=>{
 const c=client(),one=await c.open();
 assert.equal((await c.save(one,1,{items:['Una peli','Una serie','Una peli']})).status,200);
 assert.equal((await c.save(one,2,{items:['Canción A','Canción B'],links:['https://open.spotify.com/track/example']})).status,200);
 for(const answer of [{items:Array(21).fill('x')},{items:[42]},{items:['x'.repeat(201)]}]) assert.equal((await c.save(one,1,answer)).status,400);
 assert.equal((await c.save(one,3,{items:['No es una lista']})).status,400);
 const output=await (await c.request('/api/admin/export',{headers:admin})).json();
 assert.equal(output.total_questions,27);
 assert.deepEqual(output.sessions[0].responses.favorite_movies_series.answer.items,['Una peli','Una serie']);
});

test('las sesiones antiguas mantienen respuestas y progreso en historial sin reutilizarlos como respuestas nuevas',async()=>{
 const c=client(),one=await c.open(),key='sessions/'+one.state.session_id;
 const entry=c.store.data.get(key);
 delete entry.data.survey_version;
 entry.data.position=20;entry.data.completed_at='2026-01-01';
 entry.data.responses={favorite_songs:{question_id:3,question:'Pregunta anterior',answer:{text:'Respuesta histórica'}}};
 const before=structuredClone(entry.data);
 let state=await (await c.request('/api/state',{who:one})).json();
 assert.equal(state.position,-1);assert.equal(state.completed,false);assert.deepEqual(state.responses,{});
 assert.deepEqual(state.legacy_responses,before.responses);
 assert.equal((await c.save(one,2,{items:['Una nueva canción']})).status,200);
 state=await (await c.request('/api/state',{who:one})).json();
 assert.deepEqual(state.legacy_responses,before.responses);
 assert.deepEqual(state.responses.favorite_songs.answer.items,['Una nueva canción']);
 assert.deepEqual(state.legacy_progress,{position:20,completed_at:'2026-01-01'});
});

test('respondidas, pendientes y omitidas se mantienen al regresar',async()=>{
 const c=client(),one=await c.open();await c.save(one,1,{items:['Una peli']});
 await c.request('/api/progress',{who:one,method:'POST',data:{position:5}});
 let state=await (await c.request('/api/state',{who:one})).json();
 assert.deepEqual([state.answered,state.skipped,state.pending],[1,4,22]);
 await c.request('/api/progress',{who:one,method:'POST',data:{position:0}});
 state=await (await c.request('/api/state',{who:one})).json();
 assert.deepEqual([state.answered,state.skipped,state.pending],[1,4,22]);
});
