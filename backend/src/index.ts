import express from 'express';
import {readFileSync} from 'node:fs';
import {Pool} from 'pg';
export const pool = new Pool({
  host:process.env.DB_HOST, port:Number(process.env.DB_PORT || 5432),
  database:process.env.DB_NAME, user:process.env.DB_USER, password:process.env.DB_PASSWORD,
  max:5, idleTimeoutMillis:30000, connectionTimeoutMillis:4000, statement_timeout:5000,
  ssl:process.env.DB_CA ? {ca:readFileSync(process.env.DB_CA,'utf8'),rejectUnauthorized:true} : undefined
});
pool.on('error', () => console.error('Idle database connection failed'));
export const app = express();
app.disable('x-powered-by');
app.use((req,res,next)=>{
  const start = Date.now();
  res.setHeader('Cache-Control','no-store');
  res.on('finish',()=>{
    const time = Date.now();
    console.log(JSON.stringify({
      _aws:{Timestamp:time,CloudWatchMetrics:[{Namespace:'WD1450/Week5',Dimensions:[['Service']],
        Metrics:[{Name:'Requests',Unit:'Count'},{Name:'Errors',Unit:'Count'},{Name:'Latency',Unit:'Milliseconds'}]}]},
      Service:'api',Requests:1,Errors:Number(res.statusCode>=500),Latency:time-start,status:res.statusCode
    }));
  });
  next();
});
app.use((req,res,next)=>{
  if(process.env.ORIGIN_TOKEN && req.get('X-Lab-Origin')!==process.env.ORIGIN_TOKEN) {
    res.sendStatus(403);return;
  }
  next();
});
app.use(express.json({limit:'1kb'}));
app.get('/api/health', (_req,res)=>res.json({status:'OK'}));
app.get('/api/message', (_req,res)=>res.json({text:'Hello from the backend!'}));
app.get('/api/data', async (_req,res)=>{
  try {const result = await pool.query('SELECT id, name, description FROM sample_data ORDER BY id');res.json(result.rows);}
  catch {res.status(503).json({error:'Database unavailable'});}
});
app.post('/api/client-event', (req,res)=>{
  const event = req.body?.event;
  if(event!=='load_ok' && event!=='load_error'){res.sendStatus(400);return;}
  console.log(JSON.stringify({service:'frontend',event}));
  res.sendStatus(204);
});
if(require.main===module) app.listen(Number(process.env.PORT || 8080),'0.0.0.0');
