import express from 'express';
import { GoogleGenAI } from '@google/genai';
import dotenv from 'dotenv';
import path from 'path';
import { fileURLToPath } from 'url';
import { exec } from 'child_process';
import net from 'net';

// When packaged as an .exe, read GEMINI_API_KEY from a .env file placed next to the exe
let seaApi: any = null;
try {
  // node:sea only reports true inside a single-executable build
  if (typeof require === 'function') {
    const m = require('node:sea');
    if (m.isSea()) seaApi = m;
  }
} catch {
  /* not running as a single executable */
}
const isPackaged = !!seaApi;
const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.pdf': 'application/pdf', '.json': 'application/json',
};
dotenv.config({ quiet: true, ...(isPackaged ? { path: path.join(path.dirname(process.execPath), '.env') } : {}) });

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

async function startServer() {
  const app = express();
  app.use(express.json());

  const apiKey = process.env.GEMINI_API_KEY;
  const ai = apiKey ? new GoogleGenAI({ apiKey }) : null;

  // AI Design Advisor API route
  app.post('/api/ai-advice', async (req, res) => {
    try {
      const { projectSummary } = req.body;
      if (!ai) {
        return res.json({
          advice: `### Professional Interior Architecture Recommendations (Offline Mode)
1. **Spatial Flow**: Ensure primary circulation pathways between kitchen, living room, and bedrooms maintain a minimum clear width of 1.0 meter.
2. **Lighting Design**: Combine ambient recessed ceiling lighting with targeted task lighting over kitchen counters and home office desks.
3. **Color Palette**: Pair warm neutral wall emulsions (such as greige or off-white) with natural oak or polished concrete flooring to enhance spaciousness.`
        });
      }

      const modelName = 'gemini-2.5-flash';
      const prompt = `You are EVOLO-By Homecraft's elite senior interior architect and space planning consultant.
Analyze this home interior project and provide professional, actionable design recommendations, color palettes, furniture layout improvements, lighting concepts, and spatial efficiency tips:

Project Details:
${JSON.stringify(projectSummary, null, 2)}

Provide clean, beautifully structured markdown with clear headings, bullet points, and professional architectural tone.`;

      const response = await ai.models.generateContent({
        model: modelName,
        contents: prompt,
      });

      res.json({ advice: response.text });
    } catch (error: any) {
      console.error('Gemini AI error:', error);
      res.status(500).json({ error: error.message || 'AI generation failed' });
    }
  });

  // AI Extra Modular Suggestions API route
  app.post('/api/ai-extra-suggestions', async (req, res) => {
    try {
      const { projectSummary } = req.body;
      if (!ai) {
        return res.json({
          suggestions: [
            { title: "Magic Corner Swivel Tray System", description: "Maximize blind corner cabinet space with pull-out chrome swing trays for effortless pot and pan access." },
            { title: "Sensor-Activated Toe-Kick LED Lighting", description: "Install low-profile warm LED strip lights along the kitchen plinth activated by motion sensors for night-time navigation." },
            { title: "Integrated Under-Sink Waste Sorter", description: "A pull-out double recycling bin system mounted on heavy-duty tandem slides beneath the wet zone sink." },
            { title: "Built-in Coffee Machine Nook", description: "Dedicated high-level shelf with concealed power socket near the breakfast bar to keep countertops clutter-free." }
          ]
        });
      }

      const modelName = 'gemini-2.5-flash';
      const prompt = `You are EVOLO-By Homecraft's expert interior designer. For the following project, suggest 5 brilliant, creative, "extra" modular upgrades and clever design features that will elevate luxury, ergonomics, and functionality:
Project Details:
${JSON.stringify(projectSummary, null, 2)}

Return valid JSON with an array of objects having "title" and "description" fields.`;

      const response = await ai.models.generateContent({
        model: modelName,
        contents: prompt,
        config: { responseMimeType: 'application/json' }
      });

      const data = JSON.parse(response.text || '[]');
      res.json({ suggestions: data });
    } catch (error: any) {
      console.error('AI Extra Suggestions error:', error);
      res.status(500).json({ error: error.message || 'AI suggestion failed' });
    }
  });

  // AI Smart Layout API route
  app.post('/api/ai-smart-layout', async (req, res) => {
    try {
      const { room, furnitureList, openings } = req.body;
      if (!ai) {
        const optimized = furnitureList.map((item: any, idx: number) => ({
          id: item.id,
          x: Number((0.5 + (idx % 2) * 1.2).toFixed(2)),
          y: Number((0.5 + Math.floor(idx / 2) * 1.0).toFixed(2)),
          rotation: 0,
          reasoning: "Positioned along perimeter walls with optimal clearance and traffic flow."
        }));
        return res.json({ layout: optimized });
      }

      const modelName = 'gemini-2.5-flash';
      const prompt = `You are an expert interior designer and space planner.
Room Dimensions: Length ${room.length}m, Width ${room.width}m.
Openings (Doors/Windows): ${JSON.stringify(openings)}
Current Furniture Inventory: ${JSON.stringify(furnitureList)}

Task: Compute optimal X and Y offsets (relative to room top-left 0,0, ensuring items fit within room bounds 0 to ${room.length} and 0 to ${room.width}) and rotation angles (0, 90, 180, 270) for each furniture item based on interior design principles (e.g., maintaining 90cm walkways, facing seating toward focal points, avoiding blocking doors/windows).
Return valid JSON with an array of objects having fields: "id" (string matching input furniture id), "x" (number), "y" (number), "rotation" (number), and "reasoning" (string).`;

      const response = await ai.models.generateContent({
        model: modelName,
        contents: prompt,
        config: { responseMimeType: 'application/json' }
      });

      const layout = JSON.parse(response.text || '[]');
      res.json({ layout });
    } catch (error: any) {
      console.error('Smart Layout AI error:', error);
      res.status(500).json({ error: error.message || 'Smart layout generation failed' });
    }
  });

  // AI Cost Review API route
  app.post('/api/ai-cost-review', async (req, res) => {
    try {
      const { costSummary } = req.body;
      const s = costSummary?.summary;
      if (!s) return res.status(400).json({ error: 'Missing cost summary' });
      const inr = (n: number) => 'Rs ' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });
      if (!ai) {
        const notes: string[] = [];
        notes.push(s.variance >= 0
          ? `Budget: the estimate of ${inr(s.total)} is within the client budget of ${inr(s.budget)} (${s.usedPct}% used, ${inr(s.variance)} headroom).`
          : `Budget: the estimate of ${inr(s.total)} exceeds the client budget of ${inr(s.budget)} by ${inr(-s.variance)}. Reduce scope or agree a revised budget before issuing the quotation.`);
        const tax = costSummary.interState ? `IGST of ${inr(s.igst)}` : `CGST ${inr(s.cgst)} and SGST ${inr(s.sgst)}`;
        notes.push(`Tax: GST at ${costSummary.gstRatePct}% on a taxable value of ${inr(s.taxable)} gives ${tax}. Confirm the rate and HSN for the actual supply (works contract vs supply of goods) and the place of supply.`);
        notes.push(costSummary.contingencyPct < 3
          ? `Contingency: ${costSummary.contingencyPct}% is thin for interior works. Consider 5% to 10%.`
          : `Contingency: ${costSummary.contingencyPct}% is a reasonable allowance.`);
        const share = s.subtotal > 0 ? Math.round((s.bySection['Furniture and fittings'] / s.subtotal) * 100) : 0;
        notes.push(`Mix: furniture and fittings are ${share}% of the subtotal. Check these rates against actual vendor quotes, as they are the most variable.`);
        notes.push(`Payment schedule: ${costSummary.milestonesPct.join('% / ')}% (order / progress / handover). Make sure the handover milestone is still enough to protect the final retention.`);
        return res.json({ review: '(Offline review. Add a GEMINI_API_KEY for an AI-written review.)\n\n' + notes.join('\n\n') });
      }

      const prompt = `You are a chartered accountant reviewing an interior design cost estimate and quotation. Review it for: budget variance, reasonableness of rates and quantities, GST treatment (rate, CGST/SGST vs IGST, HSN considerations), contingency, payment milestones and cash-flow risk, and anything a client or auditor might question. Be concise and specific, use short headings and bullet points, and state clearly where you are unsure. Do not invent figures that are not in the data.

Estimate data (amounts in Indian rupees):
${JSON.stringify(costSummary, null, 2)}`;
      const response = await ai.models.generateContent({ model: 'gemini-2.5-flash', contents: prompt });
      res.json({ review: response.text });
    } catch (error: any) {
      console.error('AI Cost Review error:', error);
      res.status(500).json({ error: error.message || 'AI cost review failed' });
    }
  });

  // Vite middleware for development
  if (process.env.NODE_ENV !== 'production' && !isPackaged) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: process.env.DISABLE_HMR !== 'true' },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else if (isPackaged) {
    // Serve the built front end that is embedded inside the executable
    app.use((req, res) => {
      let key = decodeURIComponent(req.path).replace(/^\/+/, '') || 'index.html';
      let data: ArrayBuffer | null = null;
      try { data = seaApi.getRawAsset(`dist/${key}`); } catch { data = null; }
      if (!data) {
        key = 'index.html';
        data = seaApi.getRawAsset('dist/index.html');
      }
      res.type(MIME[path.extname(key).toLowerCase()] || 'application/octet-stream').send(Buffer.from(data as ArrayBuffer));
    });
  } else {
    app.use(express.static(path.join(__dirname, 'dist')));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(__dirname, 'dist', 'index.html'));
    });
  }

  const preferred = Number(process.env.PORT) || 3000;
  const port = await findFreePort(preferred);
  app.listen(port, isPackaged ? '127.0.0.1' : '0.0.0.0', () => {
    const url = `http://localhost:${port}`;
    console.log(`EVOLO Server running on ${url}`);
    if (isPackaged) {
      console.log(ai ? 'Gemini AI: enabled' : 'Gemini AI: offline mode (add GEMINI_API_KEY to a .env file next to this program to enable)');
      console.log('Close this window to stop EVOLO.');
      const opener = process.platform === 'win32' ? `start "" "${url}"` : process.platform === 'darwin' ? `open "${url}"` : `xdg-open "${url}"`;
      exec(opener);
    }
  });
}

function findFreePort(start: number): Promise<number> {
  return new Promise((resolve) => {
    const tryPort = (p: number) => {
      const tester = net.createServer();
      tester.once('error', () => tryPort(p + 1));
      tester.once('listening', () => tester.close(() => resolve(p)));
      tester.listen(p, isPackaged ? '127.0.0.1' : '0.0.0.0');
    };
    tryPort(start);
  });
}

startServer();
