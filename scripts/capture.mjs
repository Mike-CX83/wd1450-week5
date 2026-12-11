// Node 22 provides fetch and WebSocket. Verify and capture the same browser tab.
import {writeFile} from 'node:fs/promises';
import {setTimeout as delay} from 'node:timers/promises';

const [port, url, png] = process.argv.slice(2);
const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const target = pages.find(page => page.type === 'page' && page.url === 'about:blank');
if (!target) throw new Error('Chrome did not create a capture tab');
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
let nextId = 1;
socket.onmessage = ({data}) => {
  const response = JSON.parse(data);
  const handler = pending.get(response.id);
  if (!handler) return;
  pending.delete(response.id);
  if (response.error) handler.reject(new Error(response.error.message));
  else handler.resolve(response.result);
};
function send(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params}));
  });
}
const timeout = setTimeout(() => {
  console.error('Timed out waiting for the verified application screenshot');
  process.exit(1);
}, 45000);
try {
  await new Promise((resolve, reject) => {
    socket.onopen = resolve;
    socket.onerror = () => reject(new Error('Could not connect to the capture tab'));
  });
  const navigation = await send('Page.navigate', {url});
  if (navigation.errorText) throw new Error(navigation.errorText);
  for (;;) {
    const state = await send('Runtime.evaluate', {
      expression: `Array.from(document.querySelectorAll('h2')).some(h => h.textContent === 'Connected')
        && Array.from(document.querySelectorAll('tbody tr')).some(row => row.textContent.includes('PostgreSQL stores these sample records'))`,
      returnByValue: true
    });
    if (state.result.value === true) break;
    await delay(200);
  }
  const shot = await send('Page.captureScreenshot', {format:'png'});
  const bytes = Buffer.from(shot.data, 'base64');
  if (!bytes.subarray(0, 8).equals(Buffer.from('89504e470d0a1a0a', 'hex'))) {
    throw new Error('Chrome returned an invalid PNG');
  }
  await writeFile(png, bytes);
} finally {
  clearTimeout(timeout);
  socket.close();
}
