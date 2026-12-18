import React, { useEffect, useState } from 'react';
import { Building2 } from 'lucide-react';
import { Project, FurnitureItem } from '../types';
import { formatDimension } from '../utils/geometry';

interface ElevationsTabProps {
  project: Project;
}

type Wall = 'north' | 'south' | 'east' | 'west';
const WALLS: { id: Wall; label: string }[] = [
  { id: 'north', label: 'North wall' },
  { id: 'east', label: 'East wall' },
  { id: 'south', label: 'South wall' },
  { id: 'west', label: 'West wall' },
];
const TOUCH = 0.6; // metres: furniture within 60 cm of a wall is shown on that wall's elevation

function footprint(f: FurnitureItem) {
  const turned = f.rotation === 90 || f.rotation === 270;
  return { w: turned ? f.depth : f.width, d: turned ? f.width : f.depth };
}

export const ElevationsTab: React.FC<ElevationsTabProps> = ({ project }) => {
  const [roomId, setRoomId] = useState<string>(project.rooms[0]?.id || '');
  const [wall, setWall] = useState<Wall>('north');
  const unit = project.settings.unitSystem;

  useEffect(() => {
    if (!project.rooms.some(r => r.id === roomId)) setRoomId(project.rooms[0]?.id || '');
  }, [project.rooms, roomId]);

  const room = project.rooms.find(r => r.id === roomId);

  if (!room) {
    return (
      <div className="max-w-5xl mx-auto p-6">
        <div className="bg-white p-8 rounded-2xl border border-slate-200 text-sm text-slate-600">
          Add a room first to see its wall elevations.
        </div>
      </div>
    );
  }

  const alongNS = wall === 'north' || wall === 'south';
  const wallLength = alongNS ? room.length : room.width;
  const wallHeight = room.height;

  const openings = project.openings.filter(o => o.roomId === room.id && o.wall === wall);

  const onWall = project.furniture
    .filter(f => f.roomId === room.id && f.showIn2D !== undefined)
    .map(f => {
      const { w, d } = footprint(f);
      let touches = false;
      let start = 0;
      let len = 0;
      if (wall === 'north') { touches = f.y <= TOUCH; start = f.x; len = w; }
      if (wall === 'south') { touches = f.y + d >= room.width - TOUCH; start = f.x; len = w; }
      if (wall === 'west') { touches = f.x <= TOUCH; start = f.y; len = d; }
      if (wall === 'east') { touches = f.x + w >= room.length - TOUCH; start = f.y; len = d; }
      return { f, touches, start, len };
    })
    .filter(x => x.touches);

  // Drawing geometry
  const maxW = 860;
  const scale = Math.min(maxW / wallLength, 300 / wallHeight);
  const W = wallLength * scale;
  const H = wallHeight * scale;
  const pad = 40;

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-6 rounded-2xl text-white shadow-xl border border-slate-800">
        <h2 className="text-xl font-bold flex items-center space-x-2">
          <Building2 className="w-6 h-6 text-blue-400" />
          <span>Wall Elevations</span>
        </h2>
        <p className="text-sm text-slate-300 mt-1">
          Elevations are drawn automatically from your rooms, doors and windows, and furniture placed against each wall.
        </p>
      </div>

      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-wrap items-end gap-6">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Room</label>
          <select
            value={room.id}
            onChange={e => setRoomId(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
          >
            {project.rooms.map(r => (
              <option key={r.id} value={r.id}>{r.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Wall</label>
          <div className="flex items-center space-x-2">
            {WALLS.map(w => (
              <button
                key={w.id}
                onClick={() => setWall(w.id)}
                className={`px-4 py-2 rounded-xl text-xs font-bold transition-all ${
                  wall === w.id ? 'bg-blue-600 text-white shadow-md' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                {w.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="bg-white p-8 rounded-2xl shadow-sm border border-slate-200 space-y-4">
        <div className="flex flex-wrap justify-between items-center border-b pb-4 gap-2">
          <div>
            <h3 className="font-bold text-slate-900 text-base">
              {room.name} - {WALLS.find(w => w.id === wall)?.label}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Wall length {formatDimension(wallLength, unit)} | Height {formatDimension(wallHeight, unit)} | Wall finish: {room.wallFinish}
            </p>
          </div>
        </div>

        <div className="overflow-x-auto">
          <svg width={W + pad * 2} height={H + pad * 2} className="mx-auto bg-slate-50 rounded-xl border border-slate-200">
            <rect x={pad} y={pad} width={W} height={H} fill="#fff" stroke="#0f172a" strokeWidth={2} />
            <line x1={pad} y1={pad + H} x2={pad + W} y2={pad + H} stroke="#0f172a" strokeWidth={3} />

            {openings.map(o => {
              const x = pad + o.offset * scale;
              const w = o.width * scale;
              const h = o.height * scale;
              const sill = (o.type === 'window' ? o.sillHeight ?? 1 : 0) * scale;
              const y = pad + H - sill - h;
              const fill = o.type === 'window' ? '#bae6fd' : o.type === 'door' ? '#fde68a' : '#e2e8f0';
              return (
                <g key={o.id}>
                  <rect x={x} y={y} width={w} height={h} fill={fill} stroke="#334155" strokeWidth={1.5} />
                  <text x={x + w / 2} y={y + h / 2} fontSize={10} textAnchor="middle" fill="#334155">
                    {o.name || o.type}
                  </text>
                </g>
              );
            })}

            {onWall.map(({ f, start, len }) => {
              const x = pad + start * scale;
              const w = len * scale;
              const h = f.height * scale;
              return (
                <g key={f.id}>
                  <rect x={x} y={pad + H - h} width={w} height={h} fill="#c7d2fe" fillOpacity={0.75} stroke="#4338ca" strokeWidth={1.5} />
                  <text x={x + w / 2} y={pad + H - h / 2} fontSize={10} textAnchor="middle" fill="#312e81">
                    {f.name.length > 22 ? f.name.slice(0, 21) + '...' : f.name}
                  </text>
                </g>
              );
            })}

            <text x={pad + W / 2} y={pad - 12} fontSize={11} textAnchor="middle" fill="#475569">
              {formatDimension(wallLength, unit)}
            </text>
            <text x={pad - 12} y={pad + H / 2} fontSize={11} textAnchor="middle" fill="#475569" transform={`rotate(-90 ${pad - 12} ${pad + H / 2})`}>
              {formatDimension(wallHeight, unit)}
            </text>
          </svg>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-slate-50 p-5 rounded-xl border border-slate-200 space-y-2">
            <span className="text-xs font-bold text-blue-600 uppercase tracking-wider">Doors and windows on this wall</span>
            {openings.length === 0 ? (
              <p className="text-xs text-slate-500">None.</p>
            ) : (
              <ul className="text-xs text-slate-700 space-y-1.5 list-disc list-inside">
                {openings.map(o => (
                  <li key={o.id}>
                    {o.name || o.type} - {formatDimension(o.width, unit)} wide x {formatDimension(o.height, unit)} high, {formatDimension(o.offset, unit)} from the corner
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="bg-slate-50 p-5 rounded-xl border border-slate-200 space-y-2">
            <span className="text-xs font-bold text-indigo-600 uppercase tracking-wider">Furniture within 60 cm of this wall</span>
            {onWall.length === 0 ? (
              <p className="text-xs text-slate-500">None.</p>
            ) : (
              <ul className="text-xs text-slate-700 space-y-1.5 list-disc list-inside">
                {onWall.map(({ f, len }) => (
                  <li key={f.id}>
                    {f.name} - {formatDimension(len, unit)} wide x {formatDimension(f.height, unit)} high ({f.finish})
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
