import http from 'node:http';
import { createApp } from './app.js';
import { loadConfig } from './config.js';
import { createRepository, loadSeed } from './repository.js';

const config = loadConfig();
const repository = createRepository(loadSeed(config.seedPath));
const server = http.createServer(createApp({ repository }));

server.listen(config.port, () => {
  const { port } = server.address();
  const admin = config.adminToken ? 'set' : 'not set';
  console.log(`tiny-api listening on http://localhost:${port} (admin token ${admin})`);
});

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => {
    server.close(() => process.exit(0));
  });
}
