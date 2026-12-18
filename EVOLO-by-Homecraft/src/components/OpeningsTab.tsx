import React, { useState } from 'react';
import { RotateCcw, Plus, Trash2, Edit3 } from 'lucide-react';
import { Project, DoorWindow } from '../types';

interface OpeningsTabProps {
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
}

export const OpeningsTab: React.FC<OpeningsTabProps> = ({ project, setProject }) => {
  const [isAdding, setIsAdding] = useState(false);
  const [newOpening, setNewOpening] = useState<Omit<DoorWindow, 'id'>>({
    type: 'door',
    roomId: project.rooms[0]?.id || '',
    wall: 'north',
    offset: 1.0,
    width: 0.9,
    height: 2.1,
    sillHeight: 0,
    swingDirection: 'in-right',
    name: 'Main Door'
  });

  const handleAddOpening = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newOpening.roomId) {
      alert("Please select a valid room for this opening.");
      return;
    }
    const created: DoorWindow = {
      ...newOpening,
      id: `op-${Date.now()}`
    };
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      openings: [...prev.openings, created]
    }));
    setIsAdding(false);
  };

  const handleDeleteOpening = (id: string) => {
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      openings: prev.openings.filter(op => op.id !== id)
    }));
  };

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-blue-950 to-indigo-950 p-6 rounded-2xl text-white shadow-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <RotateCcw className="w-6 h-6 text-blue-400" />
            <span>Doors, Windows & Openings</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Configure wall openings, exact offsets from room corners, swing directions, and sill heights for 2D plans and 3D cutouts.
          </p>
        </div>
        <button
          onClick={() => setIsAdding(!isAdding)}
          className="flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-medium text-sm shadow transition-all"
        >
          <Plus className="w-4 h-4" />
          <span>{isAdding ? 'Cancel' : 'Add Opening'}</span>
        </button>
      </div>

      {/* Add Opening Form */}
      {isAdding && (
        <form onSubmit={handleAddOpening} className="bg-white p-6 rounded-2xl shadow-lg border border-blue-200 space-y-4">
          <h3 className="text-base font-bold text-slate-900 border-b pb-2">Add Door / Window / Opening</h3>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Opening Type</label>
              <select
                value={newOpening.type}
                onChange={e => setNewOpening({ ...newOpening, type: e.target.value as any })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                <option value="door">Door</option>
                <option value="window">Window</option>
                <option value="opening">Open Passage</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Attach to Room</label>
              <select
                value={newOpening.roomId}
                onChange={e => setNewOpening({ ...newOpening, roomId: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                {project.rooms.map(r => (
                  <option key={r.id} value={r.id}>{r.name} ({r.type})</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Wall</label>
              <select
                value={newOpening.wall}
                onChange={e => setNewOpening({ ...newOpening, wall: e.target.value as any })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                <option value="north">North Wall</option>
                <option value="south">South Wall</option>
                <option value="east">East Wall</option>
                <option value="west">West Wall</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Name / Label</label>
              <input
                type="text"
                value={newOpening.name || ''}
                onChange={e => setNewOpening({ ...newOpening, name: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
                placeholder="e.g. Balcony Door"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Width (m)</label>
              <input
                type="number"
                step="0.05"
                min="0.5"
                value={newOpening.width}
                onChange={e => setNewOpening({ ...newOpening, width: parseFloat(e.target.value) || 0.9 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Height (m)</label>
              <input
                type="number"
                step="0.05"
                min="0.5"
                value={newOpening.height}
                onChange={e => setNewOpening({ ...newOpening, height: parseFloat(e.target.value) || 2.1 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Wall Offset (m)</label>
              <input
                type="number"
                step="0.1"
                min="0"
                value={newOpening.offset}
                onChange={e => setNewOpening({ ...newOpening, offset: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            {newOpening.type === 'window' && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Sill Height (m)</label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  value={newOpening.sillHeight || 0}
                  onChange={e => setNewOpening({ ...newOpening, sillHeight: parseFloat(e.target.value) || 0 })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
                />
              </div>
            )}
          </div>

          <div className="flex justify-end space-x-3 pt-2">
            <button
              type="button"
              onClick={() => setIsAdding(false)}
              className="px-4 py-2 border border-slate-300 rounded-xl text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-medium shadow"
            >
              Save Opening
            </button>
          </div>
        </form>
      )}

      {/* Openings List */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="p-4 border-b border-slate-200 font-bold text-slate-800 text-sm">
          Configured Openings ({project.openings.length})
        </div>
        {project.openings.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm">
            No doors or windows configured yet. Click "Add Opening" to place doors and windows.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {project.openings.map(op => {
              const room = project.rooms.find(r => r.id === op.roomId);
              return (
                <div key={op.id} className="p-4 flex items-center justify-between hover:bg-slate-50 transition-colors">
                  <div className="flex items-center space-x-3">
                    <div className="w-9 h-9 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-center font-bold text-blue-600 text-xs uppercase">
                      {op.type[0]}
                    </div>
                    <div>
                      <h4 className="font-semibold text-slate-900 text-sm">
                        {op.name || `${op.type.toUpperCase()} on ${op.wall} wall`}
                      </h4>
                      <p className="text-xs text-slate-500">
                        Room: <span className="font-medium text-slate-700">{room?.name || 'Unknown'}</span> | 
                        Size: {op.width}m × {op.height}m | Offset: {op.offset}m
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDeleteOpening(op.id)}
                    className="p-2 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition-colors"
                    title="Delete Opening"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

    </div>
  );
};
