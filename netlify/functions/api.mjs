import {getStore} from '@netlify/blobs';
import {createHandler} from '../lib/survey.mjs';

export default async (request,context)=>{
 const readEnv=name=>globalThis.Netlify?.env?.get(name)??process.env[name];
 const deployContext=context.deploy?.context||'production';
 // Los previews y las ramas no leen ni escriben las respuestas de producción.
 const name=deployContext==='production'?'survey-responses-v1':`survey-responses-v1-${deployContext}-${context.deploy?.id||'local'}`;
 const store=getStore({name,consistency:'strong'});
 return createHandler({store,env:{SECRET_KEY:readEnv('SECRET_KEY'),ADMIN_TOKEN:readEnv('ADMIN_TOKEN')}})(request);
};
export const config={path:'/api/*'};
