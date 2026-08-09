import { createServer } from 'node:http';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

export function createApp() {
  return createServer((request, response) => {
    response.writeHead(404, { 'content-type': 'application/json; charset=utf-8' });
    response.end(JSON.stringify({ error: 'not_found' }));
  });
}

function isDirectCliEntry(metaUrl = import.meta.url, argv = process.argv) {
  return Boolean(argv[1]) && metaUrl === pathToFileURL(resolve(argv[1])).href;
}

if (isDirectCliEntry()) {
  const requestedPort = Number(process.env.PORT) || 3000;
  const server = createApp().listen(requestedPort, '127.0.0.1', () => {
    console.log(`listening on ${server.address().port}`);
  });
}
