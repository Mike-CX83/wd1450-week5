import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {readJson, type Sample} from './api';
import './style.css';

function App() {
  const [message, setMessage] = useState('Connecting…');
  const [rows, setRows] = useState<Sample[]>([]);
  const [status, setStatus] = useState('Loading');
  const [checked, setChecked] = useState('');
  async function refresh() {
    setStatus('Loading');
    const [api, database] = await Promise.allSettled([
      readJson<{text:string}>('message'), readJson<Sample[]>('data')
    ]);
    setMessage(api.status === 'fulfilled' ? api.value.text : 'API unavailable');
    setRows(database.status === 'fulfilled' ? database.value : []);
    const ok = api.status === 'fulfilled' && database.status === 'fulfilled';
    setStatus(ok ? 'Connected' : 'Connection error');
    setChecked(new Date().toLocaleTimeString());
    void fetch('/api/client-event', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({event:ok ? 'load_ok' : 'load_error'})}).catch(()=>{});
  }
  useEffect(()=>{void refresh()}, []);
  return <main>
    <header><strong>Cloud Lab</strong><span>WD1450 / Week 5</span></header>
    <section><div className="title"><div><small>FULL STACK APPLICATION</small><h1>Deployment overview</h1></div>
      <button disabled={status==='Loading'} onClick={refresh}>Refresh data</button></div>
    <div className="summary" aria-live="polite"><div><small>EXPRESS API</small><h2>{message}</h2></div>
      <div><small>CONNECTION</small><h2>{status}</h2></div></div>
    <article><div className="tableTitle"><h2>Database records</h2><span>PostgreSQL</span></div>
    <table><thead><tr><th>ID</th><th>Component</th><th>Description</th></tr></thead><tbody>
    {rows.map(row=><tr key={row.id}><td>{row.id}</td><td>{row.name}</td><td>{row.description}</td></tr>)}
    </tbody></table>{!rows.length && <p>{status==='Loading'?'Loading records…':status==='Connection error'?'Database request unavailable.':'No records returned.'}</p>}</article>
    <footer>{checked && 'Last checked at ' + checked}</footer></section></main>
}
createRoot(document.getElementById('root')!).render(<App/>);
