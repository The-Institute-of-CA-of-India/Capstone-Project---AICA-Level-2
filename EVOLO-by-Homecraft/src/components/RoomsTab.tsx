import React, { useState } from 'react';
import { Layers, Plus, Trash2, Edit3, Sparkles, MapPin } from 'lucide-react';
import { Project, Room } from '../types';

interface RoomsTabProps {
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
}

export const RoomsTab: React.FC<RoomsTabProps> = ({ project, setProject }) => {
  const [editingRoomId, setEditingRoomId] = useState<string | null>(null);
  const [isAdding, setIsAdding] = useState(false);

  const [newRoom, setNewRoom] = useState<Omit<Room, 'id'>>({
    name: 'New Room',
    type: 'Bedroom',
    floorIndex: 0,
    length: 4.0,
    width: 3.5,
    height: 3.0,
    x: 1.0,
    y: 1.0,
    wallFinish: 'Standard White Emulsion',
    floorFinish: 'Oak Wood Flooring',
    ceilingFinish: 'Matte White',
    notes: '',
    color: '#e0e7ff'
  });

  const handleAddRoom = (e: React.FormEvent) => {
    e.preventDefault();
    const created: Room = {
      ...newRoom,
      id: `room-${Date.now()}`
    };
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      rooms: [...prev.rooms, created]
    }));
    setIsAdding(false);
    setNewRoom({
      name: 'Another Room',
      type: 'Living room',
      floorIndex: 0,
      length: 4.0,
      width: 4.0,
      height: 3.0,
      x: 2.0,
      y: 2.0,
      wallFinish: 'Off-White Paint',
      floorFinish: 'Ceramic Tile',
      ceilingFinish: 'Standard',
      notes: '',
      color: '#fef3c7'
    });
  };

  const handleDeleteRoom = (id: string) => {
    if (window.confirm("Are you sure you want to delete this room? Associated openings and furniture may be orphaned.")) {
      setProject(prev => ({
        ...prev,
        updatedAt: new Date().toISOString(),
        rooms: prev.rooms.filter(r => r.id !== id),
        openings: prev.openings.filter(op => op.roomId !== id),
        furniture: prev.furniture.filter(f => f.roomId !== id)
      }));
    }
  };

  const handleUpdateRoom = (room: Room) => {
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      rooms: prev.rooms.map(r => r.id === room.id ? room : r)
    }));
    setEditingRoomId(null);
  };

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-6 rounded-2xl text-white shadow-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <Layers className="w-6 h-6 text-blue-400" />
            <span>Room Management & Layout</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Define rooms, dimensions, coordinates within the building, and surface finishes for 2D plans and 3D visualization.
          </p>
        </div>
        <button
          onClick={() => setIsAdding(!isAdding)}
          className="flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-medium text-sm shadow transition-all"
        >
          <Plus className="w-4 h-4" />
          <span>{isAdding ? 'Cancel' : 'Add New Room'}</span>
        </button>
      </div>

      {/* Add Room Modal / Form */}
      {isAdding && (
        <form onSubmit={handleAddRoom} className="bg-white p-6 rounded-2xl shadow-lg border border-blue-200 space-y-4">
          <h3 className="text-base font-bold text-slate-900 border-b pb-2">Add New Room</h3>
          
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Room Name</label>
              <input
                type="text"
                required
                value={newRoom.name}
                onChange={e => setNewRoom({ ...newRoom, name: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Room Type</label>
              <select
                value={newRoom.type}
                onChange={e => setNewRoom({ ...newRoom, type: e.target.value as any })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                {['Kitchen', 'Living room', 'Dining room', 'Bedroom', 'Bathroom', 'Toilet', 'Utility', 'Study', 'Hallway', 'Balcony', 'Storage', 'Garage', 'Other'].map(t => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Floor</label>
              <select
                value={newRoom.floorIndex}
                onChange={e => setNewRoom({ ...newRoom, floorIndex: parseInt(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              >
                {project.settings.floors.map(f => (
                  <option key={f.index} value={f.index}>{f.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Length (m)</label>
              <input
                type="number"
                step="0.1"
                min="0.5"
                value={newRoom.length}
                onChange={e => setNewRoom({ ...newRoom, length: parseFloat(e.target.value) || 1 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Width (m)</label>
              <input
                type="number"
                step="0.1"
                min="0.5"
                value={newRoom.width}
                onChange={e => setNewRoom({ ...newRoom, width: parseFloat(e.target.value) || 1 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Height (m)</label>
              <input
                type="number"
                step="0.1"
                min="2.0"
                value={newRoom.height}
                onChange={e => setNewRoom({ ...newRoom, height: parseFloat(e.target.value) || 3 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">X Position (m)</label>
              <input
                type="number"
                step="0.1"
                value={newRoom.x}
                onChange={e => setNewRoom({ ...newRoom, x: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Y Position (m)</label>
              <input
                type="number"
                step="0.1"
                value={newRoom.y}
                onChange={e => setNewRoom({ ...newRoom, y: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Wall Finish</label>
              <input
                type="text"
                value={newRoom.wallFinish}
                onChange={e => setNewRoom({ ...newRoom, wallFinish: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Floor Finish</label>
              <input
                type="text"
                value={newRoom.floorFinish}
                onChange={e => setNewRoom({ ...newRoom, floorFinish: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Room Theme Color</label>
              <input
                type="color"
                value={newRoom.color || '#e0e7ff'}
                onChange={e => setNewRoom({ ...newRoom, color: e.target.value })}
                className="w-full h-10 px-1 py-1 bg-slate-50 border border-slate-300 rounded-lg cursor-pointer"
              />
            </div>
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
              Save Room
            </button>
          </div>
        </form>
      )}

      {/* Rooms List Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {project.rooms.map(room => {
          const isEditing = editingRoomId === room.id;
          return (
            <div
              key={room.id}
              className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden flex flex-col justify-between hover:shadow-md transition-shadow"
            >
              <div className="p-5 space-y-3">
                <div className="flex items-start justify-between">
                  <div className="flex items-center space-x-2">
                    <span 
                      className="w-4 h-4 rounded-full border border-slate-300 shadow-sm"
                      style={{ backgroundColor: room.color || '#3b82f6' }}
                    ></span>
                    <div>
                      <h3 className="font-bold text-slate-900 text-base">{room.name}</h3>
                      <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
                        {room.type}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center space-x-1">
                    <button
                      onClick={() => setEditingRoomId(isEditing ? null : room.id)}
                      className="p-1.5 text-slate-400 hover:text-blue-600 rounded-lg hover:bg-blue-50 transition-colors"
                      title="Edit Room"
                    >
                      <Edit3 className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleDeleteRoom(room.id)}
                      className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition-colors"
                      title="Delete Room"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 p-3 rounded-xl border border-slate-100">
                  <div>
                    <span className="text-slate-500">Dimensions:</span>
                    <p className="font-semibold text-slate-800">{room.length}m × {room.width}m</p>
                  </div>
                  <div>
                    <span className="text-slate-500">Area:</span>
                    <p className="font-semibold text-slate-800">{(room.length * room.width).toFixed(1)} m²</p>
                  </div>
                  <div>
                    <span className="text-slate-500">Position (X, Y):</span>
                    <p className="font-semibold text-slate-800">{room.x}m, {room.y}m</p>
                  </div>
                  <div>
                    <span className="text-slate-500">Ceiling Height:</span>
                    <p className="font-semibold text-slate-800">{room.height}m</p>
                  </div>
                </div>

                <div className="text-xs space-y-1 text-slate-600">
                  <p><span className="font-semibold text-slate-700">Walls:</span> {room.wallFinish}</p>
                  <p><span className="font-semibold text-slate-700">Floor:</span> {room.floorFinish}</p>
                  {room.notes && <p className="italic text-slate-500">"{room.notes}"</p>}
                </div>
              </div>

              {/* Inline Edit Form if active */}
              {isEditing && (
                <div className="bg-slate-50 p-4 border-t border-slate-200 space-y-3">
                  <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wide">Quick Edit Room</h4>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={room.name}
                      onChange={e => handleUpdateRoom({ ...room, name: e.target.value })}
                      className="px-2.5 py-1.5 bg-white border border-slate-300 rounded text-xs text-slate-900"
                      placeholder="Room Name"
                    />
                    <select
                      value={room.type}
                      onChange={e => handleUpdateRoom({ ...room, type: e.target.value as any })}
                      className="px-2.5 py-1.5 bg-white border border-slate-300 rounded text-xs text-slate-900"
                    >
                      {['Kitchen', 'Living room', 'Dining room', 'Bedroom', 'Bathroom', 'Toilet', 'Utility', 'Study', 'Hallway', 'Balcony', 'Storage', 'Garage', 'Other'].map(t => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <span className="text-[10px] text-slate-500">Length</span>
                      <input
                        type="number"
                        step="0.5"
                        value={room.length}
                        onChange={e => handleUpdateRoom({ ...room, length: parseFloat(e.target.value) || 1 })}
                        className="w-full px-2 py-1 bg-white border border-slate-300 rounded text-xs"
                      />
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500">Width</span>
                      <input
                        type="number"
                        step="0.5"
                        value={room.width}
                        onChange={e => handleUpdateRoom({ ...room, width: parseFloat(e.target.value) || 1 })}
                        className="w-full px-2 py-1 bg-white border border-slate-300 rounded text-xs"
                      />
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500">Height</span>
                      <input
                        type="number"
                        step="0.1"
                        value={room.height}
                        onChange={e => handleUpdateRoom({ ...room, height: parseFloat(e.target.value) || 3 })}
                        className="w-full px-2 py-1 bg-white border border-slate-300 rounded text-xs"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <span className="text-[10px] text-slate-500">X Offset</span>
                      <input
                        type="number"
                        step="0.1"
                        value={room.x}
                        onChange={e => handleUpdateRoom({ ...room, x: parseFloat(e.target.value) || 0 })}
                        className="w-full px-2 py-1 bg-white border border-slate-300 rounded text-xs"
                      />
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500">Y Offset</span>
                      <input
                        type="number"
                        step="0.1"
                        value={room.y}
                        onChange={e => handleUpdateRoom({ ...room, y: parseFloat(e.target.value) || 0 })}
                        className="w-full px-2 py-1 bg-white border border-slate-300 rounded text-xs"
                      />
                    </div>
                  </div>
                  <div className="flex justify-end space-x-2 pt-1">
                    <button
                      onClick={() => setEditingRoomId(null)}
                      className="px-3 py-1 bg-blue-600 text-white rounded text-xs font-medium"
                    >
                      Done
                    </button>
                  </div>
                </div>
              )}

            </div>
          );
        })}
      </div>

    </div>
  );
};
