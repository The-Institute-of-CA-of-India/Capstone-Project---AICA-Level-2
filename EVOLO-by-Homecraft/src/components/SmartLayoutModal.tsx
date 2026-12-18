import React, { useState } from 'react';
import { Sparkles, X, Loader2, Wand2, CheckCircle2 } from 'lucide-react';
import { Project, Room } from '../types';

interface SmartLayoutModalProps {
  isOpen: boolean;
  onClose: () => void;
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
}

export const SmartLayoutModal: React.FC<SmartLayoutModalProps> = ({ isOpen, onClose, project, setProject }) => {
  const [selectedRoomId, setSelectedRoomId] = useState<string>(project.rooms[0]?.id || '');
  const [loading, setLoading] = useState(false);
  const [proposedLayout, setProposedLayout] = useState<Array<{ id: string; x: number; y: number; rotation: number; reasoning: string }>>([]);
  const [applied, setApplied] = useState(false);

  if (!isOpen) return null;

  const room = project.rooms.find(r => r.id === selectedRoomId);
  const roomFurniture = project.furniture.filter(f => f.roomId === selectedRoomId);
  const roomOpenings = project.openings.filter(op => op.roomId === selectedRoomId);

  const handleGenerateSmartLayout = async () => {
    if (!room) return;
    setLoading(true);
    setApplied(false);
    try {
      const res = await fetch('/api/ai-smart-layout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          room: { length: room.length, width: room.width },
          furnitureList: roomFurniture.map(f => ({ id: f.id, name: f.name, width: f.width, depth: f.depth, height: f.height })),
          openings: roomOpenings.map(op => ({ type: op.type, wall: op.wall, offset: op.offset, width: op.width }))
        })
      });
      const data = await res.json();
      if (Array.isArray(data.layout)) {
        setProposedLayout(data.layout);
      }
    } catch (err) {
      console.error(err);
      alert('Failed to generate smart layout. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleApplyLayout = () => {
    if (proposedLayout.length === 0) return;

    setProject(prev => {
      const updatedFurniture = prev.furniture.map(furn => {
        const match = proposedLayout.find(p => p.id === furn.id);
        if (match) {
          return {
            ...furn,
            x: match.x,
            y: match.y,
            rotation: match.rotation
          };
        }
        return furn;
      });

      return {
        ...prev,
        updatedAt: new Date().toISOString(),
        furniture: updatedFurniture
      };
    });

    setApplied(true);
    setTimeout(() => {
      onClose();
    }, 1200);
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-2xl overflow-hidden flex flex-col max-h-[85vh]">
        
        {/* Header */}
        <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-5 text-white flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Wand2 className="w-5 h-5 text-blue-400 animate-pulse" />
            <h3 className="font-bold text-base">AI Smart Layout Generator</h3>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-white rounded-lg hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto space-y-6 flex-1">
          
          {/* Room Selection */}
          <div className="space-y-2">
            <label className="block text-xs font-semibold text-slate-700">Select Room for Smart Layout Optimization</label>
            <select
              value={selectedRoomId}
              onChange={e => { setSelectedRoomId(e.target.value); setProposedLayout([]); setApplied(false); }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl text-sm text-slate-950 font-medium focus:ring-2 focus:ring-blue-500"
            >
              {project.rooms.map(r => (
                <option key={r.id} value={r.id}>{r.name} ({r.type} — {r.length}m × {r.width}m)</option>
              ))}
            </select>
          </div>

          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 flex justify-between items-center text-xs text-slate-600">
            <span>Furniture items in this room: <strong>{roomFurniture.length}</strong></span>
            <button
              onClick={handleGenerateSmartLayout}
              disabled={loading || roomFurniture.length === 0}
              className="flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:bg-slate-400 text-white rounded-xl font-medium shadow transition-all"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4 text-yellow-300" />}
              <span>Generate Optimal Layout</span>
            </button>
          </div>

          {/* Proposed Layout Results */}
          {proposedLayout.length > 0 && (
            <div className="space-y-3">
              <h4 className="font-bold text-slate-900 text-sm border-b pb-2">Proposed AI Placements & Design Reasoning</h4>
              <div className="space-y-2.5">
                {proposedLayout.map((item) => {
                  const furnObj = roomFurniture.find(f => f.id === item.id);
                  return (
                    <div key={item.id} className="bg-blue-50/50 border border-blue-200 p-3.5 rounded-xl space-y-1">
                      <div className="flex justify-between items-center">
                        <span className="font-bold text-slate-900 text-xs">{furnObj?.name || 'Furniture Item'}</span>
                        <span className="text-[10px] font-mono px-2 py-0.5 bg-blue-100 text-blue-800 rounded">
                          X: {item.x}m, Y: {item.y}m | Rot: {item.rotation}°
                        </span>
                      </div>
                      <p className="text-xs text-slate-600 leading-relaxed italic">{item.reasoning}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {applied && (
            <div className="bg-emerald-50 border border-emerald-200 p-4 rounded-xl flex items-center space-x-2 text-emerald-800 text-xs font-semibold">
              <CheckCircle2 className="w-5 h-5 text-emerald-600" />
              <span>Smart layout successfully applied to room furniture inventory!</span>
            </div>
          )}

        </div>

        {/* Footer */}
        <div className="p-4 bg-slate-50 border-t border-slate-200 flex justify-end space-x-3">
          <button
            onClick={onClose}
            className="px-4 py-2 border border-slate-300 hover:bg-slate-100 text-slate-700 rounded-xl text-xs font-medium"
          >
            Cancel
          </button>
          {proposedLayout.length > 0 && !applied && (
            <button
              onClick={handleApplyLayout}
              className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-medium shadow flex items-center space-x-1.5"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>Apply Layout to Project</span>
            </button>
          )}
        </div>

      </div>
    </div>
  );
};
