import express from 'express';
import { createServer as createViteServer } from 'vite';

async function startServer() {
  const app = express();
  app.disable('x-powered-by');
  // Invoice extraction is exclusively handled by the authenticated Supabase Edge Function.
  // Explicitly retire the old unauthenticated Gemini endpoint.
  app.all('/api/scan-invoice', (_req, res) => {
    res.status(410).json({ error: 'Legacy endpoint retired. Use authenticated invoice scanning.' });
  });
  app.use('/api', (_req, res) => {
    res.status(404).json({ error: 'Not found' });
  });
  const vite = await createViteServer({
    server: { middlewareMode: true },
    appType: 'spa',
  });
  app.use(vite.middlewares);
  const PORT = Number(process.env.PORT) || 3000;
  app.listen(PORT, '0.0.0.0', () => {
    console.log(`HOOYAH Smart ERP server running on port ${PORT}`);
  });
}

startServer().catch((error) => {
  console.error('Server startup failed:', error);
  process.exitCode = 1;
});
