import React, { useState } from 'react';
import { FileText, ZoomIn, ZoomOut, RotateCcw, Eye, Layers } from 'lucide-react';
import { Project } from '../types';

interface FloorPlan2DTabProps {
  project: Project;
}

export const FloorPlan2DTab: React.FC<FloorPlan2DTabProps> = ({ project }) => {
  const [zoom, setZoom] = useState(40); // pixels per meter
  const [showRooms, setShowRooms] = useState(true);
  const [showDoors, setShowDoors] = useState(true);
  const [showFurniture, setShowFurniture] = useState(true);
  const [showDimensions, setShowDimensions] = useState(true);

  const { settings, rooms, openings, furniture } = project;
  const buildingW = settings.buildingLength * zoom;
  const buildingH = settings.buildingWidth * zoom;

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      
      {/* Header & Controls */}
      <div className="bg-gradient-to-r from-slate-900 via-blue-950 to-indigo-950 p-6 rounded-2xl text-white shadow-xl flex flex-wrap justify-between items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <FileText className="w-6 h-6 text-blue-400" />
            <span>2D Architectural Floor Plan</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Precision floor plan showing room boundaries, wall thicknesses, door swing directions, windows, and major furniture.
          </p>
        </div>

        {/* Toolbar */}
        <div className="flex flex-wrap items-center gap-3 bg-slate-800/90 p-2 rounded-xl border border-slate-700">
          <div className="flex items-center space-x-2 border-r border-slate-700 pr-3">
            <label className="text-xs text-slate-300 font-medium flex items-center space-x-1">
              <Eye className="w-3.5 h-3.5 text-blue-400" />
              <span>Layers:</span>
            </label>
            <label className="text-xs flex items-center space-x-1 text-slate-200 cursor-pointer">
              <input type="checkbox" checked={showRooms} onChange={e => setShowRooms(e.target.checked)} className="rounded" />
              <span>Rooms</span>
            </label>
            <label className="text-xs flex items-center space-x-1 text-slate-200 cursor-pointer">
              <input type="checkbox" checked={showDoors} onChange={e => setShowDoors(e.target.checked)} className="rounded" />
              <span>Openings</span>
            </label>
            <label className="text-xs flex items-center space-x-1 text-slate-200 cursor-pointer">
              <input type="checkbox" checked={showFurniture} onChange={e => setShowFurniture(e.target.checked)} className="rounded" />
              <span>Furniture</span>
            </label>
            <label className="text-xs flex items-center space-x-1 text-slate-200 cursor-pointer">
              <input type="checkbox" checked={showDimensions} onChange={e => setShowDimensions(e.target.checked)} className="rounded" />
              <span>Dimensions</span>
            </label>
          </div>

          <div className="flex items-center space-x-1">
            <button
              onClick={() => setZoom(Math.max(20, zoom - 5))}
              className="p-1.5 bg-slate-700 hover:bg-slate-600 rounded-lg text-slate-200 transition-colors"
              title="Zoom Out"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <span className="text-xs font-semibold px-2 text-slate-300">{zoom} px/m</span>
            <button
              onClick={() => setZoom(Math.min(80, zoom + 5))}
              className="p-1.5 bg-slate-700 hover:bg-slate-600 rounded-lg text-slate-200 transition-colors"
              title="Zoom In"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Drawing Canvas Container */}
      <div className="bg-white p-8 rounded-2xl shadow-sm border border-slate-200 overflow-auto flex items-center justify-center min-h-[600px] relative bg-[radial-gradient(#e2e8f0_1px,transparent_1px)] [background-size:20px_20px]">
        
        <div 
          className="relative bg-slate-50 border-2 border-slate-800 shadow-2xl transition-all"
          style={{ width: `${buildingW}px`, height: `${buildingH}px` }}
        >
          {/* Building Outer Dimensions Header */}
          <div className="absolute -top-7 left-0 right-0 text-center font-mono text-xs font-bold text-slate-600">
            ← {settings.buildingLength}m ({settings.name}) →
          </div>

          {/* Rooms */}
          {showRooms && rooms.map(room => {
            const rx = room.x * zoom;
            const ry = room.y * zoom;
            const rw = room.length * zoom;
            const rh = room.width * zoom;
            const area = (room.length * room.width).toFixed(1);

            return (
              <div
                key={room.id}
                className="absolute border border-slate-700 flex flex-col items-center justify-center p-2 text-center transition-all select-none shadow-inner"
                style={{
                  left: `${rx}px`,
                  top: `${ry}px`,
                  width: `${rw}px`,
                  height: `${rh}px`,
                  backgroundColor: room.color || '#f8fafc',
                }}
              >
                <span className="font-bold text-slate-900 text-xs sm:text-sm drop-shadow-sm">{room.name}</span>
                <span className="text-[10px] text-slate-600 font-medium">{room.length}m × {room.width}m ({area} m²)</span>
                <span className="text-[9px] text-slate-500 italic">{room.floorFinish}</span>
              </div>
            );
          })}

          {/* Openings (Doors & Windows) */}
          {showDoors && openings.map(op => {
            const parentRoom = rooms.find(r => r.id === op.roomId);
            if (!parentRoom) return null;

            const rx = parentRoom.x * zoom;
            const ry = parentRoom.y * zoom;
            const rw = parentRoom.length * zoom;
            const rh = parentRoom.width * zoom;
            const offsetPx = op.offset * zoom;
            const widthPx = op.width * zoom;

            let style: React.CSSProperties = { position: 'absolute' };
            if (op.wall === 'north') {
              style = { left: `${rx + offsetPx}px`, top: `${ry - 3}px`, width: `${widthPx}px`, height: '6px' };
            } else if (op.wall === 'south') {
              style = { left: `${rx + offsetPx}px`, top: `${ry + rh - 3}px`, width: `${widthPx}px`, height: '6px' };
            } else if (op.wall === 'west') {
              style = { left: `${rx - 3}px`, top: `${ry + offsetPx}px`, width: '6px', height: `${widthPx}px` };
            } else if (op.wall === 'east') {
              style = { left: `${rx + rw - 3}px`, top: `${ry + offsetPx}px`, width: '6px', height: `${widthPx}px` };
            }

            const isDoor = op.type === 'door';
            return (
              <div
                key={op.id}
                className={`z-10 transition-all ${isDoor ? 'bg-amber-600' : 'bg-sky-400 border border-slate-800'}`}
                style={style}
                title={`${op.type}: ${op.name || op.wall}`}
              ></div>
            );
          })}

          {/* Furniture */}
          {showFurniture && furniture.map(furn => {
            const parentRoom = rooms.find(r => r.id === furn.roomId);
            if (!parentRoom) return null;

            const rx = (parentRoom.x + furn.x) * zoom;
            const ry = (parentRoom.y + furn.y) * zoom;
            const fw = furn.width * zoom;
            const fh = furn.depth * zoom;

            return (
              <div
                key={furn.id}
                className="absolute bg-slate-700/80 border border-slate-900 rounded flex items-center justify-center text-[9px] text-white font-medium p-1 text-center overflow-hidden leading-tight break-words shadow-sm z-20"
                style={{
                  left: `${rx}px`,
                  top: `${ry}px`,
                  width: `${fw}px`,
                  height: `${fh}px`,
                  transform: `rotate(${furn.rotation}deg)`,
                }}
                title={`${furn.name} (${furn.finish})`}
              >
                {furn.name}
              </div>
            );
          })}

        </div>

      </div>

      {/* Legend */}
      <div className="bg-white p-4 rounded-2xl shadow-sm border border-slate-200 flex flex-wrap items-center justify-between gap-4 text-xs text-slate-600">
        <div className="flex items-center space-x-6">
          <div className="flex items-center space-x-2">
            <div className="w-4 h-4 bg-amber-600 rounded"></div>
            <span>Doors</span>
          </div>
          <div className="flex items-center space-x-2">
            <div className="w-4 h-4 bg-sky-400 rounded"></div>
            <span>Windows</span>
          </div>
          <div className="flex items-center space-x-2">
            <div className="w-4 h-4 bg-slate-700 rounded"></div>
            <span>Furniture</span>
          </div>
        </div>
        <div>
          <span>Scale: {settings.scale} | Unit: {settings.unitSystem.toUpperCase()}</span>
        </div>
      </div>

    </div>
  );
};
