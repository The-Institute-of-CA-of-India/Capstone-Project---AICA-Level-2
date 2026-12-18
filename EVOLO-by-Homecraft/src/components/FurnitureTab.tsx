import React, { useState } from 'react';
import { Maximize2, Plus, Trash2, Wand2, Sparkles } from 'lucide-react';
import { Project, FurnitureItem } from '../types';
import { SmartLayoutModal } from './SmartLayoutModal';

interface FurnitureTabProps {
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
}

export const FurnitureTab: React.FC<FurnitureTabProps> = ({ project, setProject }) => {
  const [isAdding, setIsAdding] = useState(false);
  const [isSmartLayoutOpen, setIsSmartLayoutOpen] = useState(false);

  const [newFurn, setNewFurn] = useState<Omit<FurnitureItem, 'id'>>({
    name: 'Sectional Sofa',
    category: 'Living',
    roomId: project.rooms[0]?.id || '',
    width: 2.2,
    depth: 1.0,
    height: 0.8,
    x: 1.0,
    y: 1.0,
    rotation: 0,
    finish: 'Grey Fabric',
    showIn2D: true,
    showIn3D: true
  });

  const handleAddFurniture = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFurn.roomId) {
      alert("Please select a valid room for this furniture item.");
      return;
    }
    const created: FurnitureItem = {
      ...newFurn,
      id: `furn-${Date.now()}`
    };
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      furniture: [...prev.furniture, created]
    }));
    setIsAdding(false);
  };

  const handleDeleteFurniture = (id: string) => {
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      furniture: prev.furniture.filter(f => f.id !== id)
    }));
  };

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-6 rounded-2xl text-white shadow-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <Maximize2 className="w-6 h-6 text-blue-400" />
            <span>Furniture, Cabinetry & Fixtures</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Place sofas, beds, kitchen islands, appliances, and bathroom fixtures with precise dimensions and finishes for 2D plans and 3D scenes.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={() => setIsSmartLayoutOpen(true)}
            className="flex items-center space-x-1.5 px-4 py-2 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-xl font-medium text-sm shadow-lg transition-all"
          >
            <Wand2 className="w-4 h-4 text-yellow-300 animate-pulse" />
            <span>AI Smart Layout</span>
          </button>
          <button
            onClick={() => setIsAdding(!isAdding)}
            className="flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-medium text-sm shadow transition-all"
          >
            <Plus className="w-4 h-4" />
            <span>{isAdding ? 'Cancel' : 'Add Furniture'}</span>
          </button>
        </div>
      </div>

      {/* Add Furniture Form */}
      {isAdding && (
        <form onSubmit={handleAddFurniture} className="bg-white p-6 rounded-2xl shadow-lg border border-blue-200 space-y-4">
          <h3 className="text-base font-bold text-slate-900 border-b pb-2">Add Furniture / Fixture</h3>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Item Name</label>
              <input
                type="text"
                required
                value={newFurn.name}
                onChange={e => setNewFurn({ ...newFurn, name: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <select
                value={newFurn.category}
                onChange={e => setNewFurn({ ...newFurn, category: e.target.value as any })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                {['Kitchen', 'Living', 'Bedroom', 'Bathroom', 'Dining', 'Office', 'Outdoor', 'Custom'].map(c => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Target Room</label>
              <select
                value={newFurn.roomId}
                onChange={e => setNewFurn({ ...newFurn, roomId: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                {project.rooms.map(r => (
                  <option key={r.id} value={r.id}>{r.name} ({r.type})</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-6 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Width (m)</label>
              <input
                type="number"
                step="0.1"
                min="0.2"
                value={newFurn.width}
                onChange={e => setNewFurn({ ...newFurn, width: parseFloat(e.target.value) || 1 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Depth (m)</label>
              <input
                type="number"
                step="0.1"
                min="0.2"
                value={newFurn.depth}
                onChange={e => setNewFurn({ ...newFurn, depth: parseFloat(e.target.value) || 1 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Height (m)</label>
              <input
                type="number"
                step="0.1"
                min="0.2"
                value={newFurn.height}
                onChange={e => setNewFurn({ ...newFurn, height: parseFloat(e.target.value) || 0.8 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">X Offset (m)</label>
              <input
                type="number"
                step="0.1"
                value={newFurn.x}
                onChange={e => setNewFurn({ ...newFurn, x: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Y Offset (m)</label>
              <input
                type="number"
                step="0.1"
                value={newFurn.y}
                onChange={e => setNewFurn({ ...newFurn, y: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Rotation (°)</label>
              <select
                value={newFurn.rotation}
                onChange={e => setNewFurn({ ...newFurn, rotation: parseInt(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                <option value={0}>0°</option>
                <option value={90}>90°</option>
                <option value={180}>180°</option>
                <option value={270}>270°</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Finish / Material</label>
            <input
              type="text"
              value={newFurn.finish}
              onChange={e => setNewFurn({ ...newFurn, finish: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              placeholder="e.g. Walnut Wood, Stainless Steel"
            />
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
              Save Furniture
            </button>
          </div>
        </form>
      )}

      {/* Furniture List */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="p-4 border-b border-slate-200 font-bold text-slate-800 text-sm">
          Placed Furniture & Fixtures ({project.furniture.length})
        </div>
        {project.furniture.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm">
            No furniture added yet. Click "Add Furniture" to populate rooms.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {project.furniture.map(furn => {
              const room = project.rooms.find(r => r.id === furn.roomId);
              return (
                <div key={furn.id} className="p-4 flex items-center justify-between hover:bg-slate-50 transition-colors">
                  <div className="flex items-center space-x-3">
                    <div className="w-9 h-9 rounded-xl bg-indigo-50 border border-indigo-200 flex items-center justify-center font-bold text-indigo-600 text-xs">
                      {furn.category[0]}
                    </div>
                    <div>
                      <h4 className="font-semibold text-slate-900 text-sm">{furn.name}</h4>
                      <p className="text-xs text-slate-500">
                        Room: <span className="font-medium text-slate-700">{room?.name || 'Unknown'}</span> | 
                        Size: {furn.width}m × {furn.depth}m × {furn.height}m | Finish: {furn.finish}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDeleteFurniture(furn.id)}
                    className="p-2 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition-colors"
                    title="Delete Furniture"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <SmartLayoutModal
        isOpen={isSmartLayoutOpen}
        onClose={() => setIsSmartLayoutOpen(false)}
        project={project}
        setProject={setProject}
      />

    </div>
  );
};
